"""B9-S4-C on the local stack: hybrid /retrieve with the mock index and the `indexes` command line. Prefix B9S4C.

One run organisation with an eventar_staff (A) and a body_admin (C). The mock index is assigned only to that
organisation (organisation_private), never to global_authority, so retrieval for everyone else is unchanged."""

import json
import secrets
import shutil
import uuid

import httpx
import pytest
from fastapi.testclient import TestClient
from helpers_stage4 import (
    MOCK_INDEX,
    mock_follows_chunker,
    mock_ready,
    mock_restore_chunker,
)
from test_retrieve_integration import (  # noqa: F401 - lexical_only is autouse
    approve_and_ingest,
    lexical_only,
    pdf,
    psql,
    register,
    teardown,
)

from rag_api import settings
from rag_api.postgrest import send
from rag_api.privileged.client import privileged_client
from rag_api.worker import embed, indexes

pytestmark = pytest.mark.integration

from rag_api.main import app

REP = {"Prefer": "return=representation"}


@pytest.fixture(scope="module")
def ctx(tmp_path_factory):
    run = uuid.uuid4().hex[:8]
    created = {"orgs": [], "bodies": [], "docs": [], "staff": [], "users": []}
    old_store, old_chunker = settings.RAG_STORE_DIR, None
    settings.RAG_STORE_DIR = tmp_path_factory.mktemp(f"b9s4c-{run}")
    tokens, auth = {}, {}
    try:
        with privileged_client() as c:
            def insert(table, row):
                return send(c, "POST", f"/rest/v1/{table}", json=row, headers=REP)[0]["id"]

            org = insert("organisations", {"name": f"B9S4C-{run}", "slug": f"b9s4c-{run}"})
            created["orgs"].append(org)
            body = f"B9S4C-{run}"
            created["bodies"].append(insert("accrediting_bodies", {
                "organisation_id": org, "short_name": body, "full_name": f"B9S4C {run}",
                "cycle_config": {}, "category_taxonomy": {}}))
            for k, role in (("A", "eventar_staff"), ("C", "body_admin")):
                password = secrets.token_urlsafe(18)[:24]
                email = f"b9s4c-{k.lower()}-{secrets.token_hex(4)}@rls-test.invalid"
                r = c.post("/auth/v1/admin/users", json={"email": email, "password": password, "email_confirm": True})
                assert r.status_code == 200, r.status_code
                created["users"].append(r.json()["id"])
                created["staff"].append(insert("staff", {"email": email, "full_name": f"B9S4C {k}", "role": role,
                                                         "organisation_id": org, "status": "active"}))
                r = httpx.post(f"{settings.SUPABASE_URL}/auth/v1/token?grant_type=password",
                               headers={"apikey": settings.SUPABASE_ANON_KEY}, json={"email": email, "password": password})
                assert r.status_code == 200, r.status_code
                tokens[k] = r.json()["access_token"]
                auth[k] = {"Authorization": f"Bearer {tokens[k]}"}
        ctx = {"run": run, "org": org, "bodies": {"A": body}, "auth": auth, "tokens": tokens,
               "client": TestClient(app), "created": created, "term": f"B9S4C{run}"}
        mock_ready()
        old_chunker = mock_follows_chunker(psql)
        ctx["version"] = register(ctx, pdf(ctx["term"]), "v1")
        approve_and_ingest(ctx, ctx["version"])
        yield ctx
    finally:
        if old_chunker is not None:
            mock_restore_chunker(psql, old_chunker)
        teardown(created)
        shutil.rmtree(settings.RAG_STORE_DIR, ignore_errors=True)
        settings.RAG_STORE_DIR = old_store


@pytest.fixture
def staff(ctx, monkeypatch):
    monkeypatch.setenv("RAG_STAFF_JWT", ctx["tokens"]["A"])


@pytest.fixture(scope="module")
def built(ctx):
    with pytest.MonkeyPatch.context() as mp:
        mp.setenv("RAG_STAFF_JWT", ctx["tokens"]["A"])
        assert embed.main(["build", "--index", MOCK_INDEX, "--version", ctx["version"]]) == 0
    return ctx


def ask(ctx, who, query, **extra):
    r = ctx["client"].post("/retrieve", headers=ctx["auth"][who], json={
        "query": query, "use_case": "rule_lookup", "document_families": ["body_rule_source"], **extra})
    assert r.status_code == 200, r.text
    return r.json()


def trace(query_id: str) -> dict:
    return json.loads(psql(
        "select json_build_object('lexical', lexical_ranks, 'vector', vector_ranks, 'fused', fused_ranks, "
        "'pipeline', pipeline_versions, 'latency', latency_by_stage, 'status', gate_status) "
        f"from public.retrieval_traces where query_id = '{uuid.UUID(query_id)}'"))


def cli(capsys, *argv) -> tuple[int, str]:
    code = indexes.main(list(argv))
    captured = capsys.readouterr()
    return code, captured.out + captured.err


def test_assigned_org_gets_hybrid_then_lexical_after_close(built, staff, capsys):
    ctx, org = built, built["org"]
    before = ask(ctx, "C", ctx["term"])
    assert before["pipeline_versions"]["embedding_index"] is None

    code, out = cli(capsys, "assign", "--index", MOCK_INDEX, "--family", "body_rule_source", "--organisation", org)
    assert (code, out.strip()) == (0, "assigned mock-hash-1024 to organisation_private body_rule_source; previous none")
    code, out = cli(capsys, "list")
    assert code == 0 and f"organisation_private body_rule_source {org} mock-hash-1024" in out
    try:
        hybrid = ask(ctx, "C", ctx["term"])
        assert hybrid["status"] == "pass", hybrid
        assert hybrid["pipeline_versions"]["embedding_index"] == "mock-hash-1024"
        assert hybrid["pipeline_versions"]["retriever"] == "hybrid-rrf-v1"
        t = trace(hybrid["query_id"])
        assert t["vector"] and t["fused"] and t["lexical"]
        assert t["pipeline"]["retriever"] == "hybrid-rrf-v1" and set(t["latency"]) == {"retrieve_ms", "embed_ms", "gate_ms"}

        # The english configuration drops all three words; the mock embedder keeps them.
        stop = ask(ctx, "C", "the and of")
        assert stop["status"] == "pass" and stop["results"], stop
        t = trace(stop["query_id"])
        assert t["lexical"] == {} and t["vector"] and t["fused"]
    finally:
        code, out = cli(capsys, "close", "--family", "body_rule_source", "--organisation", org)
    assert (code, out.strip()) == (0, "closed organisation_private body_rule_source; now lexical only")
    after = ask(ctx, "C", ctx["term"])
    assert after["pipeline_versions"]["embedding_index"] is None and after["pipeline_versions"]["retriever"] == "fts-v1"
    assert trace(after["query_id"])["vector"] == {}


def test_evaluation_override_works_with_no_assignment(built):
    out = ask(built, "A", built["term"], response_mode="evaluation", evaluation_embedding_index_id=MOCK_INDEX)
    assert out["pipeline_versions"]["embedding_index"] == "mock-hash-1024"
    assert out["vector_ranks"] and out["fused_ranks"] and out["status"] == "pass"


def test_override_errors(built):
    r = built["client"].post("/retrieve", headers=built["auth"]["A"], json={
        "query": "x", "use_case": "rule_lookup", "document_families": ["body_rule_source"],
        "response_mode": "evaluation", "evaluation_embedding_index_id": str(uuid.uuid4())})
    assert (r.status_code, r.json()) == (400, {"error": "INDEX_NOT_USABLE"})
    r = built["client"].post("/retrieve", headers=built["auth"]["C"], json={
        "query": "x", "use_case": "rule_lookup", "document_families": ["body_rule_source"],
        "evaluation_embedding_index_id": MOCK_INDEX})
    assert (r.status_code, r.json()) == (400, {"error": "INVALID_REQUEST"})


def test_command_refusals(ctx, staff, capsys):
    code, out = cli(capsys, "assign", "--index", MOCK_INDEX, "--family", "body_rule_source")
    assert code == 1 and "never serves global_authority" in out
    code, out = cli(capsys, "status", "--index", MOCK_INDEX, "--to", "retired")
    assert code == 1 and "this status cannot be undone; add --yes" in out
    code, out = cli(capsys, "status", "--index", str(uuid.uuid4()), "--to", "approved")
    assert code == 8 and "not found" in out
    code, out = cli(capsys, "close", "--family", "accreditation_letter", "--organisation", ctx["org"])
    assert code == 5 and "P0002" in out


def test_not_signed_in_exits_2(monkeypatch, capsys):
    monkeypatch.delenv("RAG_STAFF_JWT", raising=False)
    assert cli(capsys, "list")[0] == 2
