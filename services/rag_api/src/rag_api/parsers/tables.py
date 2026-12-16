"""Table gate (Gate 2, ruling 6). Ingestion only. A table enters the index only when it is reviewed or both parsers agree on it:
the reviewed canonical extraction for this file wins; otherwise pdfplumber and Docling must agree cell for cell on every page of
the table. A table the parsers disagree on is held: its text is cut from the text path and a `table_held_for_review` warning is
recorded, until a person reviews it and saves it as canonical. A reviewed or agreed table reaches the index as one table
element per row (a chunk of its own, carrying its table, row and column references); every table region is cut from the text path."""

from __future__ import annotations

import io
from pathlib import Path

from rag_api import settings
from rag_api.parsers.pdf import Element
from rag_api.parsers.route import (
    TABLES_POLICY_VERSION,
    extract_tables,
    join_pages,
    load_canonical,
    route,
    tables_agree,
)

DOCLING_THREADS = 4  # the setting the comparison ran with


def docling_tables(data: bytes) -> list[dict]:
    """Docling tables as {page, bbox (top-left origin), page_h, cells[{r, c, rs, cs, text}]}; accurate mode, cell matching, CPU."""
    import torch
    from docling.datamodel.accelerator_options import AcceleratorOptions
    from docling.datamodel.base_models import DocumentStream, InputFormat
    from docling.datamodel.pipeline_options import (
        PdfPipelineOptions,
        TableFormerMode,
        TableStructureOptions,
    )
    from docling.document_converter import DocumentConverter, PdfFormatOption

    torch.set_num_threads(DOCLING_THREADS)
    torch.manual_seed(0)
    options = PdfPipelineOptions(
        do_ocr=False, do_table_structure=True,
        table_structure_options=TableStructureOptions(mode=TableFormerMode.ACCURATE, do_cell_matching=True),
        accelerator_options=AcceleratorOptions(num_threads=DOCLING_THREADS, device="cpu"))
    doc = DocumentConverter(format_options={InputFormat.PDF: PdfFormatOption(pipeline_options=options)}).convert(
        DocumentStream(name="source.pdf", stream=io.BytesIO(data))).document
    out = []
    for t in doc.tables:
        prov = t.prov[0]
        height = doc.pages[prov.page_no].size.height
        box = prov.bbox.to_top_left_origin(height)
        out.append({"page": prov.page_no, "bbox": [round(v, 1) for v in (box.l, box.t, box.r, box.b)], "page_h": float(height),
                    "cells": [{"r": c.start_row_offset_idx, "c": c.start_col_offset_idx, "rs": c.end_row_offset_idx - c.start_row_offset_idx,
                               "cs": c.end_col_offset_idx - c.start_col_offset_idx, "text": c.text} for c in t.data.table_cells]})
    return out


def gate(plumber: list[dict], docling: list[dict]) -> dict:
    """{"accepted": [chain, ..], "held": [{"pages": [..], "regions": [(page, bbox), ..]}]}. `plumber` and `docling` hold one table
    per page and table, as `extract_tables` and `docling_tables` return them. A chain of tables over several pages is accepted only
    when every page of it agrees; one disagreeing page holds the whole chain."""
    accepted, held = [], []
    for chain in join_pages(plumber):
        pages = [t for t in plumber if t["page"] in chain["pages"]]
        if all(any(tables_agree(t["cells"], d["cells"]) for d in docling if d["page"] == t["page"]) for t in pages):
            accepted.append(chain)
        else:
            held.append({"pages": chain["pages"], "regions": [(t["page"], t["bbox"]) for t in pages]})
    return {"accepted": accepted, "held": held}


def table_rows(tables: list[dict]) -> list[Element]:
    """One table element per non-empty row of each table {id, pages, cells[{r, c, rs, cs, text}], row_map}. Its text is the
    cell text in reading order, one space between cells, source characters kept. A merged cell appears in every row it spans and is
    marked `spans_from_row` in the reference. `ref.embed` ("header: cell" per cell) steers retrieval only; it never becomes text."""
    out = []
    for t in tables:
        cells = sorted(t["cells"], key=lambda c: (c["r"], c["c"]))
        if not cells:
            continue
        head = {c["c"]: " ".join(c["text"].split()) for c in cells if c["r"] == 0}
        for r in range(max(c["r"] + c["rs"] for c in cells)):
            row = [c for c in cells if c["r"] <= r < c["r"] + c["rs"] and c["text"].strip()]
            if not row:
                continue
            words = [" ".join(c["text"].split()) for c in row]
            ref = {"table_id": t["id"], "row": r, "rows": [r, r], "cols": [min(c["c"] for c in row), max(c["c"] + c["cs"] - 1 for c in row)],
                   "cells": [{"r": c["r"], "c": c["c"], "rs": c["rs"], "cs": c["cs"], "text_len": len(w), **({"spans_from_row": c["r"]} if c["r"] < r else {})}
                             for c, w in zip(row, words, strict=True)],
                   "embed": " ".join(f"{head[c['c']]}: {w}" if head.get(c["c"]) and r else w for c, w in zip(row, words, strict=True))}
            out.append(Element(0, "table", " ".join(words), t["row_map"][r][0][0], r, r, None, None, ref))
    return out


def table_plan(data: bytes, sha256: str, store_dir: Path | None = None) -> tuple[dict[int, list[list[float]]], list[Element], list[dict]]:
    """(regions to cut from the text path, table elements, warnings). Every detected table region is cut. The rows come from
    the reviewed canonical extraction when there is one, else from the tables both parsers agree on; a held table yields a warning
    and no rows. Docling is imported only when a table page has no reviewed extraction."""
    pages = route(data)["pages"]
    if "both" not in pages.values():
        return {}, [], []
    import pdfplumber

    with pdfplumber.open(io.BytesIO(data)) as pdf:
        plumber = [t for n, mode in pages.items() if mode == "both" for t in extract_tables(pdf.pages[n - 1])]
    exclude: dict[int, list[list[float]]] = {}
    for t in plumber:
        exclude.setdefault(t["page"], []).append(t["bbox"])
    if saved := load_canonical(store_dir or settings.RAG_STORE_DIR, sha256, TABLES_POLICY_VERSION):
        return exclude, table_rows(saved["tables"]), []
    result = gate(plumber, docling_tables(data))
    tables = [{"id": f"{sha256[:8]}-p{c['pages'][0]}-{c['pages'][-1]}", "pages": c["pages"], "cells": c["cells"], "row_map": c["row_map"]}
              for c in result["accepted"]]
    return exclude, table_rows(tables), [{"code": "table_held_for_review", "pages": h["pages"]} for h in result["held"]]
