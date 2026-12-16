"""Reranker registry (Gate 2 rebuild, 2026-12-17). One local open-weight cross-encoder reorders the fused top `TOP` candidates.

Chosen on tune by the rule fixed before the run: gte-reranker-modernbert-base replaced this one only if its paired R@5 interval excluded 0, and
it did not. `transformers` is imported only inside the local loader, so importing this package works without the `embed` dependency group."""

import functools
import threading

TOP = 20
NAMES = {"minilm": "cross-encoder/ms-marco-MiniLM-L-6-v2@233902d25c440f23af6f7d6e94d2946bac0bee0a"}


class RerankerError(Exception):
    code = "RERANKER_UNAVAILABLE"


_lock = threading.Lock()


def get(version: str):
    """One instance per version per process."""
    with _lock:
        return _load(version)


@functools.cache
def _load(version: str) -> Reranker:
    if version not in NAMES.values():
        raise RerankerError
    from rag_api.rerankers.local import LocalReranker
    return LocalReranker(version)


def reorder(candidates: list[dict], scores: list[float]) -> list[dict]:
    """The first len(scores) candidates sorted by score desc (ties keep fused order), then the rest as they were. `rank` of a reranked
    candidate is 1 + a descending fraction, above every fused score, so `gate.pick` keeps this order; `rerank_score` carries the raw logit."""
    n = len(scores)
    order = sorted(range(n), key=lambda i: (-scores[i], i))
    head = [{**candidates[i], "rank": 1 + (n - p) / (n + 1), "rerank_score": scores[i]} for p, i in enumerate(order)]
    return head + candidates[n:]
