"""Gate 2 reranker: pure reorder, the confidence check, and POST /retrieve with a fake cross-encoder."""

import math

import pytest
from test_retrieve_api import (  # noqa: F401 - fixtures
    AUTH,
    C1,
    CHUNKS,
    REQ,
    SEARCH,
    as_role,
    cand,
    chunk,
    client,
    fake,
    happy,
)
from test_retrieve_hybrid import C2

from rag_api import gate, rerankers, settings
from rag_api.routers import retrieve

VERSION = rerankers.NAMES["minilm"]


def test_reorder_sorts_the_head_by_score_keeps_ties_and_leaves_the_tail():
    cs = [{"chunk_id": c, "rank": 0.03} for c in "abcd"]
    out = rerankers.reorder(cs, [1.0, 5.0, 5.0])
    assert [c["chunk_id"] for c in out] == ["b", "c", "a", "d"]  # tie b/c keeps fused order; d was never reranked
    assert [c.get("rerank_score") for c in out] == [5.0, 5.0, 1.0, None]
    assert out[0]["rank"] > out[1]["rank"] > out[2]["rank"] > 0.03 and out[3]["rank"] == 0.03


@pytest.mark.parametrize("top, minimum, fails", [(5.0, 6.0, True), (6.0, 6.0, False), (-9.0, None, False), (None, 6.0, False), (float("nan"), 6.0, True)])
def test_confidence_needs_the_calibrated_minimum_only_when_one_is_set(top, minimum, fails):
    if fails:
        with pytest.raises(gate.GateFail, match="LOW_CONFIDENCE"):
            gate.check_rerank_confidence(top, minimum)
    else:
        gate.check_rerank_confidence(top, minimum)


class Scorer:
    def __init__(self, scores):
        self.scores, self.calls = scores, []

    def score(self, query, texts):
        self.calls.append((query, texts))
        return self.scores


@pytest.fixture
def reranked(monkeypatch):
    def install(scores, minimum=None):
        s = Scorer(scores)
        monkeypatch.setattr(settings, "RAG_RERANKER", "minilm")
        monkeypatch.setattr(settings, "RAG_RERANK_MIN_SCORE", minimum)
        monkeypatch.setattr(rerankers, "get", lambda version: s)
        return s

    return install


def routes(**over):
    both = [chunk(), chunk(C2)]
    texts = [{"id": C1, "text_for_embedding": "first"}, {"id": C2, "text_for_embedding": "second"}]
    return happy(**{SEARCH: [(200, [cand(C1, rank=0.9), cand(C2, rank=0.5)])], CHUNKS: [(200, texts), (200, both)], **over})


def test_reranker_reorders_results_reports_scores_and_records_the_version(as_role, fake, reranked):  # noqa: F811 - fixtures
    s = reranked([-1.0, 3.0])
    fake(routes())
    out = client.post("/retrieve", json={**REQ, "response_mode": "evaluation"}, headers=AUTH).json()
    assert out["status"] == "pass" and [r["chunk_id"] for r in out["results"]] == [C2, C1]
    assert out["reranked_ranks"] == {C2: 1, C1: 2} and out["reranker_scores"] == {C1: -1.0, C2: 3.0}
    assert out["pipeline_versions"]["reranker"] == VERSION and out["pipeline_versions"]["gate"] == retrieve.GATE_VERSION
    assert s.calls == [("journal reading", ["first", "second"])]


def test_a_minimum_makes_a_low_top_score_abstain_and_names_the_gate_version(as_role, fake, reranked):  # noqa: F811 - fixtures
    reranked([-1.0, 3.0], minimum=3.5)
    fake(routes())
    out = client.post("/retrieve", json={**REQ, "response_mode": "evaluation"}, headers=AUTH).json()
    assert (out["status"], out["gate_reason_codes"], out["results"]) == ("fail", ["LOW_CONFIDENCE"], [])
    assert out["pipeline_versions"]["gate"] == retrieve.GATE_RERANK_VERSION and out["reranker_scores"] == {C1: -1.0, C2: 3.0}


def test_an_unavailable_reranker_is_503_never_an_unranked_answer(as_role, fake, reranked, monkeypatch):  # noqa: F811 - fixtures
    reranked([0.0, 0.0])

    def boom(version):
        raise rerankers.RerankerError

    monkeypatch.setattr(rerankers, "get", boom)
    fake(routes())
    r = client.post("/retrieve", json=REQ, headers=AUTH)
    assert (r.status_code, r.json()) == (503, {"error": "RERANKER_UNAVAILABLE"})


def test_the_pinned_cross_encoder_scores_finite_and_orders_a_relevant_passage_first():
    pytest.importorskip("transformers")
    try:
        model = rerankers.get(VERSION)
    except rerankers.RerankerError:
        pytest.skip("weights not in the Hugging Face cache (embed fetch)")
    good, bad = model.score("How many points does a fellow need each year?", ["A fellow needs 50 points each year.", "The venue serves coffee at noon."])
    assert math.isfinite(good) and math.isfinite(bad) and good > bad  # finite: the mmap workaround holds


def test_a_score_does_not_depend_on_the_order_the_texts_arrive_in():
    pytest.importorskip("transformers")
    try:
        model = rerankers.get(VERSION)
    except rerankers.RerankerError:
        pytest.skip("weights not in the Hugging Face cache (embed fetch)")
    texts = [f"A fellow needs {n} points each year, counted over a cycle of {n % 7 + 1} years." * (n % 3 + 1) for n in range(11)]
    assert model.score("points each year", texts) == model.score("points each year", texts[::-1])[::-1]  # same batches whatever the order (F8)


def test_a_short_rerank_pool_logs_the_missing_count(as_role, fake, reranked, caplog):  # noqa: F811 - fixtures
    reranked([3.0])
    fake(routes(**{CHUNKS: [(200, [{"id": C1, "text_for_embedding": "first"}]), (200, [chunk(), chunk(C2)])]}))
    with caplog.at_level("WARNING", logger="rag_api"):
        client.post("/retrieve", json={**REQ, "response_mode": "evaluation"}, headers=AUTH)
    assert "1 of 2 top candidates have no text_for_embedding" in caplog.text
