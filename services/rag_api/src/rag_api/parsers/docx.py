"""DOCX parser adapter, `docx-python-docx-v1` (Stage 5 item 8). Not wired into ingest yet.

Returns the PDF adapter's `ParseResult`, so the chunker and the coverage check run unchanged. Text comes only from
the document body, in order; cell text is joined with one space, never rewritten.

- Paragraph: "Title" or "Heading N" style, 12 words or fewer, not ending in . ; : or , -> heading;
  "List Paragraph" -> list_item; else paragraph. Empty paragraphs are dropped.
- A 1x1 table is a text box: its paragraphs follow the paragraph rules.
- Any other table: one "table" element per group of rows that share a first-column cell (a vertical merge), so a
  merged row label is stated once, beside its rows. Cells are " | "-joined, rows "\n"-joined. A merged cell (across
  columns or down rows) is the same cell object in python-docx; its text is emitted once, at its first position.
- DOCX has no pages: every element is page 1; line_start and line_end are block positions in the body.
- One warning, code "docx_parts", lists every XML part under word/: read, or skipped with a reason code.
"""

from __future__ import annotations

import io
import zipfile

import docx
from docx.table import Table

from rag_api.parsers.pdf import NO_HEADING_END, Element, ParseError, ParseResult

PART_REASONS = {"header": "header_footer_not_indexed", "footer": "header_footer_not_indexed",
                "footnotes": "notes_not_indexed", "endnotes": "notes_not_indexed", "comments": "comments_not_indexed"}


def _text(s: str) -> str:
    return " ".join(s.split())


def _paragraph(p, block: int) -> tuple[str, str, int, int] | None:
    text = _text(p.text)
    if not text:
        return None
    style = p.style.name if p.style is not None else ""
    heading_style = style == "Title" or style.startswith("Heading")
    if heading_style and len(text.split()) <= 12 and not text.endswith(NO_HEADING_END):
        return "heading", text, block, int(style.split()[-1]) + 1 if style.split()[-1].isdigit() else 1
    return ("list_item" if style == "List Paragraph" else "paragraph"), text, block, 0


def _table(t: Table, block: int) -> list[tuple[str, str, int, int]]:
    rows = [row.cells for row in t.rows]
    if len(rows) == 1 and len(rows[0]) == 1:
        return [x for p in rows[0][0].paragraphs if (x := _paragraph(p, block))]
    seen: set = set()
    groups: list[list[str]] = []
    first = None
    for cells in rows:
        line = []
        for c in cells:
            if c._tc in seen:
                continue
            seen.add(c._tc)
            if text := _text(c.text):
                line.append(text)
        if first is None or cells[0]._tc is not first:
            groups.append([])
            first = cells[0]._tc
        if line:
            groups[-1].append(" | ".join(line))
    return [("table", "\n".join(g), block, 0) for g in groups if g]


def _parts(data: bytes) -> dict:
    read, skipped = ["word/document.xml"], []
    for name in sorted(zipfile.ZipFile(io.BytesIO(data)).namelist()):
        if not (name.startswith("word/") and name.endswith(".xml")) or name in read:
            continue
        stem = name.removeprefix("word/").removesuffix(".xml").rstrip("0123456789")
        skipped.append({"part": name, "reason": PART_REASONS.get(stem, "non_text_part")})
    return {"code": "docx_parts", "read": read, "skipped": skipped}


def parse_docx(data: bytes) -> ParseResult:
    try:
        d = docx.Document(io.BytesIO(data))
    except Exception as exc:  # noqa: BLE001 - python-docx raises several types for a damaged or non-DOCX file
        raise ParseError(type(exc).__name__) from None
    raw: list[tuple[str, str, int, int]] = []
    for block, item in enumerate(d.iter_inner_content()):
        if isinstance(item, Table):
            raw += _table(item, block)
        elif x := _paragraph(item, block):
            raw.append(x)
    elements = [Element(i, kind, text, 1, block, block, level or None, None)
                for i, (kind, text, block, level) in enumerate(raw)]
    return ParseResult(elements, [_parts(data)], 1, [])
