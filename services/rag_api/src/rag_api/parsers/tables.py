"""Table gate (Gate 2, ruling 6). Ingestion only. A table enters the index only when it is reviewed or both parsers agree on it:
the reviewed canonical extraction for this file wins; otherwise pdfplumber and Docling must agree cell for cell on every page of
the table. A table the parsers disagree on is held: its text is cut from the text path and a `table_held_for_review` warning is
recorded, until a person reviews it and saves it as canonical. Accepted tables still reach the index through the text path;
their structure arrives with the table-element step of the rebuild."""

from __future__ import annotations

import io
from pathlib import Path

from rag_api import settings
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


def held_regions(data: bytes, sha256: str, store_dir: Path | None = None) -> tuple[dict[int, list[list[float]]], list[dict]]:
    """({page: [bbox, ..]} to cut from the text path, warnings). Nothing is held for a file without table pages and for a file
    with a reviewed canonical extraction. Docling is imported only when a table page has no reviewed extraction."""
    pages = route(data)["pages"]
    if "both" not in pages.values() or load_canonical(store_dir or settings.RAG_STORE_DIR, sha256, TABLES_POLICY_VERSION):
        return {}, []
    import pdfplumber

    with pdfplumber.open(io.BytesIO(data)) as pdf:
        plumber = [t for n, mode in pages.items() if mode == "both" for t in extract_tables(pdf.pages[n - 1])]
    result = gate(plumber, docling_tables(data))
    exclude: dict[int, list[list[float]]] = {}
    for h in result["held"]:
        for page, bbox in h["regions"]:
            exclude.setdefault(page, []).append(bbox)
    return exclude, [{"code": "table_held_for_review", "pages": h["pages"]} for h in result["held"]]
