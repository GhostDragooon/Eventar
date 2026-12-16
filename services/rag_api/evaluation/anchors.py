"""Table-case anchors (Gate 2). An approved quote is canonical: an anchor is valid only if it holds the whole approved quote,
or its key where one exists. Uniqueness on the page is secondary. Quotes, keys and canonical text pass through one normaliser
(`rag_api.parsers.route._norm`: white space collapsed, a line-wrap gap after a hyphen closed, so "co- author" equals "co-author").

A table anchor is a cell range: {"table_id", "rows": [first, last], "cols": [first, last]}, both ends inclusive. Its text is the
text of the canonical cells whose top-left corner lies in the range, row by row, joined with one space."""

from __future__ import annotations

from rag_api.parsers.route import _norm as norm


def _reading_order(table: dict) -> list[dict]:
    return sorted(table["cells"], key=lambda c: (c["r"], c["c"]))


def range_text(table: dict, rows: list[int], cols: list[int]) -> str:
    cells = [c for c in _reading_order(table) if rows[0] <= c["r"] <= rows[1] and cols[0] <= c["c"] <= cols[1]]
    return " ".join(t for c in cells if (t := norm(c["text"])))


def locate(table: dict, quote: str) -> dict | None:
    """The smallest cell range holding `quote` once, or None when the table holds it zero times or more than once."""
    cells = [(c, t) for c in _reading_order(table) if (t := norm(c["text"]))]
    text = " ".join(t for _, t in cells)
    q = norm(quote)
    if not q or text.count(q) != 1:
        return None
    start, at = text.index(q), 0
    hit = []
    for c, t in cells:
        if at < start + len(q) and start < at + len(t):
            hit.append(c)
        at += len(t) + 1
    return {"rows": [min(c["r"] for c in hit), max(c["r"] + c["rs"] - 1 for c in hit)],
            "cols": [min(c["c"] for c in hit), max(c["c"] + c["cs"] - 1 for c in hit)]}


def guard(approved: str, anchor_text: str, key: str | None = None) -> str | None:
    """None when the anchor is valid, else why not. With a key, the key alone is enough; without one, the whole quote is needed."""
    a = norm(anchor_text)
    if norm(approved) in a or (key and norm(key) in a):
        return None
    return "anchor lacks the key" if key else "anchor lacks the whole approved quote"
