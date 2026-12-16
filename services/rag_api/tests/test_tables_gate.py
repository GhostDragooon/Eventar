"""Table gate (ruling 6): only reviewed tables and tables both parsers agree on reach the index; the rest are held."""

import io

import pdfplumber
import pytest
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

from rag_api.parsers import route as r
from rag_api.parsers import tables as t
from rag_api.parsers.pdf import parse_pdf

pytest.importorskip("pdfplumber")


def page_table(page, text="x", top=600.0):
    return {"page": page, "bbox": [50.0, top, 250.0, top + 100], "page_h": 842.0,
            "cells": [{"r": 0, "c": 0, "rs": 1, "cs": 1, "text": text}, {"r": 0, "c": 1, "rs": 1, "cs": 1, "text": "y"}]}


def test_agreeing_pair_is_accepted_and_a_disagreeing_pair_is_held_with_its_region():
    ok = t.gate([page_table(1)], [page_table(1)])
    assert len(ok["accepted"]) == 1 and ok["held"] == []
    bad = t.gate([page_table(1)], [page_table(1, text="z")])
    assert bad["accepted"] == [] and bad["held"] == [{"pages": [1], "regions": [(1, [50.0, 600.0, 250.0, 700.0])]}]


def test_a_page_with_no_docling_table_is_held_and_wrap_hyphen_is_not_a_disagreement():
    assert t.gate([page_table(1)], [])["held"][0]["pages"] == [1]
    assert t.gate([page_table(1, "co- author")], [page_table(1, "co-author")])["accepted"]


def test_one_disagreeing_page_holds_a_whole_two_page_chain():
    top = page_table(2, text="q", top=50.0)
    a = [page_table(1, top=700.0), top]
    a[0]["bbox"] = [50.0, 700.0, 250.0, 800.0]
    both = t.gate(a, [a[0], {**top, "cells": [{**top["cells"][0], "text": "other"}, top["cells"][1]]}])
    assert both["accepted"] == [] and both["held"][0]["pages"] == [1, 2] and [p for p, _ in both["held"][0]["regions"]] == [1, 2]


def pdf_with_table() -> bytes:
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    c.drawString(50, 800, "paragraph above the grid")
    c.grid([50, 150, 250], [600, 650, 700])
    c.drawString(60, 620, "cellword")
    c.drawString(160, 620, "otherword")
    c.drawString(50, 500, "paragraph below the grid")
    c.save()
    return buf.getvalue()


def test_held_table_text_leaves_the_text_path_and_an_agreed_table_is_untouched(monkeypatch, tmp_path):
    data = pdf_with_table()
    with pdfplumber.open(io.BytesIO(data)) as pdf:
        same = r.extract_tables(pdf.pages[0])
    monkeypatch.setattr(t, "docling_tables", lambda _d: same)
    assert t.held_regions(data, "0" * 64, tmp_path) == ({}, [])
    monkeypatch.setattr(t, "docling_tables", lambda _d: [])
    exclude, warnings = t.held_regions(data, "0" * 64, tmp_path)
    assert list(exclude) == [1] and warnings == [{"code": "table_held_for_review", "pages": [1]}]
    text = " ".join(e.text for e in parse_pdf(data, exclude).elements)
    assert "cellword" not in text and "paragraph above the grid" in text and "paragraph below the grid" in text
    assert "cellword" in " ".join(e.text for e in parse_pdf(data).elements)  # the same file without the cut keeps it


def test_a_reviewed_extraction_or_a_file_without_tables_never_starts_docling(monkeypatch, tmp_path):
    def boom(_d):
        raise AssertionError("docling started")

    monkeypatch.setattr(t, "docling_tables", boom)
    data = pdf_with_table()
    sha = "1" * 64
    r.save_canonical(tmp_path, sha, r.TABLES_POLICY_VERSION, [{"pages": [1], "cells": [], "source": "agreed"}])
    assert t.held_regions(data, sha, tmp_path) == ({}, [])
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    c.drawString(50, 800, "text only")
    c.save()
    assert t.held_regions(buf.getvalue(), "2" * 64, tmp_path) == ({}, [])
