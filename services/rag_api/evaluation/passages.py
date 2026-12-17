"""Expected passages of a frozen-set case (Gate 2 scoring rules, Ivan 2026-12-17). Pure functions: corpus text lives in the caller's data.

An anchor is one passage found by a chunk of its source that holds the quote. An anchor whose quote sits in no single chunk is
scored by what it is: a cell range over several table rows is one passage per row, so full credit needs every row; a heading-only
quote is found by any chunk under that heading (heading path scoring). A case whose anchor fits none of these is lost: no passages."""

from collections.abc import Callable
from typing import NamedTuple

from rag_api.normalise import norm


class Chunk(NamedTuple):
    sha: str  # source sha256, hex
    text: str  # normalised, casefolded
    loc: dict  # the chunk's location: table_id and row or rows [first, last] for a table row
    heading: str  # section path joined, normalised, casefolded


def chunk(sha: str, text: str, loc: dict | None, section_path: list[str] | None) -> Chunk:
    return Chunk(sha, norm(text).casefold(), loc or {}, norm(" / ".join(section_path or [])).casefold())


def _row_hit(c: Chunk, table: str, row: int) -> bool:
    if c.loc.get("table_id") != table:
        return False
    first, last = (c.loc["row"],) * 2 if "row" in c.loc else c.loc.get("rows", (1, 0))  # no row info: an empty range
    return first <= row <= last


def passages(anchors: list[dict], chunks: dict[str, Chunk]) -> list[Callable[[str], bool]]:
    """One predicate (chunk id -> found) per passage; [] when a passage is in no chunk, so the case is lost."""
    def pred(test: Callable[[Chunk], bool]) -> Callable[[str], bool]:
        return lambda i: i in chunks and test(chunks[i])

    out = []
    for a in anchors:
        q, sha, cr = norm(a["quote"]).casefold(), a["pdf_sha256"], a.get("cell_range")
        in_text = lambda c, q=q, sha=sha: c.sha == sha and q in c.text
        if any(in_text(c) for c in chunks.values()):
            out.append(pred(in_text))
        elif cr and cr["rows"][1] > cr["rows"][0] and all(
                any(_row_hit(c, cr["table_id"], r) for c in chunks.values()) for r in range(cr["rows"][0], cr["rows"][1] + 1)):
            out += [pred(lambda c, t=cr["table_id"], r=r: _row_hit(c, t, r)) for r in range(cr["rows"][0], cr["rows"][1] + 1)]
        elif any(c.sha == sha and q in c.heading for c in chunks.values()):
            out.append(pred(lambda c, q=q, sha=sha: c.sha == sha and q in c.heading))
        else:
            return []
    return out


def recall_at(ranking: list[str], found: list[Callable[[str], bool]], k: int) -> float:
    """Case recall: the share of its passages that some chunk in the top k finds."""
    return sum(any(p(i) for i in ranking[:k]) for p in found) / len(found)
