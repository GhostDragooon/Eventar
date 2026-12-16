"""PDF parser adapter, `pdf-pypdf-v1` (execution plan R4, card B9-S3-B).

Text comes only from the source PDF: lines are stripped, removed or joined
with one space, never rewritten. Heading rules are the R2.6 `hk-regulator-v1`
table.
"""

from __future__ import annotations

import hashlib
import io
import re
from dataclasses import dataclass, replace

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
    ref: dict | None = None  # a table row: {table_id, row, rows, cols, cells, embed}; see parsers/tables.py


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
# (dev-0017: HKCP Guidelines p5, clause 6.1). Ivan, 2026-12-11.
CLAUSE_VERB = re.compile(r"\b(is|are|was|were|be|must|should|may|will|can|shall)\b")
# A numbered line ending on one of these words, or on a hyphen, whose next line is unnumbered, wraps: it is not a
# heading (HKCP Operational p5, clause 6). Ivan, 2026-12-11.
# A numbered line of 10 or more words, mostly lowercase after its number, whose next line is unnumbered, is a
# wrapped sentence, not a heading (HKCP Guidelines p1, clause 3.2). A long title-case line stays a heading and keeps
# its "long" path flag (HKAM p5, 6.14: a known issue). Ivan, 2026-12-11.
FUNCTION_WORDS = ("of", "for", "the", "and", "to", "in", "on", "a", "an", "with", "by", "or", "at", "from", "as", "per")
WRAP_END = re.compile(r"(\b(" + "|".join(FUNCTION_WORDS) + r")|-)\s*$", re.IGNORECASE)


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


def _outside(data: bytes, exclude: dict[int, list[list[float]]]) -> dict[int, str]:
    """Text of the pages that hold a held table, with the table regions cut out (pdfplumber; parse dependency group)."""
    import pdfplumber

    out = {}
    with pdfplumber.open(io.BytesIO(data)) as pdf:
        for p, boxes in exclude.items():
            page = pdf.pages[p - 1]
            for box in boxes:
                page = page.outside_bbox(box)
            out[p] = page.extract_text() or ""
    return out


def _read_lines(data: bytes, exclude: dict[int, list[list[float]]] | None = None) -> list[list[_Line]]:
    try:
        reader = PdfReader(io.BytesIO(data))
        if reader.is_encrypted:
            raise ParseError("encrypted")
        cut = _outside(data, exclude) if exclude else {}
        pages: list[list[_Line]] = []
        for p, page in enumerate(reader.pages, start=1):
            stripped = [s.strip() for s in (cut[p] if p in cut else page.extract_text() or "").split("\n")]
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


def parse_pdf(data: bytes, exclude: dict[int, list[list[float]]] | None = None, rows: list[Element] | None = None) -> ParseResult:
    """`exclude` maps a page to regions (bounding boxes, top-left origin) cut from its text: table regions. `rows` are the
    table elements of the accepted tables; each follows the text of its page (ponytail: a row sits after the page's
    last text element, so its section path can name a heading that comes below the table on the same page)."""
    pages = _read_lines(data, exclude)
    warnings: list[dict] = []
    _remove_page_numbers(pages, warnings)
    _remove_running_lines(pages, warnings)
    _remove_contents(pages, warnings)
    empty_pages = [p for p, lines in enumerate(pages, start=1) if not lines]

    elements: list[Element] = []
    last_item_number: str | None = None  # last list_item since the last heading or clause
    unwrapped: list[tuple[int, str]] = []  # (element index, reason) for each line kept from being a heading
    for lines in pages:
        n = len(lines)
        match = [_match_heading(ln.text) for ln in lines]
        start = [False] * n
        candidate = [False] * n
        wrap: list[str | None] = [None] * n
        for i, ln in enumerate(lines):
            if match[i] is not None:
                start[i] = i == 0 or lines[i - 1].text.endswith(SENTENCE_END) or candidate[i - 1]
            if i + 1 < n and match[i + 1] is None:
                wrap[i] = ("wrapped_clause_verb" if CLAUSE_VERB.search(ln.text)
                           else "wrapped_trailing_word" if WRAP_END.search(ln.text) else None)
                words = ln.text.split()[1:]
                if wrap[i] is None and len(words) >= 9 and sum(w[0].isupper() for w in words) * 2 < len(words):
                    wrap[i] = "wrapped_long_line"
            if start[i] and match[i][0] <= 7 and _is_short(ln.text) and not ln.text.endswith(NO_HEADING_END):
                # The next line is a start line whenever it matches a row: this
                # line, if a candidate, satisfies its "previous line" test.
                nxt = lines[i + 1].text if i + 1 < n else None
                heading = nxt is None or match[i + 1] is not None or nxt[0].isupper() or nxt[0].isdigit()
                candidate[i] = heading and not wrap[i]
                wrap[i] = wrap[i] if heading else None  # a reason code only where a heading was prevented
            else:
                wrap[i] = None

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
                if wrap[i]:
                    unwrapped.append((len(elements), wrap[i]))
            else:
                element_type = "paragraph"
            elements.append(
                Element(len(elements), element_type, text, block[0].page, block[0].number, block[-1].number, level, number)
            )
            i = j
    occ = occurrences(elements)
    warnings += [{"code": "heading_reclassified", "reason": r, "page": elements[k].page,
                  "text_sha256": hashlib.sha256(elements[k].text.encode()).hexdigest(), "occurrence": occ[k]}
                 for k, r in unwrapped]
    elements = _sibling_items(elements, warnings)
    if rows:
        on = {r.page for r in rows}
        merged = [e for p in sorted({e.page for e in elements} | on) for e in [*(x for x in elements if x.page == p), *(r for r in rows if r.page == p)]]
        elements = [replace(e, ordinal=i) for i, e in enumerate(merged)]
        empty_pages = [p for p in empty_pages if p not in on]
    return ParseResult(elements, warnings, len(pages), empty_pages)


def _sibling(a: str | None, b: str | None) -> bool:
    """b is a's next numbered sibling: "8.1" then "8.2"."""
    if not (a and b and "." in a and "." in b):
        return False
    (pa, _, ka), (pb, _, kb) = a.rpartition("."), b.rpartition(".")
    return pa == pb and ka.isdigit() and kb.isdigit() and int(kb) - int(ka) == 1


def occurrences(elements: list[Element]) -> list[int]:
    """Per element, 1 + how many earlier elements on its page have the same text: with the file hash, page and text,
    a key that survives a re-parse which only shifts ordinals."""
    seen: dict[tuple[int, str], int] = {}
    out = []
    for e in elements:
        seen[e.page, e.text] = seen.get((e.page, e.text), 0) + 1
        out.append(seen[e.page, e.text])
    return out


def _sibling_items(elements: list[Element], warnings: list[dict]) -> list[Element]:
    """Rule B (Ivan, 2026-12-11, narrow): a run of at least 2 consecutive numbered sibling headings, each with no body
    and no child, is a list. HKCP Guidelines 8 Exclusions: 8.1 to 8.10 parsed as back-to-back headings, so no chunk
    held them. No body: the next element is a heading or the next sibling. No child: the next element is not numbered
    under it (2.2 then 2.2.1). Each change is a warning with its reason code, keyed by page, text hash and
    occurrence (no source text in the job record)."""
    def bodyless(i: int) -> bool:
        e, nxt = elements[i], elements[i + 1] if i + 1 < len(elements) else None
        if e.element_type != "heading" or not e.number or "." not in e.number:
            return False
        if nxt is not None and (nxt.number or "").startswith(e.number + "."):
            return False
        return nxt is None or nxt.element_type == "heading" or _sibling(e.number, nxt.number)

    out, i, occ = list(elements), 0, occurrences(elements)
    while i < len(elements):
        j = i
        while j + 1 < len(elements) and bodyless(j) and bodyless(j + 1) and \
                _sibling(elements[j].number, elements[j + 1].number):
            j += 1
        for k in range(i, j + 1) if j > i else ():
            out[k] = replace(elements[k], element_type="list_item")
            e = elements[k]
            warnings.append({"code": "heading_reclassified", "reason": "rule_b_bodyless_numbered_sibling", "page": e.page,
                             "text_sha256": hashlib.sha256(e.text.encode()).hexdigest(), "occurrence": occ[k]})
        i = j + 1
    return out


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
