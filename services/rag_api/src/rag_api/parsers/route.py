"""Parser routing policy `route-v1` (rulings 2026-12-13). Ingestion only: the API process never imports this module.

DOCX -> direct OOXML extraction. PDF with form fields -> field extraction. Flat PDF -> a page with a detected table of two
or more columns goes to both table parsers (pdfplumber and Docling); any other page, and any one-column "table", goes to
the text layer only. A table at the top of page n+1 with the same column count and edges and no header row continues the
table on page n. Table pairs that agree cell for cell are accepted; the rest wait for a person. The reviewed tables are the
canonical extraction, stored under the source's SHA-256, and a file is parsed again only when that hash or a policy changes."""

from __future__ import annotations

import io
import json
import re
import zipfile
from importlib.metadata import version
from pathlib import Path

from pypdf import PdfReader

ROUTING_POLICY_VERSION = "route-v1"
TABLES_POLICY_VERSION = "tables-v1"  # table settings and join rules below; the PDF text parser has its own version
LINES = {"vertical_strategy": "lines", "horizontal_strategy": "lines"}  # the detector settings the comparison used
EDGE_TOL = 3.0  # points: left and right edges of a continuation match its predecessor within this
TOP_FRACTION = 0.25  # a continuation starts in the top quarter of its page


def parser_versions() -> dict:
    return {"pdfplumber": version("pdfplumber"), "docling": version("docling")}


def _norm(text: str) -> str:
    return re.sub(r"(?<=\S-) (?=[a-z])", "", re.sub(r"\s+", " ", text or "").strip())


def extract_tables(page) -> list[dict]:
    """pdfplumber tables of two or more columns on one page: {page, bbox, page_h, cells[{r, c, rs, cs, text}]}. Text is raw."""
    out = []
    for t in page.find_tables(LINES):
        rows = t.extract()
        xs = sorted({round(v, 1) for r in t.rows for b in r.cells if b for v in (b[0], b[2])})
        ys = sorted({round(v, 1) for r in t.rows for b in r.cells if b for v in (b[1], b[3])})
        cells = []
        for ri, r in enumerate(t.rows):
            for ci, b in enumerate(r.cells):
                if b:
                    c0, c1, r0, r1 = (xs.index(round(b[0], 1)), xs.index(round(b[2], 1)),
                                      ys.index(round(b[1], 1)), ys.index(round(b[3], 1)))
                    cells.append({"r": r0, "c": c0, "rs": r1 - r0, "cs": c1 - c0, "text": rows[ri][ci] or ""})
        if len(xs) > 2:
            out.append({"page": page.page_number, "bbox": [round(v, 1) for v in t.bbox], "page_h": float(page.height), "cells": cells})
    return out


def route(data: bytes) -> dict:
    """{"policy", "kind": docx | pdf_form | pdf_flat, "pages": {page: "both" | "text"}}; pages only for a flat PDF."""
    if data[:2] == b"PK":
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            if "word/document.xml" in z.namelist():
                return {"policy": ROUTING_POLICY_VERSION, "kind": "docx", "pages": {}}
        raise ValueError("a zip that is not a DOCX")
    if data[:5] != b"%PDF-":
        raise ValueError("neither DOCX nor PDF")
    if PdfReader(io.BytesIO(data)).get_fields():
        return {"policy": ROUTING_POLICY_VERSION, "kind": "pdf_form", "pages": {}}
    import pdfplumber  # parse dependency group only

    with pdfplumber.open(io.BytesIO(data)) as pdf:
        pages = {n: "both" if extract_tables(page) else "text" for n, page in enumerate(pdf.pages, 1)}
    return {"policy": ROUTING_POLICY_VERSION, "kind": "pdf_flat", "pages": pages}


def outside_text(data: bytes, page_number: int) -> str:
    """The text layer of one page with every detected table cut out: what a table page still sends to the text path."""
    import pdfplumber

    with pdfplumber.open(io.BytesIO(data)) as pdf:
        page = pdf.pages[page_number - 1]
        for t in extract_tables(page):
            page = page.outside_bbox(t["bbox"])
        return page.extract_text() or ""


def _ncols(t: dict) -> int:
    return max(c["c"] + c["cs"] for c in t["cells"])


def _nrows(t: dict) -> int:
    return max(c["r"] + c["rs"] for c in t["cells"])


def _first_row(t: dict) -> dict[int, str]:
    return {c["c"]: _norm(c["text"]) for c in t["cells"] if c["r"] == 0}


def continues(chain: dict, t: dict) -> bool:
    """t continues chain: next page, top of page, same column count, same edges, and its first row is not a repeated header
    (more than half of its filled cells equal the chain's header cells)."""
    head, first = _first_row(chain["head"]), {c: v for c, v in _first_row(t).items() if v}
    header = sum(head.get(c) == v for c, v in first.items()) * 2 > len(first)  # most cells repeat the header
    return (t["page"] == chain["pages"][-1] + 1 and t["bbox"][1] <= TOP_FRACTION * t["page_h"] and _ncols(t) == _ncols(chain)
            and abs(t["bbox"][0] - chain["bbox"][0]) <= EDGE_TOL and abs(t["bbox"][2] - chain["bbox"][2]) <= EDGE_TOL and not header)


def join_pages(tables: list[dict]) -> list[dict]:
    """Chains of page tables in document order: {pages, bbox, head, cells, row_map}. `row_map[r]` lists the (page, row) pairs
    that canonical row r came from. A continuation whose first-column cell in its first
    row is empty is merged into the previous row (text appended after a newline); otherwise its rows are appended."""
    chains: list[dict] = []
    for t in tables:
        if not chains or not continues(chains[-1], t):
            chains.append({"pages": [t["page"]], "bbox": t["bbox"], "head": t, "cells": [dict(c) for c in t["cells"]], "page_h": t["page_h"],
                           "row_map": [[(t["page"], r)] for r in range(_nrows(t))]})
            continue
        ch, base, first = chains[-1], _nrows(chains[-1]), _first_row(t)
        merge = not first.get(0)
        last = base - 1
        if merge:
            ch["row_map"][last].append((t["page"], 0))
        ch["row_map"] += [[(t["page"], r)] for r in range(1 if merge else 0, _nrows(t))]
        for c in t["cells"]:
            if merge and c["r"] == 0:
                if c["text"].strip():
                    tgt = next(x for x in ch["cells"] if x["c"] == c["c"] and x["r"] <= last < x["r"] + x["rs"])
                    tgt["text"] = f'{tgt["text"]}\n{c["text"]}'.strip("\n")
                continue
            ch["cells"].append({**c, "r": c["r"] + base - (1 if merge else 0)})
        ch["pages"].append(t["page"])
        ch["bbox"] = t["bbox"]
    return chains


def tables_agree(a: list[dict], b: list[dict]) -> bool:
    """Each table is a list of cells {r, c, rs, cs, text}. Same grid and same normalised text in every cell.
    Hyphen, en dash and em dash compare equal here only; canonical text keeps the source character."""
    key = lambda cells: {(c["r"], c["c"], c["rs"], c["cs"], _norm(re.sub("[–—]", "-", c["text"]))) for c in cells}
    return key(a) == key(b)


def canonical_path(store: Path, sha256: str) -> Path:
    if not re.fullmatch(r"[0-9a-f]{64}", sha256):
        raise ValueError("not a SHA-256")
    return store / "canonical" / f"{sha256}.json"


def load_canonical(store: Path, sha256: str, parser_policy: str) -> dict | None:
    """The reviewed extraction for this exact file, or None: parse. Another parser or routing policy parses again."""
    path = canonical_path(store, sha256)
    if not path.exists():
        return None
    saved = json.loads(path.read_text(encoding="utf-8"))
    ok = saved["parser_policy"] == parser_policy and saved["routing_policy"] == ROUTING_POLICY_VERSION
    return saved if ok else None


def save_canonical(store: Path, sha256: str, parser_policy: str, tables: list[dict]) -> Path:
    """tables: reviewed tables, each {pages, cells (raw text), source: agreed | pdfplumber | docling | hand, original}.
    `original` (the parser grid before the hand fix, one grid per page) is required when source is hand."""
    if any(t["source"] == "hand" and not t.get("original") for t in tables):
        raise ValueError("a hand-fixed table must keep the original parser grid")
    path = canonical_path(store, sha256)
    path.parent.mkdir(parents=True, exist_ok=True)
    body = {"sha256": sha256, "parser_policy": parser_policy, "routing_policy": ROUTING_POLICY_VERSION,
            "parsers": parser_versions(), "tables": tables}
    path.write_text(json.dumps(body, sort_keys=True, ensure_ascii=False), encoding="utf-8")
    return path
