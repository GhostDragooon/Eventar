"""B9-S4-B on the local stack: `embed build` and `embed check` with the mock index. Prefix B9S4B.

Fixtures reuse the S3-D builders (plan R5.4 item 7). The document is global_authority under the run's own body, and the
mock index is never assigned here, so retrieval for everyone else is unchanged."""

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
from test_retrieve_integration import approve_and_ingest, pdf, psql, register, teardown

from rag_api import settings
from rag_api.postgrest import send
from rag_api.privileged.client import privileged_client
from rag_api.worker import embed, ingest

pytestmark = pytest.mark.integration

from rag_api.main import app  # noqa: E402 - test_retrieve_integration already skipped a unit run

REP = {"Prefer": "return=representation"}


@pytest.fixture(scope="module")
def ctx(tmp_path_factory):
    run = uuid.uuid4().hex[:8]
    created = {"orgs": [], "bodies": [], "docs": [], "staff": [], "users": []}
    old_store, old_chunker = settings.RAG_STORE_DIR, None
    settings.RAG_STORE_DIR = tmp_path_factory.mktemp(f"b9s4b-{run}")
    try:
        with privileged_client() as c:
            def insert(table, row):
                return send(c, "POST", f"/rest/v1/{table}", json=row, headers=REP)[0]["id"]

            org = insert("organisations", {"name": f"B9S4B-{run}", "slug": f"b9s4b-{run}"})
            created["orgs"].append(org)
            body = f"B9S4B-{run}"
            created["bodies"].append(insert("accrediting_bodies", {
                "organisation_id": org, "short_name": body, "full_name": f"B9S4B {run}",
                "cycle_config": {}, "category_taxonomy": {}}))
            password = secrets.token_urlsafe(18)[:24]
            email = f"b9s4b-{secrets.token_hex(4)}@rls-test.invalid"
            r = c.post("/auth/v1/admin/users", json={"email": email, "password": password, "email_confirm": True})
            assert r.status_code == 200, r.status_code
            created["users"].append(r.json()["id"])
            created["staff"].append(insert("staff", {"email": email, "full_name": "B9S4B", "role": "eventar_staff",
                                                     "organisation_id": org, "status": "active"}))
            r = httpx.post(f"{settings.SUPABASE_URL}/auth/v1/token?grant_type=password",
                           headers={"apikey": settings.SUPABASE_ANON_KEY}, json={"email": email, "password": password})
            assert r.status_code == 200, r.status_code
            token = r.json()["access_token"]
        ctx = {"run": run, "bodies": {"A": body}, "auth": {"A": {"Authorization": f"Bearer {token}"}},
               "client": TestClient(app), "created": created, "token": token}
        mock_ready()
        old_chunker = mock_follows_chunker(psql)
        ctx["v1"] = register(ctx, pdf(f"B9S4B{run}one"), "v1")
        approve_and_ingest(ctx, ctx["v1"])
        ctx["v2"] = register(ctx, pdf(f"B9S4B{run}two"), "v2")
        approve_and_ingest(ctx, ctx["v2"])
        yield ctx
    finally:
        if old_chunker is not None:
            mock_restore_chunker(psql, old_chunker)
        teardown(created)
        shutil.rmtree(settings.RAG_STORE_DIR, ignore_errors=True)
        settings.RAG_STORE_DIR = old_store


@pytest.fixture
def staff(ctx, monkeypatch):
    monkeypatch.setenv("RAG_STAFF_JWT", ctx["token"])


def cli(capsys, *argv) -> tuple[int, dict | None]:
    code = embed.main(list(argv))
    lines = [line for line in capsys.readouterr().out.splitlines() if line.startswith("{")]
    return code, json.loads(lines[-1]) if lines else None


def children(version: str) -> int:
    return int(psql(f"select count(*) from public.chunks c join public.document_versions v on c.chunk_set_id = "
                    f"v.active_chunk_set_id where v.id = '{version}' and c.parent_chunk_id is not null"))


def test_build_fills_only_the_named_version(ctx, staff, capsys):
    v1, v2 = ctx["v1"], ctx["v2"]
    assert children(v1) > 0 and children(v2) > 0
    code, result = cli(capsys, "build", "--index", MOCK_INDEX, "--version", v1)
    assert code == 0, result
    assert result["missing"] == 0 and result["expected"] == children(v1) == result["present"]
    code, result = cli(capsys, "check", "--index", MOCK_INDEX, "--version", v2)
    assert (code, result["missing"], result["present"]) == (6, children(v2), 0)


def test_build_refills_a_deleted_row(ctx, staff, capsys):
    v1 = ctx["v1"]
    chunk = psql(f"select e.chunk_id from public.emb_0b6e00f0 e join public.chunks c on c.id = e.chunk_id "
                 f"join public.document_versions v on c.chunk_set_id = v.active_chunk_set_id where v.id = '{v1}' limit 1")
    with privileged_client() as c:
        send(c, "DELETE", "/rest/v1/emb_0b6e00f0", params={"chunk_id": f"eq.{chunk}"})
    code, result = cli(capsys, "check", "--index", MOCK_INDEX, "--version", v1)
    assert (code, result["missing"]) == (6, 1)
    code, _ = cli(capsys, "build", "--index", MOCK_INDEX, "--version", v1)
    assert code == 0
    assert cli(capsys, "check", "--index", MOCK_INDEX, "--version", v1)[0] == 0


def test_reingest_leaves_old_rows_out_of_present(ctx, staff, capsys):
    v1 = ctx["v1"]
    r = ctx["client"].post(f"/documents/{v1}/processing_jobs",
                           headers={**ctx["auth"]["A"], "Idempotency-Key": f"b9s4b-reingest-{ctx['run']}"})
    assert r.status_code == 202, r.text
    assert ingest.main(["--once", "--version", v1]) == 0
    code, result = cli(capsys, "check", "--index", MOCK_INDEX, "--version", v1)
    assert (code, result["present"], result["missing"]) == (6, 0, children(v1))
    assert cli(capsys, "build", "--index", MOCK_INDEX, "--version", v1)[0] == 0
    assert cli(capsys, "check", "--index", MOCK_INDEX, "--version", v1)[0] == 0


def test_build_output_lines(ctx, staff, capsys):
    assert embed.main(["build", "--index", MOCK_INDEX, "--version", ctx["v1"]]) == 0
    out = capsys.readouterr().out.splitlines()
    assert out[0].startswith("embedded 0 chunks into mock-hash-1024; status ")
    assert json.loads(out[1])["index"] == "mock-hash-1024"


def test_not_found_exits_8(ctx, staff):
    assert embed.main(["check", "--index", str(uuid.uuid4())]) == 8
    assert embed.main(["build", "--index", MOCK_INDEX, "--version", str(uuid.uuid4())]) == 8


def test_fetch_mock_has_nothing_to_fetch(ctx, staff, capsys):
    assert embed.main(["fetch", "--index", MOCK_INDEX]) == 0
    assert capsys.readouterr().out.strip() == "nothing to fetch"


def test_not_signed_in_exits_2(ctx, monkeypatch):
    monkeypatch.delenv("RAG_STAFF_JWT", raising=False)
    assert embed.main(["check", "--index", MOCK_INDEX]) == 2
