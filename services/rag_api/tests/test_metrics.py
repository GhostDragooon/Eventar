"""Hand-built set: 4 cases, 4 traces. Every expected value is worked out here.

A = "a"*64, B = "b"*64.

dev-0001 answerable. Expected sources A, B. Passages P1 (in A), P2 (in B). Gate pass.
  results: r1 A holds nothing, no location, text matches False
           r2 A holds P1 (across a line break), location, True
           r3..r6 B hold nothing, location, True
           r7 B holds P2, location, True          -> 7 results
dev-0002 answerable. Source A, passage P1. Gate fail, no result.        (zero-result case)
dev-0003 unanswerable. Gate pass, 1 result, location, True.             (wrong pass)
dev-0004 answerable. Source B, passage P2. Gate pass, 1 result: P2 text under source A,
  so it does not count. Location, True.

                              k=5                          k=10 and k=20
document_recall    0001: A,B in top 5 -> 1;  0002: 0;  0004: B absent -> 0     mean 1/3 (all k)
passage_recall     0001: P1 only -> 1/2                    -> 1/6
                   0001: P1,P2 -> 1                                              -> 1/3
passage_precision  0001: 1 of 5 -> 0.2                     -> 0.2/3
                   0001: 2 of 7 -> 2/7                                           -> (2/7)/3
reciprocal_rank    0001: first hit rank 2 -> 0.5           -> 0.5/3 (all k)
source_location    pooled over pass cases: 7+1+1 = 9 results, 8 with a location   -> 8/9
citation_exact     same 9 results, 8 True                                         -> 8/9
sensitivity        unanswerable: 0003 passed -> 0/1                               -> 0
specificity        answerable: 0001, 0004 pass; 0002 fail                         -> 2/3
false_pass_rate    0003 (unanswerable pass) + 0004 (pass, no passage) = 2 of 4    -> 0.5
"""

import pytest

from evaluation.metrics.registry import REGISTRY
from evaluation.schema import Case, Trace

A, B = "a" * 64, "b" * 64
P1 = "first expected passage text"
P2 = "second expected passage text"


def case(n, passages, answerable=True):
    return Case.model_validate(
        {
            "case_id": f"dev-{n:04d}",
            "question": "q",
            "use_case": "rule_lookup",
            "expected_query_class": "requirement",
            "answerability": "answerable" if answerable else "unanswerable",
            "strata": ["narrative" if answerable else "unanswerable"],
            "expected_sources": [{"source_sha256": s} for s, _ in passages],
            "expected_passages": [{"source_sha256": s, "quote": q} for s, q in passages],
            "dataset_partition": "development",
            "dataset_version": "v1",
            "reviewer": None,
            "review_status": "pending",
            **({} if answerable else {"unanswerable_basis": ["x", "y", "z"]}),
        }
    )


def res(source, text="nothing relevant", location=True):
    return {
        "chunk_id": "c",
        "source_sha256": source,
        "text": text,
        "source_location": {"page": 1} if location else {},
        "content_sha256": "c" * 64,
    }


def trace(n, results, matches=None, status="pass"):
    return Trace.model_validate(
        {
            "case_id": f"dev-{n:04d}",
            "gate_status": status,
            "gate_reason_codes": [],
            "results": results,
            "stored_text_matches": [True] * len(results) if matches is None else matches,
        }
    )


PAIRS = [
    (
        case(1, [(A, P1), (B, P2)]),
        trace(
            1,
            [res(A, location=False), res(A, "intro first  expected\npassage text end")]
            + [res(B)] * 4
            + [res(B, P2)],
            [False] + [True] * 6,
        ),
    ),
    (case(2, [(A, P1)]), trace(2, [], status="fail")),
    (case(3, [], answerable=False), trace(3, [res(A)])),
    (case(4, [(B, P2)]), trace(4, [res(A, P2)])),
]

BY_K = {
    "document_recall_at_k": (1 / 3, 1 / 3, 1 / 3),
    "passage_recall_at_k": (1 / 6, 1 / 3, 1 / 3),
    "passage_precision_at_k": (0.2 / 3, (2 / 7) / 3, (2 / 7) / 3),
    "reciprocal_rank": (0.5 / 3, 0.5 / 3, 0.5 / 3),
}
FLAT = {
    "source_location_present": 8 / 9,
    "citation_exact_match": 8 / 9,
    "abstention_sensitivity": 0.0,
    "abstention_specificity": 2 / 3,
    "false_pass_rate": 0.5,
}


def test_registry_names_and_flags():
    assert set(REGISTRY) == set(BY_K) | set(FLAT)
    assert {n for n, m in REGISTRY.items() if m.by_k} == set(BY_K)
    assert {n for n, m in REGISTRY.items() if m.blocking} == {"source_location_present", "citation_exact_match"}


@pytest.mark.parametrize("name", BY_K)
def test_metric_by_k(name):
    got = tuple(REGISTRY[name].fn(PAIRS, k) for k in (5, 10, 20))
    assert got == pytest.approx(BY_K[name])


@pytest.mark.parametrize("name", FLAT)
def test_flat_metric(name):
    assert REGISTRY[name].fn(PAIRS) == pytest.approx(FLAT[name])


def test_no_eligible_case_gives_none():
    for metric in REGISTRY.values():
        assert metric.fn([]) is None
    only_fail = [PAIRS[1]]
    assert REGISTRY["source_location_present"].fn(only_fail) is None
    assert REGISTRY["citation_exact_match"].fn(only_fail) is None
    assert REGISTRY["abstention_sensitivity"].fn(only_fail) is None


def test_metrics_without_k_score_only_the_top_20():
    # P3: the evaluation response is the 100-candidate pool; metrics without k still read the top 20, as before.
    deep = [(case(5, [(A, P1)]), trace(5, [res(A)] * 20 + [res(A, P1, location=False)], [True] * 20 + [False]))]
    assert REGISTRY["source_location_present"].fn(deep) == 1.0
    assert REGISTRY["citation_exact_match"].fn(deep) == 1.0
    assert REGISTRY["false_pass_rate"].fn(deep) == 1.0  # the passage at rank 21 does not save the pass
    assert REGISTRY["passage_recall_at_k"].fn(deep, 100) == 1.0


def test_every_rate_keeps_count_and_denominator():
    recall = REGISTRY["passage_recall_at_k"].fn(PAIRS, 10)
    assert (recall.numerator, recall.denominator) == pytest.approx((1, 3))
    assert (REGISTRY["false_pass_rate"].fn(PAIRS).numerator, REGISTRY["false_pass_rate"].fn(PAIRS).denominator) == (2, 4)


def test_each_passage_counts_with_its_own_source():
    two = case(9, [(A, P1), (B, P2)])
    hit_one = [(two, trace(9, [res(A, P1)]))]
    assert REGISTRY["passage_recall_at_k"].fn(hit_one, 5) == pytest.approx(0.5)
    both = [(two, trace(9, [res(A, P1), res(B, P2)]))]
    assert REGISTRY["passage_recall_at_k"].fn(both, 5) == pytest.approx(1.0)
    wrong_source = [(two, trace(9, [res(B, P1), res(A, P2)]))]  # right text, other document
    assert REGISTRY["passage_recall_at_k"].fn(wrong_source, 5) == 0.0
