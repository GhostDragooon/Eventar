import pytest

from rag_api import scope
from rag_api.gate import GateFail


def code(fn, *args):
    with pytest.raises(GateFail) as e:
        fn(*args)
    return e.value.code


def test_config_carries_page_and_span_for_every_source_without_text():
    cfg = scope.config()
    assert cfg["documents"] and {d["body"] for d in cfg["documents"]} <= set(cfg["bodies"])
    for d in cfg["documents"]:
        assert len(d["source_sha256"]) == 64 and d["body_evidence"]["span_sha256"]
        if d["valid_from"] is not None:
            assert d["period_evidence"]["page"] >= 1 and d["period_evidence"]["end"] > d["period_evidence"]["start"]


@pytest.mark.parametrize("query", [
    "How long is one HKCP CME/CPD cycle?",
    "Under the Medical Council's credit point system, what is the cap?",
    "Which College sends the Academy a summary?",  # one capitalised word before the suffix is not a body name
    "What does the Hong Kong Academy of Medicine require in 2027?",
    "What does the MCHK require in 2040?",  # MCHK's source has a start year and no end
    "Which cycle is 2026-28?",
])
def test_in_scope(query):
    scope.check(query)


@pytest.mark.parametrize("query", [
    "What does the Pharmacy and Poisons Board require?",
    "How many points does the Hong Kong Institute of Certified Public Accountants require?",
    "What changes in the HKCP requirements for the 2029-2031 cycle?",
    "What did HKAM require in 2019?",
    "Does the Singapore Medical Council accept HKCP points?",  # an alias inside a longer name is another body
    "What does the Medical Council of Singapore require?",
])
def test_out_of_scope(query):
    assert code(scope.check, query) == "OUT_OF_SCOPE"


def row(text, path=None):
    return {"text": text, "section_path": path or []}


def test_keys_are_clause_numbers_and_years():
    assert scope.keys("What does clause 6.14 say in 2027?") == ["6.14", "2027"]
    assert scope.keys("How many points per hour?") == []


def test_key_must_be_in_a_top_five_span_with_boundaries():
    scope.check_keys("What does HKAM clause 6.14 cover?", [row("x"), row("body", ["6.14 Reviewers"])])  # heading counts
    assert code(scope.check_keys, "clause 6.1", [row("see 6.14 and 6.1.2")]) == "KEY_NOT_IN_SPAN"
    assert code(scope.check_keys, "in 2027", [row("x")] * 5 + [row("deadline 2027")]) == "KEY_NOT_IN_SPAN"  # rank 6 is outside
    scope.check_keys("no key here", [row("anything")])
