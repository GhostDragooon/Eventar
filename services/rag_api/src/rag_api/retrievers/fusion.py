"""Reciprocal rank fusion (plan R5.2). Pure function of the legs."""

K = 60
KEEP = 100


def rrf(legs: list[list[dict]], k: int = K, keep: int = KEEP) -> list[dict]:
    """Score = sum over the legs holding a chunk of 1 / (k + 1-based rank). Sort by score desc, then best (position, leg) asc.
    Each fused candidate keeps the columns of the first leg that holds it; `rank` becomes the fused score."""
    score: dict[str, float] = {}
    first: dict[str, dict] = {}
    best: dict[str, tuple[int, int]] = {}  # (position, leg) of the best place a chunk holds: unique per chunk, so a score tie never reaches the random chunk id
    for li, leg in enumerate(legs):
        for position, c in enumerate(leg, 1):
            cid = str(c["chunk_id"])
            score[cid] = score.get(cid, 0.0) + 1 / (k + position)
            first.setdefault(cid, c)
            best[cid] = min(best.get(cid, (position, li)), (position, li))
    order = sorted(score, key=lambda cid: (-score[cid], best[cid]))[:keep]
    return [{**first[cid], "rank": score[cid]} for cid in order]
