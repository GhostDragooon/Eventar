"""PDF parser adapter, `pdf-pypdf-v1` (execution plan R4, card B9-S3-B).

Text comes only from the source PDF: lines are stripped, removed or joined
with one space, never rewritten. Heading rules are the R2.6 `hk-regulator-v1`
table.
"""

from __future__ import annotations

import hashlib
import io
import re
from dataclasses import dataclass

from pypdf import PdfReader


class ParseError(Exception):
    """pypdf could not read the file, or the file is encrypted."""


@dataclass(frozen=True)
class Element:
    ordinal: int
    element_type: str  # "heading" | "paragraph" | "list_item"
    text: str
    page: int
    line_start: int
    line_end: int
    level: int | None
    number: str | None


@dataclass(frozen=True)
class ParseResult:
    elements: list[Element]
    warnings: list[dict]
    page_count: int
    empty_pages: list[int]


_CN = "一二三四五六七八九十百"
# (pattern, level); level None = dotted row, level = 2 + number of dotted parts.
HEADING_ROWS: list[tuple[re.Pattern[str], int | None]] = [
    (re.compile(r"^(PART|Part)\s+([IVXLC]+|\d+|[A-Z])\b"), 1),
    (re.compile(r"^(APPENDIX|Appendix|ANNEX|Annex|SCHEDULE|Schedule)\s+([A-Z]|\d+|[IVXLC]+)\b"), 1),
    (re.compile(rf"^第[{_CN}\d]+(部分|部|章)"), 1),
    (re.compile(r"^(CHAPTER|Chapter|SECTION|Section)\s+\d+\b"), 2),
    (re.compile(rf"^第[{_CN}\d]+節"), 2),
    (re.compile(r"^(\d+(?:\.\d+){0,4})\.?\s+\S"), None),
    (re.compile(rf"^第[{_CN}\d]+條"), 3),
    (re.compile(r"^\(([a-z])\)\s"), 8),
    (re.compile(r"^\((\d+)\)\s"), 8),
    (re.compile(r"^\(([ivxlc]+)\)\s"), 9),
]

PAGE_NUMBER = re.compile(r"^(page\s+)?\d+(\s*(of|/)\s*\d+)?$", re.IGNORECASE)
TOC_HEAD = re.compile(r"^(table of )?contents$|^目錄$", re.IGNORECASE)
TOC_LINE = re.compile(r"\.{3,}\s*\d+$|\t\d+$")
SENTENCE_END = tuple(".!?;:。！？；：")
NO_HEADING_END = tuple(".;:,。；：，")
CJK = re.compile(r"[一-鿿]")
DIGITS = re.compile(r"\d+")
# A numbered line holding a finite verb whose sentence wraps onto the next line is a clause, not a heading
# (dev-0017: "6.1 The minimum CME/CPD requirement is 90 Points in each three-year" / "Cycle."). Ivan, 2026-12-11.
CLAUSE_VERB = re.compile(r"\b(is|are|was|were|be|must|should|may|will|can|shall)\b")


@dataclass
class _Line:
    page: int
    number: int  # 1-based per page, fixed before any removal
    text: str


def _match_heading(text: str) -> tuple[int, str] | None:
    """(regex level, number) of the first matching R2.6 row, else None."""
    for pattern, level in HEADING_ROWS:
        m = pattern.match(text)
        if not m:
            continue
        if level is None:
            return 2 + len(m.group(1).split(".")), m.group(1)
        if level in (8, 9):
            return level, "(" + m.group(1) + ")"
        return level, m.group(0).strip()
    return None


def _is_short(text: str) -> bool:
    chars = [c for c in text if not c.isspace()]
    if chars and sum(1 for c in chars if CJK.match(c)) * 2 > len(chars):
        return len(text) <= 30
    return len(text.split()) <= 12


def _read_lines(data: bytes) -> list[list[_Line]]:
    try:
        reader = PdfReader(io.BytesIO(data))
        if reader.is_encrypted:
            raise ParseError("encrypted")
        pages: list[list[_Line]] = []
        for p, page in enumerate(reader.pages, start=1):
            stripped = [s.strip() for s in (page.extract_text() or "").split("\n")]
            pages.append([_Line(p, n, s) for n, s in enumerate((s for s in stripped if s), start=1)])
        return pages
    except ParseError:
        raise
    except Exception as exc:  # any pypdf failure is a parse error (R4.2 PARSE_ERROR)
        raise ParseError(type(exc).__name__) from exc


def _remove_page_numbers(pages: list[list[_Line]], warnings: list[dict]) -> None:
    removed = 0
    for i, lines in enumerate(pages):
        kept = [ln for ln in lines if not PAGE_NUMBER.match(ln.text)]
        removed += len(lines) - len(kept)
        pages[i] = kept
    if removed:
        warnings.append({"code": "page_number_removed", "count": removed})


def _remove_running_lines(pages: list[list[_Line]], warnings: list[dict]) -> None:
    def edges(lines: list[_Line]) -> list[int]:
        return sorted({*range(min(2, len(lines))), *range(max(0, len(lines) - 2), len(lines))})

    pages_with: dict[str, set[int]] = {}
    for i, lines in enumerate(pages):
        for j in edges(lines):
            pages_with.setdefault(DIGITS.sub("#", lines[j].text), set()).add(i)
    running = {k for k, on in pages_with.items() if len(on) >= 3 and len(on) * 2 >= len(pages)}
    counts: dict[str, int] = {}
    for i, lines in enumerate(pages):
        drop = {j for j in edges(lines) if DIGITS.sub("#", lines[j].text) in running}
        for j in drop:
            key = DIGITS.sub("#", lines[j].text)
            counts[key] = counts.get(key, 0) + 1
        pages[i] = [ln for j, ln in enumerate(lines) if j not in drop]
    for key, n in counts.items():
        warnings.append({"code": "running_line_removed", "sha256": hashlib.sha256(key.encode()).hexdigest(), "count": n})


def _remove_contents(pages: list[list[_Line]], warnings: list[dict]) -> None:
    flat = [ln for lines in pages for ln in lines]
    dropped: set[int] = set()
    i = 0
    while i < len(flat):
        if not TOC_HEAD.match(flat[i].text):
            i += 1
            continue
        run = [i]
        j = i + 1
        while j < len(flat) and len(run) - 1 < 200 and TOC_LINE.search(flat[j].text):
            run.append(j)
            j += 1
        dropped.update(run)
        warnings.append(
            {"code": "toc_removed", "count": len(run), "first_page": flat[run[0]].page, "last_page": flat[run[-1]].page}
        )
        i = j
    if dropped:
        keep = {id(ln) for k, ln in enumerate(flat) if k not in dropped}
        for p, lines in enumerate(pages):
            pages[p] = [ln for ln in lines if id(ln) in keep]


def parse_pdf(data: bytes) -> ParseResult:
    pages = _read_lines(data)
    warnings: list[dict] = []
    _remove_page_numbers(pages, warnings)
    _remove_running_lines(pages, warnings)
    _remove_contents(pages, warnings)
    empty_pages = [p for p, lines in enumerate(pages, start=1) if not lines]

    elements: list[Element] = []
    last_item_number: str | None = None  # last list_item since the last heading or clause
    for lines in pages:
        n = len(lines)
        match = [_match_heading(ln.text) for ln in lines]
        start = [False] * n
        candidate = [False] * n
        for i, ln in enumerate(lines):
            if match[i] is not None:
                start[i] = i == 0 or lines[i - 1].text.endswith(SENTENCE_END) or candidate[i - 1]
            wrapped_clause = i + 1 < n and match[i + 1] is None and CLAUSE_VERB.search(ln.text) is not None
            if (start[i] and match[i][0] <= 7 and _is_short(ln.text) and not ln.text.endswith(NO_HEADING_END)
                    and not wrapped_clause):
                # The next line is a start line whenever it matches a row: this
                # line, if a candidate, satisfies its "previous line" test.
                nxt = lines[i + 1].text if i + 1 < n else None
                candidate[i] = (
                    nxt is None or match[i + 1] is not None or nxt[0].isupper() or nxt[0].isdigit()
                )

        i = 0
        while i < n:
            j = i + 1
            if not candidate[i]:
                while j < n and not (start[j] or candidate[j] or lines[j - 1].text.endswith(SENTENCE_END)):
                    j += 1
            block = lines[i:j]
            text = " ".join(ln.text for ln in block)
            level: int | None = None
            number: str | None = None
            if candidate[i]:
                element_type = "heading"
                level, number = match[i]
                last_item_number = None
            elif start[i] and match[i][0] >= 8:
                element_type = "list_item"
                level, number = match[i]
                if number in ("(i)", "(v)", "(x)"):
                    level = 8 if last_item_number in ("(h)", "(u)", "(w)") else 9
                last_item_number = number
            elif start[i]:
                element_type = "paragraph"
                level, number = match[i]
                last_item_number = None
            else:
                element_type = "paragraph"
            elements.append(
                Element(len(elements), element_type, text, block[0].page, block[0].number, block[-1].number, level, number)
            )
            i = j
    return ParseResult(elements, warnings, len(pages), empty_pages)


def qc_parse(result: ParseResult) -> tuple[bool, str | None, dict, list[dict]]:
    warnings = [{"code": "empty_page", "page": p} for p in result.empty_pages]
    quality = {
        "page_count": result.page_count,
        "empty_pages": list(result.empty_pages),
        "element_count": len(result.elements),
        "heading_count": sum(1 for e in result.elements if e.element_type == "heading"),
    }
    if not result.elements:
        return False, "QC_NO_TEXT", quality, warnings
    if len(result.empty_pages) * 2 > result.page_count:
        return False, "QC_OCR_REQUIRED", quality, warnings
    return True, None, quality, warnings
