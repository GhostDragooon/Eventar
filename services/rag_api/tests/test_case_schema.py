import pytest
from pydantic import ValidationError

from evaluation.schema import Case, Trace

SHA = "a" * 64


def answerable(**over):
    case = {
        "case_id": "dev-0001",
        "question": "How many points are needed?",
        "use_case": "rule_lookup",
        "expected_query_class": "requirement",
        "answerability": "answerable",
        "strata": ["table_lookup"],
        "expected_sources": [{"source_sha256": SHA}],
        "expected_passages": [{"source_sha256": SHA, "quote": "a quote of twenty characters or more"}],
        "dataset_partition": "development",
        "dataset_version": "2026-11-v1",
        "reviewer": None,
        "review_status": "pending",
    }
    case.update(over)
    return case


def unanswerable(**over):
    return answerable(
        **{
            "answerability": "unanswerable",
            "strata": ["unanswerable"],
            "expected_sources": [],
            "expected_passages": [],
            "unanswerable_basis": ["alpha", "beta", "gamma"],
            **over,
        }
    )


def test_valid_cases_load():
    assert Case.model_validate(answerable()).case_id == "dev-0001"
    assert Case.model_validate(unanswerable()).unanswerable_basis == ["alpha", "beta", "gamma"]


@pytest.mark.parametrize("key", ["question", "reviewer", "review_status", "dataset_version"])
def test_missing_field_fails(key):
    case = answerable()
    del case[key]
    with pytest.raises(ValidationError):
        Case.model_validate(case)


@pytest.mark.parametrize(
    "case",
    [
        answerable(strata=["not_a_stratum"]),
        answerable(extra_key=1),
        answerable(case_id="dev-1"),
        answerable(case_id="frz-0001"),
        answerable(case_id="dev-0001\n"),
        answerable(expected_sources=[]),
        answerable(expected_passages=[]),
        answerable(strata=["unanswerable"]),
        answerable(unanswerable_basis=None),
        answerable(expected_sources=[{"source_sha256": "A" * 64}]),
        answerable(expected_passages=[{"source_sha256": SHA, "quote": "too short"}]),
        answerable(expected_passages=[{"source_sha256": SHA, "quote": " " * 25}]),
        answerable(expected_passages=[{"source_sha256": SHA, "quote": "x" * 401}]),
        answerable(expected_passages=[{"source_sha256": "b" * 64, "quote": "x" * 30}]),
        unanswerable(expected_passages=[{"source_sha256": SHA, "quote": "x" * 30}]),
        unanswerable(expected_sources=[{"source_sha256": SHA}]),
        unanswerable(strata=["narrative"]),
        unanswerable(unanswerable_basis=["alpha", "beta"]),
        unanswerable(unanswerable_basis=None),
        unanswerable(unanswerable_basis=["a", "b", " "]),
        unanswerable(unanswerable_basis=["a", "a", "b"]),
        answerable(question="  \n "),
        answerable(expected_passages=[{"source_sha256": SHA, "quote": "e" + " " * 19}]),
    ],
)
def test_invalid_case_fails(case):
    with pytest.raises(ValidationError):
        Case.model_validate(case)


def result(**over):
    return {
        "chunk_id": "c1",
        "source_sha256": SHA,
        "text": "t",
        "source_location": {"page": 1},
        "content_sha256": "c" * 64,
        **over,
    }


def trace(**over):
    return {
        "case_id": "dev-0001",
        "gate_status": "pass",
        "gate_reason_codes": [],
        "results": [result()],
        "stored_text_matches": [True],
        **over,
    }


def test_valid_trace_loads():
    assert Trace.model_validate(trace()).results[0].chunk_id == "c1"


@pytest.mark.parametrize(
    "bad",
    [
        trace(stored_text_matches=[]),
        trace(stored_text_matches=[1]),
        trace(gate_status="fail"),
        trace(results=[], stored_text_matches=[]),
        trace(results=[result()] * 101, stored_text_matches=[True] * 101),
        trace(results=[result(source_sha256="A" * 64)]),
        trace(results=[result(source_location="page 1")]),
    ],
)
def test_invalid_trace_fails(bad):
    with pytest.raises(ValidationError):
        Trace.model_validate(bad)


def test_a_passage_may_carry_a_hash_instead_of_its_words_and_the_words_must_match_the_hash():
    from evaluation.schema import ExpectedPassage, quote_hash

    words = "a quote of twenty characters or more"
    bare = ExpectedPassage(source_sha256=SHA, quote_sha256=quote_hash(words), page=2, quote_start=5, quote_end=40)
    with pytest.raises(ValueError, match="not restored"):
        bare.words()
    assert ExpectedPassage(source_sha256=SHA, quote=words, quote_sha256=quote_hash("  " + words)).words() == words  # whitespace is normalised before hashing
    for bad in ({"quote": words, "quote_sha256": "0" * 64}, {}):
        with pytest.raises(ValueError):
            ExpectedPassage(source_sha256=SHA, **bad)
