import io

import pytest

docx = pytest.importorskip("docx")

from rag_api.chunkers.hierarchical import chunk, coverage
from rag_api.parsers.docx import parse_docx
from rag_api.parsers.pdf import ParseError

META = {"body_short_name": "X", "source_title": "t", "declared_version": "v", "effective_from": None}


def build() -> bytes:
    d = docx.Document()
    d.add_paragraph("Checklist", style="Title")
    d.add_paragraph("The items below are attached.", style="Title")
    d.add_paragraph("")
    d.add_paragraph("Bring the signed form.", style="List Paragraph")
    box = d.add_table(1, 1)
    box.cell(0, 0).text = "Send the form one week before the event."
    t = d.add_table(4, 3)
    t.cell(0, 0).text, t.cell(0, 1).text = "Venue", "Main hall"
    t.cell(0, 1).merge(t.cell(0, 2))  # across columns
    t.cell(1, 0).text, t.cell(1, 1).text, t.cell(1, 2).text = "Speakers", "Full Name", "Post"
    t.cell(2, 1).text, t.cell(2, 2).text = "A. Lee", "Lecturer"
    t.cell(3, 1).text = "B. Chan"
    t.cell(1, 0).merge(t.cell(3, 0))  # down rows
    d.sections[0].header.paragraphs[0].text = "Form header"
    out = io.BytesIO()
    d.save(out)
    return out.getvalue()


def test_docx_elements_follow_the_pdf_shape_with_merged_cells_stated_once():
    r = parse_docx(build())
    assert [(e.element_type, e.text) for e in r.elements] == [
        ("heading", "Checklist"),
        ("paragraph", "The items below are attached."),
        ("list_item", "Bring the signed form."),
        ("paragraph", "Send the form one week before the event."),
        ("table", "Venue | Main hall"),
        ("table", "Speakers | Full Name | Post\nA. Lee | Lecturer\nB. Chan"),
    ]
    assert [e.ordinal for e in r.elements] == list(range(6)) and {e.page for e in r.elements} == {1}


def test_docx_part_record_lists_every_part_read_or_skipped_with_a_reason():
    parts = parse_docx(build()).warnings[0]
    assert parts["code"] == "docx_parts" and parts["read"] == ["word/document.xml"]
    reasons = {p["part"]: p["reason"] for p in parts["skipped"]}
    assert reasons["word/header1.xml"] == "header_footer_not_indexed"
    assert reasons["word/styles.xml"] == "non_text_part"


def test_docx_elements_pass_the_coverage_check():
    els = parse_docx(build()).elements
    assert coverage(els, chunk(els, **META))[0] == []


def test_a_file_that_is_not_docx_is_a_parse_error():
    with pytest.raises(ParseError):
        parse_docx(b"not a docx")
