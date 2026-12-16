import hashlib
import io
from pathlib import Path

import docx
import pytest
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

from rag_api.parsers import route as r


def _docx() -> bytes:
    d = docx.Document()
    d.add_paragraph("x")
    buf = io.BytesIO()
    d.save(buf)
    return buf.getvalue()


def _pdf(table: bool, form: bool = False) -> bytes:
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    if form:
        c.acroForm.textfield(name="f1", x=50, y=700, width=100, height=20)
    c.drawString(50, 800, "page one text")
    if table:
        c.grid([50, 150, 250], [600, 650, 700])
    c.showPage()
    c.drawString(50, 800, "page two text only")
    c.save()
    return buf.getvalue()


def test_docx_goes_to_ooxml_and_form_pdf_to_fields():
    assert r.route(_docx())["kind"] == "docx"
    assert r.route(_pdf(False, form=True))["kind"] == "pdf_form"


def test_flat_pdf_sends_only_table_pages_to_both_parsers():
    pytest.importorskip("pdfplumber")
    out = r.route(_pdf(True))
    assert out["kind"] == "pdf_flat" and out["pages"] == {1: "both", 2: "text"} and out["policy"] == "route-v1"


def test_one_column_table_goes_to_text_and_table_page_text_survives():
    pytest.importorskip("pdfplumber")
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    c.drawString(50, 800, "paragraph above the grid")
    c.grid([50, 150, 250], [600, 650, 700])
    c.drawString(60, 620, "cellword")
    c.drawString(50, 500, "paragraph below the grid")
    c.showPage()
    c.drawString(50, 800, "one column page")
    c.grid([50, 150], [600, 650, 700])
    c.save()
    data = buf.getvalue()
    assert r.route(data)["pages"] == {1: "both", 2: "text"}
    out = r.outside_text(data, 1)
    assert "paragraph above the grid" in out and "paragraph below the grid" in out and "cellword" not in out


def _t(page, rows, top=50, x0=20.0, x1=700.0):
    return {"page": page, "bbox": [x0, top, x1, 500], "page_h": 595.0,
            "cells": [{"r": ri, "c": ci, "rs": 1, "cs": 1, "text": t} for ri, row in enumerate(rows) for ci, t in enumerate(row)]}


def test_join_merges_empty_first_column_appends_coded_rows_and_keeps_headers_apart():
    p5 = _t(5, [["", "Activities", "Remarks"], ["A4", "x", "1. first"]], top=96)
    p6 = _t(6, [["", "", "2. second"], ["A5", "y", "z"]])
    p7 = _t(7, [["", "Activities", "Remarks"], ["B1", "q", "w"]])  # repeated header: a new table
    p6b = _t(6, [["A5", "y", "z"]], top=300)  # not at the top of the page
    chains = r.join_pages([p5, p6, p7])
    assert [c["pages"] for c in chains] == [[5, 6], [7]]
    cells = {(c["r"], c["c"]): c["text"] for c in chains[0]["cells"]}
    assert cells[(1, 2)] == "1. first\n2. second" and cells[(2, 0)] == "A5" and len(cells) == 9
    assert chains[0]["row_map"] == [[(5, 0)], [(5, 1), (6, 0)], [(6, 1)]]
    assert [c["pages"] for c in r.join_pages([p5, p6b])] == [[5], [6]]
    assert [c["pages"] for c in r.join_pages([p5, _t(6, [["A5", "y", "z"]], x0=60.0)])] == [[5], [6]]


def test_unknown_bytes_are_refused():
    with pytest.raises(ValueError):
        r.route(b"hello")


def test_agree_ignores_whitespace_and_wrap_hyphen_only():
    a = [{"r": 0, "c": 0, "rs": 1, "cs": 1, "text": "co- author  x"}]
    assert r.tables_agree(a, [{"r": 0, "c": 0, "rs": 1, "cs": 1, "text": "co-author x"}])
    assert not r.tables_agree(a, [{"r": 0, "c": 1, "rs": 1, "cs": 1, "text": "co-author x"}])
    assert not r.tables_agree(a, [{"r": 0, "c": 0, "rs": 1, "cs": 1, "text": "co-author y"}])


def test_agree_treats_dash_variants_as_equal():
    cell = lambda t: [{"r": 0, "c": 0, "rs": 1, "cs": 1, "text": t}]
    assert r.tables_agree(cell("1-2 hours"), cell("1–2 hours"))
    assert r.tables_agree(cell("1–2 hours"), cell("1—2 hours"))
    assert not r.tables_agree(cell("1-2 hours"), cell("1+2 hours"))


def test_canonical_is_keyed_by_hash_and_policy(tmp_path, monkeypatch):
    pytest.importorskip("docling")  # save_canonical records the parser versions
    sha = hashlib.sha256(b"file").hexdigest()
    assert r.load_canonical(tmp_path, sha, "pdf-v3") is None
    r.save_canonical(tmp_path, sha, "pdf-v3", [{"pages": [1], "cells": [], "source": "agreed"}])
    assert r.load_canonical(tmp_path, sha, "pdf-v3")["tables"][0]["source"] == "agreed"
    assert r.load_canonical(tmp_path, sha, "pdf-v4") is None  # new policy: parse again
    assert r.load_canonical(tmp_path, hashlib.sha256(b"file2").hexdigest(), "pdf-v3") is None  # new hash: parse again
    monkeypatch.setattr(r, "ROUTING_POLICY_VERSION", "route-v2")
    assert r.load_canonical(tmp_path, sha, "pdf-v3") is None  # new routing policy: parse again
    with pytest.raises(ValueError):  # a hand fix without the original grid
        r.save_canonical(tmp_path, sha, "pdf-v3", [{"pages": [1], "cells": [], "source": "hand"}])
    with pytest.raises(ValueError):
        r.canonical_path(tmp_path, "../x")


CORPUS = Path(__file__).resolve().parents[3] / "scratch-demo" / "rag-corpus"
# file -> (SHA-256 prefix, kind, pages that go to both table parsers, page count); recorded 2026-12-13
GOLDEN = {
    "HKAM_CME_CPD_Guidelines_2026-28.pdf": ("fe6c07b3c32c48f1", "pdf_flat", [12], 12),
    "HKCP_CME_Operational_guidelines_2026-2028.pdf": ("00919b631591ae81", "pdf_flat", [5, 6, 7, 8, 9, 10, 11], 11),
    "HKCP_Guidelines_on_CME_CPD_2026-2028.pdf": ("1c0d7dbc5874f2e0", "pdf_flat", [6], 7),  # p3: one-column box, text
    "MCHK_Guidelines_on_Credit_Point_System.pdf": ("090ab2060da63974", "pdf_flat", [], 3),
    "HKCP_CME_Application_Form.docx": ("f7ab8dc2008aadd0", "docx", [], 0),
}


@pytest.mark.corpus
@pytest.mark.parametrize("name", GOLDEN)
def test_route_golden_on_the_five_source_files(name):
    pytest.importorskip("pdfplumber")
    path = CORPUS / name
    if not path.is_file():
        pytest.skip(f"no {name} in {CORPUS}")
    data = path.read_bytes()
    sha, kind, both, pages = GOLDEN[name]
    assert hashlib.sha256(data).hexdigest().startswith(sha), "source file changed: review the golden"
    out = r.route(data)
    assert out["kind"] == kind and len(out["pages"]) == pages
    assert [n for n, v in out["pages"].items() if v == "both"] == both
