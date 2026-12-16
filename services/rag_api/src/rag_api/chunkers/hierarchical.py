"""Hierarchical chunker, `hier-v1+hk-regulator-v1` (execution plan R4, card B9-S3-B).

Every chunk's text is a slice of the canonical text: no chunk text is
generated, rewritten or augmented. Only `text_for_embedding` adds a header.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from rag_api.parsers.pdf import FUNCTION_WORDS, Element, occurrences

TOKEN = re.compile(r"[A-Za-z0-9]+|[一-鿿]|[^\sA-Za-z0-9]")
SENTENCE_END = frozenset(".!?;。！？；")
CHILD_MAX = 512
CHILD_MIN = 64
PARENT_MAX = 2000


@dataclass(frozen=True)
class Chunk:
    key: int
    parent_key: int | None
    ordinal: int
    section_path: list[str]
    page_start: int
    page_end: int
    text: str
    text_for_embedding: str
    character_start: int
    character_end: int
    token_count: int
    element_ordinals: list[int]


@dataclass(frozen=True)
class _Piece:
    start: int
    end: int
    section_path: list[str]
    ordinals: list[int]


def token_count(text: str) -> int:
    return sum(1 for _ in TOKEN.finditer(text))


def canonical_text(elements: list[Element]) -> str:
    return "\n".join(e.text for e in elements)


def section_paths(elements: list[Element]) -> list[list[str]]:
    stack: list[tuple[int, str]] = []
    paths = []
    for e in elements:
        if e.element_type == "heading":
            stack = [s for s in stack if s[0] < e.level] + [(e.level, e.text)]
        paths.append([t for _, t in stack])
    return paths


def _split(text: str, offset: int) -> list[tuple[int, int]]:
    """Cut one leaf into (start, end) canonical ranges of <= CHILD_MAX tokens."""
    pieces = []
    s = 0
    while True:
        tokens = list(TOKEN.finditer(text, s))
        if len(tokens) <= CHILD_MAX:
            pieces.append((offset + s, offset + len(text)))
            return pieces
        limit = tokens[CHILD_MAX].start()  # a cut before this keeps <= CHILD_MAX tokens
        cut = next(
            (t.end() for t in reversed(tokens[:CHILD_MAX]) if t.group() in SENTENCE_END and text[t.end()].isspace()),
            None,
        )
        if cut is None:
            cut = next((i for i in range(limit - 1, s, -1) if text[i].isspace()), None)
        if cut is None:
            # ponytail: hard cut for a 512-token run with no whitespace (unspaced CJK);
            # the R2.6 rule has no case for it. Revisit with the Stage 5 Chinese corpus.
            cut = tokens[CHILD_MAX - 1].end()
        pieces.append((offset + s, offset + cut))
        s = cut
        while text[s].isspace():
            s += 1


def chunk(
    elements: list[Element],
    *,
    body_short_name: str | None,
    source_title: str,
    declared_version: str,
    effective_from: str | None,
) -> list[Chunk]:
    canonical = canonical_text(elements)
    starts = []
    pos = 0
    for e in elements:
        starts.append(pos)
        pos += len(e.text) + 1
    page = {e.ordinal: e.page for e in elements}

    # 1. Sections: (section_path, heading index or None, [non-heading indexes]).
    sections: list[tuple[list[str], int | None, list[int]]] = [([], None, [])]
    for i, (e, path) in enumerate(zip(elements, section_paths(elements))):
        if e.element_type == "heading":
            sections.append((path, i, []))
        else:
            sections[-1][2].append(i)

    out: list[Chunk] = []

    def emit(piece: _Piece, parent_key: int | None) -> int:
        key = len(out)
        text = canonical[piece.start : piece.end]
        header = f"{body_short_name or 'n/a'} | {source_title} | {declared_version} | effective {effective_from or 'n/a'}"
        pages = [page[o] for o in piece.ordinals]
        first = elements[piece.ordinals[0]]
        row_whole = first.ref and len(piece.ordinals) == 1 and (piece.start, piece.end) == (starts[first.ordinal], starts[first.ordinal] + len(first.text))
        body = first.ref["embed"] if row_whole else text  # a table row is embedded with its column headers; the stored text never has them
        out.append(
            Chunk(
                key=key,
                parent_key=parent_key,
                ordinal=key,
                section_path=piece.section_path,
                page_start=min(pages),
                page_end=max(pages),
                text=text,
                text_for_embedding=f"{header}\n{' > '.join(piece.section_path)}\n\n{body}",
                character_start=piece.start,
                character_end=piece.end,
                token_count=token_count(text),
                element_ordinals=piece.ordinals,
            )
        )
        return key

    def tokens(a: int, b: int) -> int:
        return token_count(canonical[a:b])

    def row(p: _Piece) -> bool:
        return elements[p.ordinals[0]].ref is not None  # a table row is a chunk of its own: never merged

    def merge(a: _Piece, b: _Piece) -> _Piece:
        return _Piece(a.start, b.end, a.section_path, a.ordinals + [o for o in b.ordinals if o not in a.ordinals])

    for path, heading, body in sections:
        if not body:
            continue
        # 2-3. Leaves, split.
        pieces = []
        for i in body:
            e = elements[i]
            leaf_path = path + [e.number] if e.number is not None else path
            for a, b in _split(e.text, starts[i]):
                pieces.append(_Piece(a, b, leaf_path, [e.ordinal]))
        # 4. Merge, one left-to-right pass.
        children: list[_Piece] = []
        cur = pieces[0]
        for nxt in pieces[1:]:
            if not (row(cur) or row(nxt)) and tokens(cur.start, cur.end) < CHILD_MIN and tokens(cur.start, nxt.end) <= CHILD_MAX:
                cur = merge(cur, nxt)
            else:
                children.append(cur)
                cur = nxt
        if (
            children
            and not (row(cur) or row(children[-1]))
            and tokens(cur.start, cur.end) < CHILD_MIN
            and tokens(children[-1].start, cur.end) <= CHILD_MAX
        ):
            cur = merge(children.pop(), cur)
        children.append(cur)
        # 5. Parents, cut at child boundaries above PARENT_MAX tokens.
        first = heading if heading is not None else body[0]
        parts: list[tuple[int, list[_Piece]]] = []
        part_start = starts[first]
        group: list[_Piece] = []
        for c in children:
            if group and tokens(part_start, c.end) > PARENT_MAX:
                parts.append((part_start, group))
                part_start, group = c.start, []
            group.append(c)
        parts.append((part_start, group))
        # 6. Parent part before its children.
        for n, (a, group) in enumerate(parts):
            ordinals = [o for c in group for o in c.ordinals]
            if n == 0 and heading is not None:
                ordinals = [elements[heading].ordinal] + ordinals
            parent = emit(_Piece(a, group[-1].end, path, list(dict.fromkeys(ordinals))), None)
            for c in group:
                emit(c, parent)
    return out


# Known gap register (Ivan, 2026-12-11). HKCP Operational page 8: the 10 points-table cells, split from their row
# and column labels. 5 are coverage gaps; 5 are headings excused only because they head a section path, so unusable.
# All 10 lie outside every child chunk's span, so end-to-end recall can never credit them: each counts as a miss.
# They expire at Stage 5 sign-off. HKAM page 12: the tier 1 points cell, a heading split from its row, excused but
# unusable, and a miss; it expires at the plan line 722 table ruling. Keyed by source sha256, page, the plain cell
# label and its occurrence on that page (not ordinal), so a parser change that only shifts ordinals keeps the key;
# one that changes the cell makes it a gap again. Value: (reason, expiry).
_OP = "00919b631591ae81cc116cda0116bf0be83018bf3066afabb3f7c64b2ee25ae0"
_HKAM = "fe6c07b3c32c48f1a42397087e765bd8066fba1eec089170b2097467333e57be"
KNOWN_GAPS = {(_OP, 8, t, n): (reason, "stage-5-signoff") for t, n, reason in (
    ("25 Points", 1, "known_gap_coverage"), ("30  Points", 1, "known_gap_coverage"),
    ("45 Points", 1, "known_gap_unusable"), ("60 Points", 1, "known_gap_unusable"),
    ("25 Points", 2, "known_gap_coverage"), ("25 Points", 3, "known_gap_coverage"),
    ("25 Points", 4, "known_gap_coverage"), ("45 Points", 2, "known_gap_unusable"),
    ("45 Points", 3, "known_gap_unusable"), ("45 Points", 4, "known_gap_unusable"))} | {
    (_HKAM, 12, "1 – 2 points", 1): ("known_gap_unusable", "plan-722-ruling")}


def coverage(elements: list[Element], chunks: list[Chunk], source_sha256: str | None = None) -> tuple[list[int], list[dict]]:
    """Ingest coverage (Ivan, 2026-12-11). Every non-whitespace character of every parsed element must sit inside a
    child chunk (what is embedded, searched and cited), or its element must be in the skipped-block manifest with a
    reason code. Element-type agnostic: a table's cells are held to the same rule. Returns (ordinals with a gap,
    manifest). The only reason code today: a heading whose own full path starts some child's section_path. The full
    path, not the bare text, so a repeated heading such as "Notes" cannot excuse another one with no body."""
    covered = bytearray(sum(len(e.text) + 1 for e in elements))
    for c in chunks:
        if c.parent_key is not None:
            covered[c.character_start : c.character_end] = b"\1" * (c.character_end - c.character_start)
    in_paths = {tuple(c.section_path[:k]) for c in chunks if c.parent_key is not None for k in range(1, len(c.section_path) + 1)}
    gaps, manifest, pos = [], [], 0
    for e, path, n in zip(elements, section_paths(elements), occurrences(elements)):
        if any(not ch.isspace() and not covered[pos + i] for i, ch in enumerate(e.text)):
            if (key := (source_sha256, e.page, e.text, n)) in KNOWN_GAPS:
                reason, expires = KNOWN_GAPS[key]
                manifest.append({"ordinal": e.ordinal, "reason": reason, "expires": expires})
            elif e.element_type == "heading" and tuple(path) in in_paths:
                manifest.append({"ordinal": e.ordinal, "reason": "heading_in_section_path"})
            else:
                gaps.append(e.ordinal)
        pos += len(e.text) + 1
    return gaps, manifest


_CLAUSE_NUMBER = re.compile(r"\s*(\d+(\.\d+)*\.?|\([a-z0-9]+\))\s*", re.IGNORECASE)


def path_flags(elements: list[Element], chunks: list[Chunk]) -> list[dict]:
    """Flags only, nothing is blocked (Ivan, 2026-12-11): a section path segment that may be a wrapped or truncated
    heading. Per child chunk (by position among children) and path depth: ends on a function word or a hyphen, a
    short fragment (under 4 characters after its number), long (10 or more words, near the 12-word heading limit),
    or its heading's next element starts lowercase. A bare clause number ("2.1", "(a)") is a path segment by design."""
    follows = {e.text: elements[i + 1].text for i, e in enumerate(elements[:-1]) if e.element_type == "heading"}
    out = []
    for n, c in enumerate(c for c in chunks if c.parent_key is not None):
        for depth, seg in enumerate(c.section_path):
            if _CLAUSE_NUMBER.fullmatch(seg):
                continue
            words = seg.split()
            rest = _CLAUSE_NUMBER.sub("", seg, count=1) if _CLAUSE_NUMBER.match(seg) else seg
            flags = [name for name, hit in (
                ("function_word_end", words[-1].lower() in FUNCTION_WORDS),
                ("hyphen_end", seg.rstrip().endswith("-")),
                ("short_fragment", len(rest.strip()) < 4),
                ("long", len(words) >= 10),
                ("next_lowercase", follows.get(seg, " ")[:1].islower()),
            ) if hit]
            if flags:
                out.append({"chunk": n, "depth": depth, "flags": flags})
    return out


def qc_chunks(chunks: list[Chunk], canonical: str) -> tuple[bool, str | None]:
    parents = {c.key for c in chunks if c.parent_key is None}
    children = [c for c in chunks if c.parent_key is not None]
    ok = (
        bool(children)
        and all(canonical[c.character_start : c.character_end] == c.text for c in chunks)
        and all(c.parent_key in parents and token_count(c.text) <= CHILD_MAX for c in children)
    )
    return (True, None) if ok else (False, "QC_CHUNK_INVARIANT")
