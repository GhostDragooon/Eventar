"""Hierarchical chunker, `hier-v1+hk-regulator-v1` (execution plan R4, card B9-S3-B).

Every chunk's text is a slice of the canonical text: no chunk text is
generated, rewritten or augmented. Only `text_for_embedding` adds a header.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from rag_api.parsers.pdf import Element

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
        out.append(
            Chunk(
                key=key,
                parent_key=parent_key,
                ordinal=key,
                section_path=piece.section_path,
                page_start=min(pages),
                page_end=max(pages),
                text=text,
                text_for_embedding=f"{header}\n{' > '.join(piece.section_path)}\n\n{text}",
                character_start=piece.start,
                character_end=piece.end,
                token_count=token_count(text),
                element_ordinals=piece.ordinals,
            )
        )
        return key

    def tokens(a: int, b: int) -> int:
        return token_count(canonical[a:b])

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
            if tokens(cur.start, cur.end) < CHILD_MIN and tokens(cur.start, nxt.end) <= CHILD_MAX:
                cur = merge(cur, nxt)
            else:
                children.append(cur)
                cur = nxt
        if (
            children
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


def coverage(elements: list[Element], chunks: list[Chunk]) -> tuple[list[int], list[dict]]:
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
    for e, path in zip(elements, section_paths(elements)):
        if any(not ch.isspace() and not covered[pos + i] for i, ch in enumerate(e.text)):
            if e.element_type == "heading" and tuple(path) in in_paths:
                manifest.append({"ordinal": e.ordinal, "reason": "heading_in_section_path"})
            else:
                gaps.append(e.ordinal)
        pos += len(e.text) + 1
    return gaps, manifest


def qc_chunks(chunks: list[Chunk], canonical: str) -> tuple[bool, str | None]:
    parents = {c.key for c in chunks if c.parent_key is None}
    children = [c for c in chunks if c.parent_key is not None]
    ok = (
        bool(children)
        and all(canonical[c.character_start : c.character_end] == c.text for c in chunks)
        and all(c.parent_key in parents and token_count(c.text) <= CHILD_MAX for c in children)
    )
    return (True, None) if ok else (False, "QC_CHUNK_INVARIANT")
