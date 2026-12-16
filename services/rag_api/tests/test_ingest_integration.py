"""B9-S3-C on the local stack: routes, worker, cancel, lease recovery, concurrent claims. Prefix B9S3C."""

import io
import os
import secrets
import shutil
import subprocess
import threading
import time
import uuid

import httpx
import pytest
from fastapi.testclient import TestClient
from reportlab.pdfgen import canvas

from rag_api import settings
from rag_api.postgrest import send
from rag_api.privileged.client import privileged_client
from rag_api.versions import CHUNK_VERSION, PARSER_POLICY_VERSION, WORKER_VERSION
from rag_api.worker import ingest

pytestmark = pytest.mark.integration
if os.environ.get("SUPABASE_SERVICE_ROLE_KEY", "unit-test-placeholder") == "unit-test-placeholder":
    pytest.skip("needs the local Supabase stack (export the three variables, see README.md)", allow_module_level=True)

from rag_api.main import app  # noqa: E402 - after the skip, so a unit run never builds the app against placeholders

REP = {"Prefer": "return=representation"}
PSQL = shutil.which("psql") or "/opt/homebrew/opt/libpq/bin/psql"
DB_URL = "postgresql://postgres:postgres@127.0.0.1:54322/postgres"
PAGES = [
    ["1. Introduction", "This guideline sets the rules for continuing education credit.",
     "2. Requirements", "2.1 A Fellow shall earn 90 points in each three-year cycle."],
    ["(a) Journal reading earns 5 points per year.", "(b) Lectures earn 1 point per hour of attendance.",
     "3. Records", "Each Fellow keeps evidence of every activity for six years."],
    ["4. Appeals", "4.1 An appeal is made in writing within 30 days.", "Late appeals are not considered."],
]


def quoted(values) -> str:
    return ",".join(f"'{uuid.UUID(str(v))}'" for v in values) or "'00000000-0000-0000-0000-000000000000'"


def make_pdf(extra: str | None = None) -> bytes:
    """The fixture PDF; `extra` adds one line at the end of page 2."""
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=(595, 842))
    pages = [PAGES[0], PAGES[1] + [extra], PAGES[2]] if extra else PAGES
    for lines in pages:
        y = 780
        for line in lines:
            c.drawString(50, y, line)
            y -= 24
        c.showPage()
    c.save()
    return buf.getvalue()


def psql(sql: str) -> str:
    r = subprocess.run([PSQL, DB_URL, "-v", "ON_ERROR_STOP=1", "-qAt", "-c", sql], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    return r.stdout.strip()


@pytest.fixture(scope="module")
def ctx(tmp_path_factory):
    run = uuid.uuid4().hex[:8]
    created = {"org": None, "body": None, "staff": None, "user": None}
    old_store = settings.RAG_STORE_DIR
    settings.RAG_STORE_DIR = tmp_path_factory.mktemp(f"b9s3c-{run}")
    try:
        with privileged_client() as c:
            def insert(table, row):
                return send(c, "POST", f"/rest/v1/{table}", json=row, headers=REP)[0]["id"]

            created["org"] = insert("organisations", {"name": f"B9S3C-{run}", "slug": f"b9s3c-{run}"})
            body_name = f"B9S3C-{run}"
            created["body"] = insert("accrediting_bodies", {
                "organisation_id": created["org"], "short_name": body_name, "full_name": f"B9S3C {run}",
                "cycle_config": {}, "category_taxonomy": {}})
            password = secrets.token_urlsafe(18)[:24]
            email = f"b9s3c-{secrets.token_hex(4)}@rls-test.invalid"
            r = c.post("/auth/v1/admin/users", json={"email": email, "password": password, "email_confirm": True})
            assert r.status_code == 200, r.status_code
            created["user"] = r.json()["id"]
            created["staff"] = insert("staff", {"email": email, "full_name": "B9S3C staff", "role": "eventar_staff",
                                                "organisation_id": created["org"], "status": "active"})
        r = httpx.post(f"{settings.SUPABASE_URL}/auth/v1/token?grant_type=password",
                       headers={"apikey": settings.SUPABASE_ANON_KEY}, json={"email": email, "password": password})
        assert r.status_code == 200, r.status_code
        yield {"run": run, "body": body_name, "pdf": make_pdf(), "client": TestClient(app),
               "auth": {"Authorization": f"Bearer {r.json()['access_token']}"}}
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
        if created["staff"]:
            with privileged_client() as c:
                send(c, "DELETE", "/rest/v1/staff", params={"id": f"eq.{created['staff']}"})

    def database():
        B, O = quoted([created["body"]] if created["body"] else []), quoted([created["org"]] if created["org"] else [])
        docs = f"select id from public.documents where body_id in ({B})"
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
        delete from public.documents where body_id in ({B});
        delete from public.accrediting_bodies where id in ({B});
        delete from public.organisations where id in ({O});
        """)
        left = psql(f"""select (select count(*) from public.documents where body_id in ({B}))
                         + (select count(*) from public.accrediting_bodies where id in ({B}))
                         + (select count(*) from public.organisations where id in ({O}))""")
        assert left == "0", left

    def delete_user():
        if created["user"]:
            with privileged_client() as c:
                r = c.delete(f"/auth/v1/admin/users/{created['user']}")
                assert r.status_code in (200, 204), r.status_code
                assert c.get(f"/auth/v1/admin/users/{created['user']}").status_code == 404

    step("staff row", delete_staff)
    step("database", database)
    step("auth user", delete_user)
    assert not errors, errors


def register(ctx, declared: str) -> str:
    r = ctx["client"].post("/documents", headers={**ctx["auth"], "Content-Type": "application/pdf"},
                           content=ctx["pdf"], params={"filename": "b9s3c-guide.pdf", "body_short_name": ctx["body"],
                                                       "family": "body_rule_source", "declared_version": declared})
    assert r.status_code == 201, r.text
    return r.json()["document_version_id"]


def approve(ctx, version: str) -> None:
    r = ctx["client"].post(f"/document_versions/{version}/approve", headers=ctx["auth"],
                           json={"approval_basis": "B9S3C test"})
    assert r.status_code == 200, r.text


def enqueue(ctx, version: str) -> dict:
    r = ctx["client"].post(f"/documents/{version}/processing_jobs", headers=ctx["auth"])
    assert r.status_code == 202, r.text
    return r.json()


def claim(version: str, worker: str, lease: int = 120) -> list:
    with privileged_client() as c:
        return send(c, "POST", "/rest/v1/rpc/rag_claim_processing_job", json={
            "p_worker_id": worker, "p_worker_version": WORKER_VERSION, "p_parser_policy_version": PARSER_POLICY_VERSION,
            "p_chunk_version": CHUNK_VERSION, "p_job_type": "ingest", "p_lease_seconds": lease,
            "p_document_version_id": version})


def candidate_run(version: str, job: str) -> str:
    """A candidate parse run of this job with one element and one chunk, as a dead attempt would leave it."""
    run_id, element, chunk = str(uuid.uuid4()), str(uuid.uuid4()), str(uuid.uuid4())
    sha = "\\x" + "00" * 32
    with privileged_client() as c:
        send(c, "POST", "/rest/v1/parse_runs", json={
            "id": run_id, "document_version_id": version, "processing_job_id": job, "parser_name": "pypdf",
            "parser_version": "x", "parser_policy_version": PARSER_POLICY_VERSION, "status": "candidate"})
        send(c, "POST", "/rest/v1/parsed_elements", json={
            "id": element, "document_version_id": version, "parse_run_id": run_id, "ordinal": 0,
            "element_type": "paragraph", "text": "x", "content_sha256": sha, "parser_name": "pypdf", "parser_version": "x"})
        send(c, "POST", "/rest/v1/chunks", json={
            "id": chunk, "document_version_id": version, "parse_run_id": run_id, "chunk_set_id": str(uuid.uuid4()),
            "chunk_version": CHUNK_VERSION, "ordinal": 0, "text": "x", "text_for_embedding": "x",
            "content_sha256": sha, "token_count": 1})
    return run_id


def job_row(job: str) -> dict:
    with privileged_client() as c:
        return send(c, "GET", "/rest/v1/processing_jobs", params={"id": f"eq.{job}", "select": "*"})[0]


def run_rows(run_id: str) -> tuple[str, int, int]:
    status = psql(f"select status from public.parse_runs where id = '{uuid.UUID(run_id)}'")
    elements = int(psql(f"select count(*) from public.parsed_elements where parse_run_id = '{uuid.UUID(run_id)}'"))
    chunks = int(psql(f"select count(*) from public.chunks where parse_run_id = '{uuid.UUID(run_id)}'"))
    return status, elements, chunks


def test_happy_path_and_idempotency(ctx):
    v1 = register(ctx, "v1")
    approve(ctx, v1)
    job = enqueue(ctx, v1)
    assert job["processing_status"] == "queued" and job["status_url"] == f"/processing_jobs/{job['job_id']}"
    assert ingest.main(["--once", "--version", v1]) == 0
    r = ctx["client"].get(job["status_url"], headers=ctx["auth"])
    assert r.status_code == 200 and r.json()["processing_status"] == "indexed", r.text
    assert r.json()["attempt_count"] == 1 and r.json()["cancel_requested"] is False
    V = uuid.UUID(v1)
    active = psql(f"select active_chunk_set_id from public.document_versions where id = '{V}'")
    assert active and psql(f"select processing_status from public.document_versions where id = '{V}'") == "indexed"
    assert psql(f"select parser_policy_version from public.document_versions where id = '{V}'") == PARSER_POLICY_VERSION  # the policy the parse ran under
    children = int(psql(f"select count(*) from public.chunks where chunk_set_id = '{active}' and parent_chunk_id is not null"))
    assert children >= 1
    assert psql(f"select count(*) from public.parse_runs where document_version_id = '{V}' and status = 'approved'") == "1"
    assert "2.1 A Fellow shall earn 90 points" in psql(
        f"select string_agg(text, ' ') from public.chunks where chunk_set_id = '{active}'")

    # 2. Idempotency: the default key returns the same job; retrying an indexed job is a state error.
    again = enqueue(ctx, v1)
    assert again["job_id"] == job["job_id"]
    r = ctx["client"].post(f"/processing_jobs/{job['job_id']}/retry", headers=ctx["auth"])
    assert r.status_code == 409 and r.json() == {"error": "JOB_STATE"}


def test_cancel_cleans_candidate_run(ctx):
    v2 = register(ctx, "v2")
    approve(ctx, v2)
    job = enqueue(ctx, v2)["job_id"]
    assert claim(v2, "B9S3C-test")[0]["job_id"] == job
    run_id = candidate_run(v2, job)
    r = ctx["client"].post(f"/processing_jobs/{job}/cancel", headers=ctx["auth"])
    assert r.status_code == 200 and r.json() == {"job_id": job, "processing_status": "parsing", "cancel_requested": True}
    with privileged_client() as c:
        ingest.cleanup_candidates(ingest.Db(c), job)
        send(c, "POST", "/rest/v1/rpc/rag_finish_cancelled_job", json={"p_job_id": job, "p_worker_id": "B9S3C-test"})
    assert job_row(job)["processing_status"] == "cancelled"
    assert run_rows(run_id) == ("rejected", 0, 0)


def test_expired_lease_is_recovered(ctx):
    v3 = register(ctx, "v3")
    approve(ctx, v3)
    job = enqueue(ctx, v3)["job_id"]
    assert claim(v3, "B9S3C-dead", lease=10)[0]["job_id"] == job
    run_id = candidate_run(v3, job)
    time.sleep(11)
    assert ingest.main(["--once", "--version", v3]) == 0
    row = job_row(job)
    assert row["processing_status"] == "indexed" and row["attempt_count"] == 2
    assert run_rows(run_id) == ("rejected", 0, 0)
    V = uuid.UUID(v3)
    active = psql(f"select active_chunk_set_id from public.document_versions where id = '{V}'")
    assert psql(f"select count(*) from public.chunks where document_version_id = '{V}' "
                f"and chunk_set_id <> '{active}'") == "0"


def test_concurrent_claims_give_one_job(ctx):
    v4 = register(ctx, "v4")
    approve(ctx, v4)
    job = enqueue(ctx, v4)["job_id"]
    results, barrier = [], threading.Barrier(2)

    def worker(name):
        barrier.wait()
        results.append(claim(v4, name))

    threads = [threading.Thread(target=worker, args=(f"B9S3C-c{i}",)) for i in (1, 2)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    got = [r for r in results if r]
    assert len(got) == 1 and got[0][0]["job_id"] == job


def test_unapproved_version_is_refused(ctx):
    v5 = register(ctx, "v5")
    r = ctx["client"].post(f"/documents/{v5}/processing_jobs", headers=ctx["auth"])
    assert r.status_code == 409 and r.json() == {"error": "NOT_APPROVED"}
