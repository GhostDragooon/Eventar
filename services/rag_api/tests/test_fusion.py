"""B9-S4-C reciprocal rank fusion (plan R5.2)."""

import pytest

from rag_api.retrievers.fusion import rrf


def leg(*ids, **cols):
    return [{"chunk_id": i, "rank": 0.5, **cols} for i in ids]


def test_worked_example():
    fused = rrf([leg("A", "B", "C"), leg("B", "D")])
    assert [c["chunk_id"] for c in fused] == ["B", "A", "D", "C"]
    assert [round(c["rank"], 6) for c in fused] == [0.032522, 0.016393, 0.016129, 0.015873]


def test_equal_scores_break_on_chunk_id_ascending():
    fused = rrf([leg("b", "x"), leg("a", "y")])  # b and a both 1/61, x and y both 1/62
    assert [c["chunk_id"] for c in fused] == ["a", "b", "x", "y"]


def test_one_leg_chunk_keeps_its_first_legs_columns():
    fused = rrf([leg("A", review_status="approved"), leg("A", "B", review_status="pending")])
    assert fused[0] == {"chunk_id": "A", "rank": pytest.approx(1 / 61 + 1 / 61), "review_status": "approved"}
    assert fused[1] == {"chunk_id": "B", "rank": pytest.approx(1 / 62), "review_status": "pending"}


def test_keep_cuts_at_100():
    fused = rrf([leg(*[f"c{i:03}" for i in range(150)])])
    assert len(fused) == 100 and fused[-1]["chunk_id"] == "c099"


def test_empty_legs():
    assert rrf([[], []]) == []
