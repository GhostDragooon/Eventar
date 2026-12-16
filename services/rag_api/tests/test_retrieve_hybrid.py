"""B9-S4-C hybrid POST /retrieve against a fake PostgREST: index resolution, fusion, trace fields, error codes."""

import uuid

import pytest
from test_retrieve_api import AUTH, C1, CHUNKS, INDEX, REQ, RESOLVE, SEARCH, TRACE, as_role, cand, chunk, client, fake  # noqa: F401 - fixtures

from rag_api import embedders
from rag_api.routers import retrieve

VECTOR = "POST /rest/v1/rpc/rag_vector_search_0b6e00f0"
MOCK = "0b6e00f0-0000-4000-8000-000000000000"
C2 = str(uuid.uuid4())


def row(family="body_rule_source", index=MOCK, table="emb_0b6e00f0"):
    return {"document_family": family, "embedding_index_id": index, "index_name": "mock-hash-1024",
            "model": "mock/hash-1024", "embedding_version": "mock/hash-1024@1", "storage_table": table}


class Embedder:
    def __init__(self, vector=None, error=False):
        self.vector, self.error, self.queries = vector or [0.0] * 1023 + [1.0], error, []

    def embed_query(self, text):
        self.queries.append(text)
        if self.error:
            raise embedders.EmbedderError()
        return self.vector


@pytest.fixture
def embedder(monkeypatch):
    def install(**kw):
        e = Embedder(**kw)
        monkeypatch.setattr(embedders, "get", lambda version: e)
        return e

    return install


def hybrid(**over):
    routes = {RESOLVE: [(200, [row()])], INDEX: [(200, [{"id": "v"}])], SEARCH: [(200, [cand()])],
              VECTOR: [(200, [cand(C2, rank=0.9), cand()])], CHUNKS: [(200, [chunk()])], TRACE: [(200, "q")]}
    return {**routes, **over}


def post(body=REQ):
    return client.post("/retrieve", json=body, headers=AUTH)


def test_hybrid_fuses_both_legs_and_traces_every_rank(as_role, fake, embedder):
    e = embedder()
    f = fake(hybrid(**{CHUNKS: [(200, [chunk(), chunk(C2)])]}))
    r = post({**REQ, "response_mode": "evaluation"})
    assert r.status_code == 200, r.text
    out = r.json()
    assert out["status"] == "pass"
    assert out["pipeline_versions"] == dict(retrieve.PIPELINE, embedding_index="mock-hash-1024", embedding_version="mock/hash-1024@1", retriever="hybrid-rrf-v1")
    assert retrieve.PIPELINE["embedding_index"] is None  # the module constant is never changed
    assert e.queries == ["journal reading"]
    assert f.bodies(VECTOR) == [{"p_embedding": e.vector, "p_families": ["body_rule_source"], "p_limit": 100}]
    assert f.bodies(RESOLVE) == [{"p_families": ["body_rule_source"], "p_index_id": None}]
    # C1 is lexical 1 and vector 2: 1/61 + 1/62 beats C2 at vector 1 only.
    assert out["lexical_ranks"] == {C1: 1} and out["vector_ranks"] == {C2: 1, C1: 2}
    assert out["fused_ranks"] == {C1: 1, C2: 2}
    [trace] = f.bodies(TRACE)
    assert trace["p_candidate_chunk_ids"] == [C1, C2] and trace["p_fused_ranks"] == {C1: 1, C2: 2}
    assert trace["p_vector_ranks"] == {C2: 1, C1: 2} and trace["p_lexical_ranks"] == {C1: 1}
    assert trace["p_pipeline_versions"]["retriever"] == "hybrid-rrf-v1"
    assert set(trace["p_latency_by_stage"]) == {"retrieve_ms", "embed_ms", "gate_ms"}


def test_no_resolver_rows_is_lexical_only(as_role, fake, embedder):
    e = embedder()
    f = fake({RESOLVE: [(200, [])], INDEX: [(200, [{"id": "v"}])], SEARCH: [(200, [cand()])],
              CHUNKS: [(200, [chunk()])], TRACE: [(200, "q")]})
    out = post({**REQ, "response_mode": "evaluation"}).json()
    assert out["pipeline_versions"] == retrieve.PIPELINE and out["pipeline_versions"]["embedding_index"] is None
    assert out["vector_ranks"] == {} and out["fused_ranks"] == {} and e.queries == []
    [trace] = f.bodies(TRACE)
    assert trace["p_vector_ranks"] == {} and trace["p_fused_ranks"] == {} and trace["p_latency_by_stage"]["embed_ms"] == 0


@pytest.mark.parametrize("rows", [
    [row("body_rule_source")],  # rows for one of two families
    [row("body_rule_source"), row("accreditation_letter", index=str(uuid.uuid4()))],  # two indexes
])
def test_mixed_indexes_fail_with_the_lexical_pipeline(as_role, fake, embedder, rows):
    embedder()
    f = fake({RESOLVE: [(200, rows)], TRACE: [(200, "q")]})
    out = post({**REQ, "document_families": ["body_rule_source", "accreditation_letter"]}).json()
    assert out["status"] == "fail" and out["gate_reason_codes"] == ["MIXED_INDEXES"] and out["results"] == []
    assert out["pipeline_versions"] == retrieve.PIPELINE
    [trace] = f.bodies(TRACE)
    assert trace["p_pipeline_versions"] == retrieve.PIPELINE and trace["p_candidate_chunk_ids"] == []


@pytest.mark.parametrize("table", ["emb_0B6E00F0", "emb_0b6e00f0; drop", "chunks", None])
def test_bad_storage_table_is_500_without_a_trace(as_role, fake, embedder, table):
    embedder()
    f = fake({RESOLVE: [(200, [row(table=table)])]})
    r = post()
    assert r.status_code == 500 and r.json() == {"error": "INDEX_MISCONFIGURED"} and f.bodies(TRACE) == []


def test_resolver_22023_is_index_not_usable(as_role, fake):
    f = fake({RESOLVE: [(400, {"code": "22023"})]})
    r = post({**REQ, "response_mode": "evaluation", "evaluation_embedding_index_id": str(uuid.uuid4())})
    assert r.status_code == 400 and r.json() == {"error": "INDEX_NOT_USABLE"} and f.bodies(TRACE) == []


def test_resolver_42501_is_not_authorised(as_role, fake):
    fake({RESOLVE: [(403, {"code": "42501"})]})
    r = post()
    assert r.status_code == 403 and r.json() == {"error": "NOT_AUTHORISED"}


def test_embedder_error_is_503_never_a_silent_fallback(as_role, fake, embedder):
    embedder(error=True)
    f = fake(hybrid())
    r = post()
    assert r.status_code == 503 and r.json() == {"error": "EMBEDDER_UNAVAILABLE"}
    assert f.bodies(VECTOR) == [] and f.bodies(TRACE) == []


def test_override_is_sent_in_evaluation_mode(as_role, fake, embedder):
    embedder()
    f = fake(hybrid())
    post({**REQ, "response_mode": "evaluation", "evaluation_embedding_index_id": MOCK})
    assert f.bodies(RESOLVE) == [{"p_families": ["body_rule_source"], "p_index_id": MOCK}]


@pytest.mark.parametrize("mode", [{}, {"response_mode": "production"}])
def test_override_in_production_mode_is_400(as_role, fake, mode):
    f = fake({})
    r = post({**REQ, **mode, "evaluation_embedding_index_id": MOCK})
    assert r.status_code == 400 and r.json() == {"error": "INVALID_REQUEST"} and f.calls == []


def test_zero_query_vector_skips_the_vector_leg_and_stays_hybrid(as_role, fake, embedder):
    embedder(vector=[0.0] * 1024)
    f = fake(hybrid(**{VECTOR: []}))
    out = post({**REQ, "response_mode": "evaluation"}).json()
    assert out["status"] == "pass" and out["vector_ranks"] == {} and out["fused_ranks"] == {C1: 1}
    assert out["pipeline_versions"]["retriever"] == "hybrid-rrf-v1" and f.bodies(VECTOR) == []
