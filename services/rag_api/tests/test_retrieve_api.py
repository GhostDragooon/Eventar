"""B9-S3-D POST /retrieve against a fake PostgREST: validation, roles, trace, response shape."""

import hashlib
import uuid

import httpx
import pytest
from fastapi.testclient import TestClient
from test_documents_api import Fake

from rag_api import api
from rag_api.auth.membership import Staff
from rag_api.main import app
from rag_api.routers import retrieve

client = TestClient(app)
AUTH = {"Authorization": "Bearer t.t.t"}
ORG = uuid.uuid4()
TEXT = "(a) Journal reading earns 5 points per year."
C1 = str(uuid.uuid4())
REQ = {"query": " journal reading ", "use_case": "rule_lookup", "document_families": ["body_rule_source"]}
SEARCH = "POST /rest/v1/rpc/rag_lexical_search"
TRACE = "POST /rest/v1/rpc/rag_record_retrieval_trace"
INDEX = "GET /rest/v1/document_versions"
CHUNKS = "GET /rest/v1/chunks"
RESOLVE = "POST /rest/v1/rpc/rag_resolve_embedding_index"


def cand(cid=C1, **kw):
    return {"chunk_id": cid, "document_version_id": "v", "rank": 0.4, "review_status": "approved",
            "lifecycle_status": "draft", "scope_type": "global_authority", "owner_organisation_id": None, **kw}


def chunk(cid=C1, text=TEXT):
    return {"id": cid, "text": text, "content_sha256": "\\x" + hashlib.sha256(TEXT.encode()).hexdigest(),
            "character_start": 0, "character_end": len(text), "page_start": 2, "page_end": 2,
            "section_path": ["2"], "document_version_id": "v", "chunk_set_id": "set-1",
            "document_versions": {"active_chunk_set_id": "set-1", "declared_version": "2026", "effective_from": "2026-01-01", "effective_to": None,
                                  "review_status": "approved", "lifecycle_status": "draft", "ocr_status": "not_required",
                                  "documents": {"source_filename": "HKCP_Guide.pdf", "family": "body_rule_source",
                                                "source_sha256": "\\x" + "cd" * 32}}}


def happy(**over):
    routes = {RESOLVE: [(200, [])], INDEX: [(200, [{"id": "v"}])], SEARCH: [(200, [cand()])], CHUNKS: [(200, [chunk()])],
              TRACE: [(200, "q")]}
    return {**routes, **over}


@pytest.fixture
def as_role(monkeypatch):
    def set_role(role="eventar_staff"):
        monkeypatch.setattr(api, "verify_token", lambda _t: {"sub": "u-1"})
        monkeypatch.setattr(api, "resolve_staff", lambda _t, _c: Staff(id=uuid.uuid4(), role=role, organisation_id=ORG))

    set_role()
    return set_role


@pytest.fixture
def fake(monkeypatch):
    def install(routes):
        f = Fake(routes)
        monkeypatch.setattr(retrieve, "user_client", f.client)
        return f

    return install


def post(body=REQ):
    return client.post("/retrieve", json=body, headers=AUTH)


def test_pass_shape_and_trace(as_role, fake):
    f = fake(happy())
    r = post()
    assert r.status_code == 200, r.text
    out = r.json()
    assert out["status"] == "pass" and out["gate_reason_codes"] == []
    assert out["resolved_scope"] == {"use_case": "rule_lookup", "document_families": ["body_rule_source"],
                                     "temporal_basis": "current"}
    assert out["pipeline_versions"] == retrieve.PIPELINE and out["pipeline_versions"]["embedding_index"] is None
    [res] = out["results"]
    assert res["chunk_id"] == C1 and res["text"] == TEXT and res["source_title"] == "HKCP_Guide"
    assert res["content_sha256"] == hashlib.sha256(TEXT.encode()).hexdigest() and "source_sha256" not in res
    assert "lexical_ranks" not in out and "stored_text_matches" not in out
    [trace] = f.bodies(TRACE)
    assert trace["p_query_id"] == out["query_id"] and trace["p_gate_status"] == "pass"
    assert trace["p_redacted_query"] == "journal reading"  # stripped
    assert trace["p_candidate_chunk_ids"] == [C1] and trace["p_lexical_ranks"] == {C1: 1}
    assert set(trace["p_latency_by_stage"]) == {"retrieve_ms", "embed_ms", "gate_ms"}
    assert f.bodies(SEARCH) == [{"p_query": "journal or reading", "p_families": ["body_rule_source"], "p_limit": 100}]


def test_trace_query_is_redacted(as_role, fake):
    f = fake(happy())
    post({**REQ, "query": "licence 1234567 for jane@clinic.hk"})
    assert f.bodies(TRACE)[0]["p_redacted_query"] == "licence [number] for [email]"


def test_fail_writes_a_trace_and_returns_no_results(as_role, fake):
    f = fake({RESOLVE: [(200, [])], INDEX: [(200, [{"id": "v"}])], SEARCH: [(200, [cand(review_status="pending")])], TRACE: [(200, "q")]})
    out = post({**REQ, "response_mode": "evaluation"}).json()
    assert out["status"] == "fail" and out["gate_reason_codes"] == ["NO_ELIGIBLE_SOURCE"]
    assert out["results"] == [] and out["stored_text_matches"] == [] and out["lexical_ranks"] == {C1: 1}
    [trace] = f.bodies(TRACE)
    assert trace["p_gate_status"] == "fail" and trace["p_gate_reasons"] == ["NO_ELIGIBLE_SOURCE"]
    assert trace["p_candidate_chunk_ids"] == [C1]


def test_no_active_index_skips_the_search(as_role, fake):
    f = fake({RESOLVE: [(200, [])], INDEX: [(200, [])], TRACE: [(200, "q")]})
    out = post().json()
    assert out["gate_reason_codes"] == ["NO_ACTIVE_INDEX"] and f.bodies(SEARCH) == []
    assert f.bodies(TRACE)[0]["p_candidate_chunk_ids"] == []


def test_evaluation_mode_adds_ranks_matches_and_source_sha(as_role, fake):
    c2 = str(uuid.uuid4())
    fake(happy(**{SEARCH: [(200, [cand(), cand(c2, rank=0.1, review_status="pending")])]}))
    out = post({**REQ, "response_mode": "evaluation"}).json()
    assert out["status"] == "pass" and out["stored_text_matches"] == [True]
    assert out["lexical_ranks"] == {C1: 1, c2: 2} and out["results"][0]["source_sha256"] == "cd" * 32


def test_evaluation_refused_for_body_admin_without_a_trace(as_role, fake):
    as_role("body_admin")
    f = fake({})
    r = post({**REQ, "response_mode": "evaluation"})
    assert r.status_code == 403 and r.json() == {"error": "NOT_AUTHORISED"} and f.calls == []


def test_body_admin_production_is_allowed(as_role, fake):
    as_role("body_admin")
    fake(happy())
    assert post().json()["status"] == "pass"


def test_trace_failure_is_503_and_never_returns_results(as_role, fake):
    fake(happy(**{TRACE: [(500, {"code": "42501"})]}))
    r = post()
    assert r.status_code == 503 and r.json() == {"error": "TRACE_UNAVAILABLE"}


def test_trace_transport_failure_is_503(as_role, fake):
    fake(happy(**{TRACE: [httpx.ConnectError("down")]}))
    assert post().json() == {"error": "TRACE_UNAVAILABLE"}


def test_post_search_gate_fail_writes_a_trace_and_no_results(as_role, fake):
    f = fake(happy(**{CHUNKS: [(200, [chunk(text=TEXT[:-1] + "!")])]}))  # same length, different sha
    out = post().json()
    assert out["status"] == "fail" and out["gate_reason_codes"] == ["EVIDENCE_TEXT_MISMATCH"] and out["results"] == []
    [trace] = f.bodies(TRACE)
    assert trace["p_gate_status"] == "fail" and trace["p_candidate_chunk_ids"] == [C1]


def test_chunk_read_failure_maps_without_a_trace(as_role, fake):
    f = fake(happy(**{CHUNKS: [(503, {"code": "08006"})]}))
    r = post()
    assert r.status_code == 503 and r.json() == {"error": "DB_UNAVAILABLE"} and f.bodies(TRACE) == []


def test_search_failure_maps_without_a_trace(as_role, fake):
    f = fake({RESOLVE: [(200, [])], INDEX: [(200, [{"id": "v"}])], SEARCH: [(503, {"code": "08006"})]})
    r = post()
    assert r.status_code == 503 and r.json() == {"error": "DB_UNAVAILABLE"} and f.bodies(TRACE) == []


@pytest.mark.parametrize("body", [
    {**REQ, "query": "   "},
    {**REQ, "query": "x" * 501},
    {**REQ, "query": "journal\u0000reading"},
    {**REQ, "use_case": "form_field_linking"},
    {**REQ, "document_families": []},
    {**REQ, "document_families": ["body_rule_source", "body_rule_source"]},
    {**REQ, "document_families": ["template_form"]},
    {**REQ, "response_mode": "debug"},
    {**REQ, "client_context": {"relevant_date": "not-a-date"}},
    {**REQ, "client_context": {"organisation_id": str(uuid.uuid4())}},
    {**REQ, "organisation_id": str(uuid.uuid4())},
    {k: v for k, v in REQ.items() if k != "query"},
])
def test_validation_errors_are_400(as_role, fake, body):
    f = fake({})
    r = post(body)
    assert r.status_code == 400 and r.json() == {"error": "INVALID_REQUEST"} and f.calls == []


def test_query_of_500_after_strip_is_accepted(as_role, fake):
    fake(happy())
    assert post({**REQ, "query": "  " + "x" * 500 + "  "}).status_code == 200


def test_missing_token_is_401():
    r = client.post("/retrieve", json=REQ)
    assert r.status_code == 401 and r.json() == {"error": "AUTH_FAILED"}
