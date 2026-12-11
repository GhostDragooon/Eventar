"""B9-S3-D on the local stack: POST /retrieve end to end, two organisations, traces. Prefix B9S3D.

Each case uses a term no other fixture holds, so other indexed documents in the shared database never match."""

import os
import secrets
import shutil
import uuid

import httpx
import pytest
from fastapi.testclient import TestClient
from test_ingest_integration import PSQL, make_pdf, psql, quoted  # noqa: F401 - PSQL keeps the psql path check

from rag_api import settings, store
from rag_api.postgrest import send
from rag_api.privileged.client import privileged_client
from rag_api.versions import PARSER_POLICY_VERSION
from rag_api.worker import ingest

pytestmark = pytest.mark.integration
if os.environ.get("SUPABASE_SERVICE_ROLE_KEY", "unit-test-placeholder") == "unit-test-placeholder":
    pytest.skip("needs the local Supabase stack (export the three variables, see README.md)", allow_module_level=True)

from rag_api.main import app  # noqa: E402 - after the skip, so a unit run never builds the app against placeholders

REP = {"Prefer": "return=representation"}


@pytest.fixture(scope="module", autouse=True)
def lexical_only():
    """These tests assume lexical-only retrieval unless they assign an index themselves. Any open global_authority
    assignment is closed for the module and restored afterwards, whatever it was, including none (Ivan,
    2026-12-11, option (a)). PostgREST commits each request, so a rolled-back transaction cannot do this. A run killed
    between pause and restore leaves the pause as the latest event; the suite start check in conftest.py catches it."""
    from helpers_stage4 import open_global, set_global
    before, run = open_global(), f"pytest-{uuid.uuid4().hex[:8]}"
    set_global({}, run)
    try:
        yield
    finally:
        set_global(before, f"{run}:restore")


def pdf(term: str) -> bytes:
    """The S3-C fixture pages with one extra line holding `term`, so every fixture file has its own sha."""
    return make_pdf(extra=f"(c) The {term} rule applies to every Fellow in the cycle.")


@pytest.fixture(scope="module")
def ctx(tmp_path_factory):
    run = uuid.uuid4().hex[:8]
    created = {"orgs": [], "bodies": [], "docs": [], "staff": [], "users": []}
    old_store = settings.RAG_STORE_DIR
    settings.RAG_STORE_DIR = tmp_path_factory.mktemp(f"b9s3d-{run}")
    tokens = {}
    try:
        with privileged_client() as c:
            def insert(table, row):
                return send(c, "POST", f"/rest/v1/{table}", json=row, headers=REP)[0]["id"]

            orgs = {}
            for k in "ABC":
                orgs[k] = insert("organisations", {"name": f"B9S3D-{k}-{run}", "slug": f"b9s3d-{k.lower()}-{run}"})
                created["orgs"].append(orgs[k])
            bodies = {}
            for k in "AC":
                bodies[k] = f"B9S3D-{k}-{run}"
                created["bodies"].append(insert("accrediting_bodies", {
                    "organisation_id": orgs[k], "short_name": bodies[k], "full_name": f"B9S3D {k} {run}",
                    "cycle_config": {}, "category_taxonomy": {}}))
            for k, role in (("A", "eventar_staff"), ("B", "eventar_staff"), ("C", "body_admin")):
                password = secrets.token_urlsafe(18)[:24]
                email = f"b9s3d-{k.lower()}-{secrets.token_hex(4)}@rls-test.invalid"
                r = c.post("/auth/v1/admin/users", json={"email": email, "password": password, "email_confirm": True})
                assert r.status_code == 200, r.status_code
                created["users"].append(r.json()["id"])
                created["staff"].append(insert("staff", {"email": email, "full_name": f"B9S3D {k}", "role": role,
                                                         "organisation_id": orgs[k], "status": "active"}))
                r = httpx.post(f"{settings.SUPABASE_URL}/auth/v1/token?grant_type=password",
                               headers={"apikey": settings.SUPABASE_ANON_KEY}, json={"email": email, "password": password})
                assert r.status_code == 200, r.status_code
                tokens[k] = {"Authorization": f"Bearer {r.json()['access_token']}"}
        yield {"run": run, "orgs": orgs, "bodies": bodies, "auth": tokens, "client": TestClient(app),
               "created": created}
    finally:
        teardown(created)
        shutil.rmtree(settings.RAG_STORE_DIR, ignore_errors=True)
        settings.RAG_STORE_DIR = old_store


def teardown(created):
    errors = []

    def step(label, fn):
        try:
            fn()
        except Exception as exc:  # noqa: BLE001 - collected and re-raised below
            errors.append(f"{label}: {exc!r}")

    def delete_staff():
        with privileged_client() as c:
            for sid in created["staff"]:
                send(c, "DELETE", "/rest/v1/staff", params={"id": f"eq.{sid}"})

    def database():
        B, O, D = quoted(created["bodies"]), quoted(created["orgs"]), quoted(created["docs"])
        docs = f"select id from public.documents where body_id in ({B}) or id in ({D})"
        versions = f"select id from public.document_versions where document_id in ({docs})"
        psql(f"""
        delete from public.retrieval_traces where resolved_organisation_scope in ({O});
        update public.document_versions set active_parse_run_id = null, active_chunk_set_id = null where id in ({versions});
        delete from public.chunks where document_version_id in ({versions}) and parent_chunk_id is not null;
        delete from public.chunks where document_version_id in ({versions});
        delete from public.parsed_elements where document_version_id in ({versions});
        delete from public.parse_runs where document_version_id in ({versions});
        delete from public.processing_jobs where document_version_id in ({versions});
        delete from public.document_approvals where document_version_id in ({versions});
        delete from public.document_versions where id in ({versions});
        delete from public.documents where body_id in ({B}) or id in ({D});
        delete from public.accrediting_bodies where id in ({B});
        delete from public.retrieval_index_assignments where organisation_id in ({O});
        delete from public.organisations where id in ({O});
        """)
        left = psql(f"""select (select count(*) from public.documents where body_id in ({B}) or id in ({D}))
                         + (select count(*) from public.accrediting_bodies where id in ({B}))
                         + (select count(*) from public.organisations where id in ({O}))
                         + (select count(*) from public.retrieval_traces where resolved_organisation_scope in ({O}))""")
        assert left == "0", left

    def delete_users():
        with privileged_client() as c:
            for uid in created["users"]:
                r = c.delete(f"/auth/v1/admin/users/{uid}")
                assert r.status_code in (200, 204), r.status_code

    step("staff rows", delete_staff)
    step("database", database)
    step("auth users", delete_users)
    assert not errors, errors


def register(ctx, data: bytes, declared: str) -> str:
    r = ctx["client"].post("/documents", headers={**ctx["auth"]["A"], "Content-Type": "application/pdf"}, content=data,
                           params={"filename": f"b9s3d-{declared}.pdf", "body_short_name": ctx["bodies"]["A"],
                                   "family": "body_rule_source", "declared_version": declared})
    assert r.status_code == 201, r.text
    return r.json()["document_version_id"]


def approve_and_ingest(ctx, version: str, who: str = "A") -> None:
    r = ctx["client"].post(f"/document_versions/{version}/approve", headers=ctx["auth"][who],
                           json={"approval_basis": "B9S3D test"})
    assert r.status_code == 200, r.text
    r = ctx["client"].post(f"/documents/{version}/processing_jobs", headers=ctx["auth"][who])
    assert r.status_code == 202, r.text
    assert ingest.main(["--once", "--version", version]) == 0


def ask(ctx, who: str, query: str) -> dict:
    r = ctx["client"].post("/retrieve", headers=ctx["auth"][who],
                           json={"query": query, "use_case": "rule_lookup", "document_families": ["body_rule_source"]})
    assert r.status_code == 200, r.text
    return r.json()


def trace(query_id: str) -> str:
    return psql(f"select gate_status || '|' || array_to_string(gate_reasons, ',') || '|' || redacted_query "
                f"from public.retrieval_traces where query_id = '{uuid.UUID(query_id)}'")


@pytest.fixture(scope="module")
def global_doc(ctx):
    version = register(ctx, pdf("wombatquill"), "v1")
    approve_and_ingest(ctx, version)
    return version


def test_pass_returns_the_chunk_and_writes_a_pass_trace(ctx, global_doc):
    out = ask(ctx, "A", "wombatquill")
    assert out["status"] == "pass" and out["gate_reason_codes"] == [], out
    assert out["results"] and all(r["document_version_id"] == global_doc for r in out["results"])
    top = out["results"][0]
    assert "wombatquill" in top["text"] and top["source_location"]["page_start"] == 2
    assert top["declared_version"] == "v1" and len(top["content_sha256"]) == 64
    assert trace(out["query_id"]) == "pass||wombatquill"

    # Any word may match (OR): a word no document holds does not hide the passage, and the trace keeps the words as typed.
    # The unmatched word is a made-up one: common words ("points") also match the real corpus ingested by B9-S3-E.
    out = ask(ctx, "A", "wombatquill qzxvbnmkl?")
    assert out["status"] == "pass", out
    assert "wombatquill" in out["results"][0]["text"]
    assert trace(out["query_id"]) == "pass||wombatquill qzxvbnmkl?"


def test_two_organisations(ctx, global_doc):
    data = pdf("zebrafinch")
    sha = store.put(data)
    with privileged_client() as c:
        doc = send(c, "POST", "/rest/v1/documents", headers=REP, json={
            "scope_type": "organisation_private", "owner_organisation_id": ctx["orgs"]["B"],
            "family": "body_rule_source", "source_filename": "b9s3d-private.pdf", "source_mime": "application/pdf",
            "source_sha256": "\\x" + sha, "storage_path": f"local:{sha}"})[0]["id"]
        ctx["created"]["docs"].append(doc)
        version = send(c, "POST", "/rest/v1/document_versions", headers=REP, json={
            "document_id": doc, "declared_version": "p1", "parser_policy_version": PARSER_POLICY_VERSION})[0]["id"]
    approve_and_ingest(ctx, version, who="B")

    mine = ask(ctx, "B", "zebrafinch")
    assert mine["status"] == "pass" and mine["results"][0]["document_version_id"] == version, mine
    other = ask(ctx, "A", "zebrafinch")
    assert other["gate_reason_codes"] == ["CROSS_ORG_CANDIDATE"] and other["results"] == []
    assert trace(other["query_id"]) == "fail|CROSS_ORG_CANDIDATE|zebrafinch"

    # B9-S3-E pre-check: an eventar_staff token sees every organisation's private file; a body_admin token does not.
    from evaluation.pipelines import private_versions
    bearer = lambda who: ctx["auth"][who]["Authorization"].removeprefix("Bearer ")  # noqa: E731
    assert "b9s3d-private.pdf p1" in private_versions(bearer("A"))
    assert "b9s3d-private.pdf p1" not in private_versions(bearer("C"))

    # Organisation C has a body but no document; the global fixture's body sits in organisation A.
    none = ask(ctx, "C", "wombatquill")
    assert none["gate_reason_codes"] == ["NO_ACTIVE_INDEX"] and none["results"] == []
    assert trace(none["query_id"]) == "fail|NO_ACTIVE_INDEX|wombatquill"


def test_unapproved_version_is_no_eligible_source(ctx, global_doc):
    version = register(ctx, pdf("quokkaflint"), "u1")
    with privileged_client() as c:  # the route refuses an unapproved version, so enqueue directly
        send(c, "POST", "/rest/v1/rpc/rag_enqueue_processing_job", json={
            "p_document_version_id": version, "p_job_type": "ingest", "p_idempotency_key": f"b9s3d-{version}"})
    assert ingest.main(["--once", "--version", version]) == 0
    assert psql(f"select processing_status from public.document_versions where id = '{uuid.UUID(version)}'") == "indexed"
    out = ask(ctx, "A", "quokkaflint")
    assert out["gate_reason_codes"] == ["NO_ELIGIBLE_SOURCE"] and out["results"] == []
    assert trace(out["query_id"]) == "fail|NO_ELIGIBLE_SOURCE|quokkaflint"


def test_body_admin_cannot_use_evaluation_mode(ctx):
    r = ctx["client"].post("/retrieve", headers=ctx["auth"]["C"], json={
        "query": "wombatquill", "use_case": "rule_lookup", "document_families": ["body_rule_source"],
        "response_mode": "evaluation"})
    assert r.status_code == 403 and r.json() == {"error": "NOT_AUTHORISED"}
