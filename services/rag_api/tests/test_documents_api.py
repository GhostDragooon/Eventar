"""B9-S3-C routes against a fake PostgREST: every success path and every error code."""

import hashlib
import json
import uuid

import httpx
import pytest
from fastapi.testclient import TestClient

from rag_api import api, settings
from rag_api.auth.membership import Staff
from rag_api.main import app
from rag_api.routers import documents
from rag_api.versions import CHUNK_VERSION, PARSER_POLICY_VERSION

client = TestClient(app)
AUTH = {"Authorization": "Bearer t.t.t"}
PDF = b"%PDF-1.7 test file"
SHA = hashlib.sha256(PDF).hexdigest()
V = str(uuid.uuid4())
J = str(uuid.uuid4())
DOC = str(uuid.uuid4())
BODY = str(uuid.uuid4())
QUERY = {"filename": "dir/Guide.pdf", "body_short_name": "HKCP", "family": "body_rule_source",
         "declared_version": " 2026 "}


class Fake:
    """Answers PostgREST calls from a queue per 'METHOD path'; records every request."""

    def __init__(self, routes: dict):
        self.routes = {k: list(v) for k, v in routes.items()}
        self.calls: list[tuple[str, str, dict | None]] = []

    def handler(self, request: httpx.Request) -> httpx.Response:
        key = f"{request.method} {request.url.path}"
        body = json.loads(request.content) if request.content else None
        self.calls.append((key, str(request.url.query, "ascii") if isinstance(request.url.query, bytes) else str(request.url.query), body))
        if key not in self.routes or not self.routes[key]:
            raise AssertionError(f"unexpected call {key}")
        answer = self.routes[key].pop(0)
        if isinstance(answer, Exception):
            raise answer
        status, payload = answer
        return httpx.Response(status, json=payload)

    def client(self, *_a):
        return httpx.Client(base_url="http://127.0.0.1:54321", transport=httpx.MockTransport(self.handler))

    def bodies(self, key: str) -> list:
        return [b for k, _q, b in self.calls if k == key]


@pytest.fixture
def as_role(monkeypatch, tmp_path):
    monkeypatch.setattr(settings, "RAG_STORE_DIR", tmp_path)

    def set_role(role="eventar_staff"):
        monkeypatch.setattr(api, "verify_token", lambda _t: {"sub": "u-1", "email": "a@b.c"})
        monkeypatch.setattr(api, "resolve_staff", lambda _t, _c: Staff(id=uuid.uuid4(), role=role, organisation_id=uuid.uuid4()))

    set_role()
    return set_role


@pytest.fixture
def fake(monkeypatch):
    def install(routes):
        f = Fake(routes)
        monkeypatch.setattr(documents, "privileged_client", f.client)
        monkeypatch.setattr(documents, "user_client", f.client)
        return f

    return install


def post_doc(query=QUERY, data=PDF):
    return client.post("/documents", params=query, content=data, headers={**AUTH, "Content-Type": "application/pdf"})


def err(r, status, code):
    assert (r.status_code, r.json()) == (status, {"error": code}), r.text


# ---------------------------------------------------------------- POST /documents

def test_register_new_document_and_version_is_201(as_role, fake, tmp_path):
    f = fake({"GET /rest/v1/accrediting_bodies": [(200, [{"id": BODY}])],
              "GET /rest/v1/documents": [(200, [])],
              "POST /rest/v1/documents": [(201, [{"id": DOC, "family": "body_rule_source", "body_id": BODY}])],
              "GET /rest/v1/document_versions": [(200, [])],
              "POST /rest/v1/document_versions": [(201, [{"id": V}])]})
    r = post_doc({**QUERY, "effective_from": "2026-01-01"})
    assert r.status_code == 201
    assert r.json() == {"document_id": DOC, "document_version_id": V, "source_sha256": SHA, "storage_path": f"local:{SHA}"}
    assert (tmp_path / f"{SHA}.pdf").read_bytes() == PDF
    assert f.bodies("POST /rest/v1/documents")[0] == {
        "scope_type": "global_authority", "body_id": BODY, "family": "body_rule_source", "source_filename": "Guide.pdf",
        "source_mime": "application/pdf", "source_sha256": "\\x" + SHA, "storage_path": f"local:{SHA}", "created_by": "u-1"}
    assert f.bodies("POST /rest/v1/document_versions")[0] == {
        "document_id": DOC, "declared_version": "2026", "parser_policy_version": PARSER_POLICY_VERSION,
        "effective_from": "2026-01-01"}


def test_register_reused_version_is_200(as_role, fake):
    fake({"GET /rest/v1/accrediting_bodies": [(200, [{"id": BODY}])],
          "GET /rest/v1/documents": [(200, [{"id": DOC, "family": "body_rule_source", "body_id": BODY}])],
          "GET /rest/v1/document_versions": [(200, [{"id": V, "effective_from": "2026-01-01"}])]})
    r = post_doc({**QUERY, "effective_from": "2026-01-01"})
    assert r.status_code == 200 and r.json()["document_version_id"] == V


@pytest.mark.parametrize("existing, code", [
    ({"id": DOC, "family": "accreditation_letter", "body_id": BODY}, "FAMILY_MISMATCH"),
    ({"id": DOC, "family": "body_rule_source", "body_id": "other"}, "BODY_MISMATCH"),
])
def test_register_document_mismatch_is_409(as_role, fake, existing, code):
    fake({"GET /rest/v1/accrediting_bodies": [(200, [{"id": BODY}])], "GET /rest/v1/documents": [(200, [existing])]})
    err(post_doc(), 409, code)


def test_register_version_mismatch_is_409(as_role, fake):
    fake({"GET /rest/v1/accrediting_bodies": [(200, [{"id": BODY}])],
          "GET /rest/v1/documents": [(200, [{"id": DOC, "family": "body_rule_source", "body_id": BODY}])],
          "GET /rest/v1/document_versions": [(200, [{"id": V, "effective_from": "2025-01-01"}])]})
    err(post_doc({**QUERY, "effective_from": "2026-01-01"}), 409, "VERSION_MISMATCH")


@pytest.mark.parametrize("rows", [[], [{"id": "a"}, {"id": "b"}]])
def test_register_unknown_or_ambiguous_body_is_400(as_role, fake, rows, tmp_path):
    fake({"GET /rest/v1/accrediting_bodies": [(200, rows)]})
    err(post_doc(), 400, "UNKNOWN_BODY")
    assert list(tmp_path.iterdir()) == []  # nothing stored for a refused request


def test_register_a_docx_records_its_mime_and_parser_policy(as_role, fake):
    f = fake({"GET /rest/v1/accrediting_bodies": [(200, [{"id": BODY}])],
              "GET /rest/v1/documents": [(200, [])],
              "POST /rest/v1/documents": [(201, [{"id": DOC, "family": "body_rule_source", "body_id": BODY}])],
              "GET /rest/v1/document_versions": [(200, [])],
              "POST /rest/v1/document_versions": [(201, [{"id": V}])]})
    assert post_doc({**QUERY, "filename": "Form.docx"}, data=b"PK\x03\x04 body").status_code == 201
    assert f.bodies("POST /rest/v1/documents")[0]["source_mime"].endswith("wordprocessingml.document")
    assert f.bodies("POST /rest/v1/document_versions")[0]["parser_policy_version"] == "docx-python-docx-v1"
    err(post_doc({**QUERY, "filename": "Form.docx"}), 400, "INVALID_FILE")  # a PDF body under a .docx name


@pytest.mark.parametrize("data", [b"not a pdf", b"", b"%PDF-" + b"x" * (25 * 1024 * 1024)])
def test_register_bad_file_is_400(as_role, fake, data):
    fake({})
    err(post_doc(data=data), 400, "INVALID_FILE")


@pytest.mark.parametrize("change", [
    {"filename": "guide.txt"}, {"declared_version": "   "}, {"family": "template_form"},
    {"effective_from": "1 March 2026"}, {"body_short_name": None},
])
def test_register_bad_query_is_400(as_role, fake, change):
    fake({})
    query = {k: v for k, v in {**QUERY, **change}.items() if v is not None}
    err(post_doc(query), 400, "INVALID_REQUEST")


def test_register_unique_violation_is_conflict(as_role, fake):
    fake({"GET /rest/v1/accrediting_bodies": [(200, [{"id": BODY}])],
          "GET /rest/v1/documents": [(200, [])],
          "POST /rest/v1/documents": [(409, {"code": "23505", "message": "dup"})]})
    err(post_doc(), 409, "CONFLICT")


def test_body_admin_cannot_write(as_role, fake):
    as_role("body_admin")
    fake({})
    err(post_doc(), 403, "NOT_AUTHORISED")
    err(client.post(f"/document_versions/{V}/approve", headers=AUTH, json={"approval_basis": "x"}), 403, "NOT_AUTHORISED")
    err(client.post(f"/documents/{V}/processing_jobs", headers=AUTH), 403, "NOT_AUTHORISED")
    err(client.post(f"/processing_jobs/{J}/retry", headers=AUTH), 403, "NOT_AUTHORISED")
    err(client.post(f"/processing_jobs/{J}/cancel", headers=AUTH), 403, "NOT_AUTHORISED")


def test_database_outage_is_503(as_role, fake):
    fake({"GET /rest/v1/accrediting_bodies": [httpx.ConnectError("down")]})
    err(post_doc(), 503, "DB_UNAVAILABLE")


# ---------------------------------------------------------------- approve

def test_approve_calls_the_definer(as_role, fake):
    f = fake({"GET /rest/v1/document_versions": [(200, [{"id": V, "review_status": "pending"}])],
              "POST /rest/v1/rpc/rag_record_document_approval": [(200, str(uuid.uuid4()))]})
    r = client.post(f"/document_versions/{V}/approve", headers=AUTH, json={"approval_basis": "checked"})
    assert r.status_code == 200 and r.json() == {"document_version_id": V, "review_status": "approved"}
    assert f.bodies("POST /rest/v1/rpc/rag_record_document_approval")[0] == {
        "p_document_version_id": V, "p_approval_status": "approved", "p_approval_basis": "checked",
        "p_actor": "u-1", "p_actor_role": "eventar_staff"}


def test_approve_missing_version_is_404(as_role, fake):
    fake({"GET /rest/v1/document_versions": [(200, [])]})
    err(client.post(f"/document_versions/{V}/approve", headers=AUTH, json={"approval_basis": "x"}), 404, "NOT_FOUND")


@pytest.mark.parametrize("path, body", [(f"/document_versions/{V}/approve", {"approval_basis": "  "}),
                                        ("/document_versions/not-a-uuid/approve", {"approval_basis": "x"}),
                                        (f"/document_versions/{V}/approve", {})])
def test_approve_bad_request_is_400(as_role, fake, path, body):
    fake({})
    err(client.post(path, headers=AUTH, json=body), 400, "INVALID_REQUEST")


# ---------------------------------------------------------------- enqueue

def test_enqueue_uses_the_default_key(as_role, fake):
    f = fake({"GET /rest/v1/document_versions": [(200, [{"id": V, "review_status": "approved"}])],
              "POST /rest/v1/rpc/rag_enqueue_processing_job": [(200, J)],
              "GET /rest/v1/processing_jobs": [(200, [{"processing_status": "queued"}])]})
    r = client.post(f"/documents/{V}/processing_jobs", headers=AUTH)
    assert r.status_code == 202
    assert r.json() == {"job_id": J, "processing_status": "queued", "status_url": f"/processing_jobs/{J}"}
    assert f.bodies("POST /rest/v1/rpc/rag_enqueue_processing_job")[0] == {
        "p_document_version_id": V, "p_job_type": "ingest",
        "p_idempotency_key": f"ingest:{V}:{PARSER_POLICY_VERSION}:{CHUNK_VERSION}",
        "p_actor": "u-1", "p_actor_role": "eventar_staff"}


def test_enqueue_takes_the_idempotency_header(as_role, fake):
    f = fake({"GET /rest/v1/document_versions": [(200, [{"id": V, "review_status": "approved"}])],
              "POST /rest/v1/rpc/rag_enqueue_processing_job": [(200, J)],
              "GET /rest/v1/processing_jobs": [(200, [{"processing_status": "queued"}])]})
    client.post(f"/documents/{V}/processing_jobs", headers={**AUTH, "Idempotency-Key": "k-1"})
    assert f.bodies("POST /rest/v1/rpc/rag_enqueue_processing_job")[0]["p_idempotency_key"] == "k-1"


def test_enqueue_refusals(as_role, fake):
    fake({"GET /rest/v1/document_versions": [(200, []), (200, [{"id": V, "review_status": "pending"}]),
                                             (200, [{"id": V, "review_status": "approved"}]),
                                             (200, [{"id": V, "review_status": "approved"}])],
          "POST /rest/v1/rpc/rag_enqueue_processing_job": [(409, {"code": "23505"}), (400, {"code": "22023"})]})
    err(client.post(f"/documents/{V}/processing_jobs", headers=AUTH), 404, "NOT_FOUND")
    err(client.post(f"/documents/{V}/processing_jobs", headers=AUTH), 409, "NOT_APPROVED")
    err(client.post(f"/documents/{V}/processing_jobs", headers=AUTH), 409, "JOB_ALREADY_ACTIVE")
    err(client.post(f"/documents/{V}/processing_jobs", headers=AUTH), 400, "INVALID_REQUEST")


# ---------------------------------------------------------------- read, retry, cancel

def test_read_job_through_the_user_client(as_role, fake):
    as_role("body_admin")  # GET is open to any staff role; RLS decides
    row = {"id": J, "document_version_id": V, "processing_status": "parsing", "current_stage": "parse",
           "attempt_count": 1, "maximum_attempts": 3, "error_code": None, "next_attempt_at": "t",
           "completed_at": None, "cancel_requested_at": "t2"}
    fake({"GET /rest/v1/processing_jobs": [(200, [row]), (200, [])]})
    r = client.get(f"/processing_jobs/{J}", headers=AUTH)
    assert r.status_code == 200
    assert r.json() == {"job_id": J, "document_version_id": V, "processing_status": "parsing", "current_stage": "parse",
                        "attempt_count": 1, "maximum_attempts": 3, "error_code": None, "next_attempt_at": "t",
                        "completed_at": None, "cancel_requested": True}
    err(client.get(f"/processing_jobs/{J}", headers=AUTH), 404, "NOT_FOUND")


def test_retry(as_role, fake):
    fake({"POST /rest/v1/rpc/rag_retry_processing_job": [
        (204, None), (500, {"code": "55000", "message": "job is indexed"}), (409, {"code": "23505"}),
        (500, {"code": "P0002"})]})
    r = client.post(f"/processing_jobs/{J}/retry", headers=AUTH)
    assert r.status_code == 200 and r.json() == {"job_id": J, "processing_status": "queued"}
    err(client.post(f"/processing_jobs/{J}/retry", headers=AUTH), 409, "JOB_STATE")  # 55000 arrives as HTTP 500
    err(client.post(f"/processing_jobs/{J}/retry", headers=AUTH), 409, "JOB_ALREADY_ACTIVE")
    err(client.post(f"/processing_jobs/{J}/retry", headers=AUTH), 404, "NOT_FOUND")


def test_cancel(as_role, fake):
    f = fake({"POST /rest/v1/rpc/rag_request_job_cancel": [(200, "cancelled"), (500, {"code": "55000"})]})
    r = client.post(f"/processing_jobs/{J}/cancel", headers=AUTH)
    assert r.status_code == 200 and r.json() == {"job_id": J, "processing_status": "cancelled", "cancel_requested": True}
    assert f.bodies("POST /rest/v1/rpc/rag_request_job_cancel")[0] == {
        "p_job_id": J, "p_actor": "u-1", "p_actor_role": "eventar_staff"}
    err(client.post(f"/processing_jobs/{J}/cancel", headers=AUTH), 409, "JOB_STATE")


def test_not_authorised_sqlstate_is_403(as_role, fake):
    fake({"POST /rest/v1/rpc/rag_request_job_cancel": [(403, {"code": "42501"})]})
    err(client.post(f"/processing_jobs/{J}/cancel", headers=AUTH), 403, "NOT_AUTHORISED")


@pytest.mark.parametrize("method, path", [("post", "/documents/x/processing_jobs"), ("get", "/processing_jobs/x"),
                                          ("post", "/processing_jobs/x/retry"), ("post", "/processing_jobs/x/cancel")])
def test_malformed_ids_are_400(as_role, fake, method, path):
    fake({})
    err(getattr(client, method)(path, headers=AUTH), 400, "INVALID_REQUEST")


def test_declared_oversize_body_is_refused_before_auth(fake):
    fake({})  # no auth monkeypatch: the request must not get as far as the token check
    r = client.post("/documents", params=QUERY, content=b"%PDF-",
                    headers={"Content-Type": "application/pdf", "Content-Length": str(25 * 1024 * 1024 + 1)})
    err(r, 400, "INVALID_FILE")


def test_store_failure_is_a_json_500(as_role, fake, monkeypatch):
    fake({"GET /rest/v1/accrediting_bodies": [(200, [{"id": BODY}])]})
    monkeypatch.setattr(documents.store, "put", lambda _d: (_ for _ in ()).throw(OSError("disk full")))
    err(post_doc(), 500, "STORE_ERROR")


def test_register_reuse_without_a_date_keeps_the_stored_one(as_role, fake):
    fake({"GET /rest/v1/accrediting_bodies": [(200, [{"id": BODY}])],
          "GET /rest/v1/documents": [(200, [{"id": DOC, "family": "body_rule_source", "body_id": BODY}])],
          "GET /rest/v1/document_versions": [(200, [{"id": V, "effective_from": "2026-01-01"}])]})
    r = post_doc()
    assert r.status_code == 200 and r.json()["document_version_id"] == V
