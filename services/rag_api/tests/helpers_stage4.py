"""Stage 4 shared test helper (plan R5.4 item 5): bring the mock index to `approved` or beyond, idempotently."""

from rag_api.postgrest import PgError, send
from rag_api.privileged.client import privileged_client
from rag_api.versions import CHUNK_VERSION

MOCK_INDEX = "0b6e00f0-0000-4000-8000-000000000000"
ORDER = ["draft", "building", "evaluating", "approved", "active"]


def mock_ready() -> str:
    """Walks only the mock index through building, evaluating, approved, skipping steps already done.
    A 22023 means a parallel run moved it: read again and go on if it is now at or beyond the target."""
    with privileged_client() as c:
        def status() -> str:
            return send(c, "GET", "/rest/v1/embedding_indexes", params={"id": f"eq.{MOCK_INDEX}", "select": "status"})[0]["status"]

        for target in ("building", "evaluating", "approved"):
            if ORDER.index(status()) >= ORDER.index(target):
                continue
            try:
                send(c, "POST", "/rest/v1/rpc/rag_set_embedding_index_status",
                     json={"p_index_id": MOCK_INDEX, "p_new_status": target})
            except PgError as error:
                if error.code != "22023" or ORDER.index(status()) < ORDER.index(target):
                    raise
        return status()


def mock_follows_chunker(psql) -> str:
    """The mock index stands in for any embedding index, so it follows the chunker the ingest writes (hier-v2): the build counts the chunks of its own
    chunk version only. Returns the previous value; the caller restores it. psql: the test module's superuser helper (the role cannot update this table).
    ponytail: no lock, so two runs that overlap on one database can restore each other's value; do not overlap."""
    old = psql(f"select chunk_version from public.embedding_indexes where id = '{MOCK_INDEX}'")
    psql(f"update public.embedding_indexes set chunk_version = '{CHUNK_VERSION}' where id = '{MOCK_INDEX}'")
    return old


def mock_restore_chunker(psql, old: str) -> None:
    psql(f"update public.embedding_indexes set chunk_version = '{old}' where id = '{MOCK_INDEX}'")


def open_global() -> dict[str, str]:
    with privileged_client() as c:
        rows = send(c, "GET", "/rest/v1/retrieval_index_assignments", params={
            "scope_type": "eq.global_authority", "effective_to": "is.null", "select": "document_family,active_embedding_index_id"})
    return {r["document_family"]: r["active_embedding_index_id"] for r in rows}


def set_global(target: dict[str, str], test_run: str) -> None:
    """Makes the open global_authority assignments equal `target` (family -> index id; a missing family = none).
    Every close or assign is tagged with `test_run` in its audit event. Every family is tried; failures are raised
    together at the end. A restore writes a new row with approved_by null: the original approver is not carried.
    ponytail: no lock, so two runs that overlap on one database can restore each other's paused state; do not overlap."""
    current, errors = open_global(), []
    with privileged_client() as c:
        for family in current.keys() | target.keys():
            want, have = target.get(family), current.get(family)
            if want == have:
                continue
            scope = {"p_scope_type": "global_authority", "p_organisation_id": None, "p_document_family": family,
                     "p_test_run": test_run}
            try:
                if want:
                    send(c, "POST", "/rest/v1/rpc/rag_assign_retrieval_index", json={**scope, "p_embedding_index_id": want})
                else:
                    send(c, "POST", "/rest/v1/rpc/rag_close_retrieval_index_assignment", json=scope)
            except PgError as error:
                errors.append(f"{family}: {error}")
    if errors:
        raise RuntimeError("global assignment not restored: " + "; ".join(errors))


def orphaned_pauses() -> dict[str, str]:
    """family -> index id of each global assignment the lexical_only fixture paused and never restored (a run killed
    mid-module): the family's latest assignment audit event is a pause, a close tagged `pytest-<run>` (restores are
    tagged `pytest-<run>:restore`). A run still in progress elsewhere looks the same. One query per family, so no
    family's latest event can fall outside a shared limit."""
    from rag_api.worker.indexes import FAMILIES
    with privileged_client() as c:
        latest = {family: send(c, "GET", "/rest/v1/audit_events", params={
            "event_type": "in.(rag_index_assigned,rag_index_assignment_closed)",
            "payload->>scope_type": "eq.global_authority", "payload->>document_family": f"eq.{family}",
            "select": "event_type,payload", "order": "chain_seq.desc", "limit": "1"}) for family in FAMILIES}
    return {family: rows[0]["payload"]["embedding_index_id"] for family, rows in latest.items()
            if rows and rows[0]["event_type"] == "rag_index_assignment_closed"
            and (tag := rows[0]["payload"].get("test_run") or "").startswith("pytest-") and not tag.endswith(":restore")}
