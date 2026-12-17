"""One function per metric. Each returns 0..1, or None when no case is eligible.

Results are in rank order. A fail trace has no results, so it scores 0 in every per-case mean.
"""

from collections.abc import Callable
from typing import NamedTuple

from evaluation.schema import Case, ExpectedPassage, Result, Trace

Pairs = list[tuple[Case, Trace]]


def _normalise(text: str) -> str:
    return " ".join(text.split())


def contains(result: Result, passage: ExpectedPassage) -> bool:
    return result.source_sha256 == passage.source_sha256 and _normalise(passage.words()) in _normalise(result.text)


def _hit(result: Result, case: Case) -> bool:
    return any(contains(result, p) for p in case.expected_passages)


# Metrics without k score the top 20, as before the evaluation response grew to the 100-candidate pool (P3).
TOP = 20


class Rate(float):
    """A rate that keeps its count and denominator, so a report can print 18.5 / 20 beside 0.925."""

    def __new__(cls, total: float, count: int):
        rate = super().__new__(cls, total / count)
        rate.numerator, rate.denominator = total, count
        return rate


def _ratio(total: float, count: int) -> float | None:
    return Rate(total, count) if count else None


def _mean(pairs: Pairs, k: int, value: Callable[[Case, list[Result]], float]) -> float | None:
    values = [value(c, t.results[:k]) for c, t in pairs if c.answerability == "answerable"]
    return _ratio(sum(values), len(values))


def document_recall_at_k(pairs: Pairs, k: int = 10) -> float | None:
    def value(case: Case, top: list[Result]) -> float:
        found = {r.source_sha256 for r in top}
        return sum(s.source_sha256 in found for s in case.expected_sources) / len(case.expected_sources)

    return _mean(pairs, k, value)


def passage_recall_at_k(pairs: Pairs, k: int = 10) -> float | None:
    def value(case: Case, top: list[Result]) -> float:
        return sum(any(contains(r, p) for r in top) for p in case.expected_passages) / len(case.expected_passages)

    return _mean(pairs, k, value)


def passage_precision_at_k(pairs: Pairs, k: int = 10) -> float | None:
    return _mean(pairs, k, lambda case, top: sum(_hit(r, case) for r in top) / len(top) if top else 0.0)


def reciprocal_rank(pairs: Pairs, k: int = 10) -> float | None:
    return _mean(pairs, k, lambda case, top: next((1 / i for i, r in enumerate(top, 1) if _hit(r, case)), 0.0))


def source_location_present(pairs: Pairs) -> float | None:
    results = [r for _, t in pairs if t.gate_status == "pass" for r in t.results[:TOP]]
    return _ratio(sum(bool(r.source_location) for r in results), len(results))


def citation_exact_match(pairs: Pairs) -> float | None:
    matches = [m for _, t in pairs if t.gate_status == "pass" for m in t.stored_text_matches[:TOP]]
    return _ratio(sum(matches), len(matches))


def abstention_sensitivity(pairs: Pairs) -> float | None:
    gates = [t.gate_status for c, t in pairs if c.answerability == "unanswerable"]
    return _ratio(gates.count("fail"), len(gates))


def abstention_specificity(pairs: Pairs) -> float | None:
    gates = [t.gate_status for c, t in pairs if c.answerability == "answerable"]
    return _ratio(gates.count("pass"), len(gates))


def false_pass_rate(pairs: Pairs) -> float | None:
    # An unanswerable case has no expected passage, so any pass on it counts.
    wrong = sum(t.gate_status == "pass" and not any(_hit(r, c) for r in t.results[:TOP]) for c, t in pairs)
    return _ratio(wrong, len(pairs))


class Metric(NamedTuple):
    fn: Callable[..., float | None]
    by_k: bool = False
    blocking: bool = False


REGISTRY: dict[str, Metric] = {
    "document_recall_at_k": Metric(document_recall_at_k, by_k=True),
    "passage_recall_at_k": Metric(passage_recall_at_k, by_k=True),
    "passage_precision_at_k": Metric(passage_precision_at_k, by_k=True),
    "reciprocal_rank": Metric(reciprocal_rank, by_k=True),
    "source_location_present": Metric(source_location_present, blocking=True),
    "citation_exact_match": Metric(citation_exact_match, blocking=True),
    "abstention_sensitivity": Metric(abstention_sensitivity),
    "abstention_specificity": Metric(abstention_specificity),
    "false_pass_rate": Metric(false_pass_rate),
}
