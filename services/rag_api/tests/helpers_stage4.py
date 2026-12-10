"""Stage 4 shared test helper (plan R5.4 item 5): bring the mock index to `approved` or beyond, idempotently."""

from rag_api.postgrest import PgError, send
from rag_api.privileged.client import privileged_client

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
