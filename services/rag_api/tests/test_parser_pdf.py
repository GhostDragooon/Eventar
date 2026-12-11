import hashlib
import io

import pytest
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.cidfonts import UnicodeCIDFont
from reportlab.pdfgen import canvas

from rag_api.parsers.pdf import ParseError, parse_pdf, qc_parse

pdfmetrics.registerFont(UnicodeCIDFont("MSung-Light"))


def make_pdf(pages: list[list[str]], encrypt: str | None = None) -> bytes:
    buf = io.BytesIO()
    c = canvas.Canvas(buf, encrypt=encrypt)
    for lines in pages:
        for i, line in enumerate(lines):
            c.setFont("MSung-Light" if any("一" <= ch <= "鿿" for ch in line) else "Helvetica", 11)
            c.drawString(50, 800 - 20 * i, line)
        c.showPage()
    c.save()
    return buf.getvalue()


def shape(result):
    return [(e.element_type, e.level, e.number) for e in result.elements]


def test_page_numbers_and_running_lines_removed_with_warnings():
    bodies = ["Alpha body text.", "Beta body text.", "Gamma body text."]
    pages = [["CME Guidelines 2026-2028", body, f"Page {p} of 3"] for p, body in enumerate(bodies, start=1)]
    r = parse_pdf(make_pdf(pages))
    assert [e.text for e in r.elements] == bodies
    assert r.warnings == [
        {"code": "page_number_removed", "count": 3},
        {"code": "running_line_removed", "sha256": hashlib.sha256(b"CME Guidelines #-#").hexdigest(), "count": 3},
    ]
    # Line numbers stay those of the page before removal.
    assert (r.elements[0].line_start, r.elements[0].line_end) == (2, 2)


def test_contents_removed_across_a_page():
    pages = [
        ["Foreword text.", "Contents", "1 Introduction ........ 2", "2 Scope ........ 3"],
        ["3 Fees ........ 4", "1 Introduction", "The college runs the scheme."],
    ]
    r = parse_pdf(make_pdf(pages))
    assert {"code": "toc_removed", "count": 4, "first_page": 1, "last_page": 2} in r.warnings
    assert [e.text for e in r.elements] == ["Foreword text.", "1 Introduction", "The college runs the scheme."]
    assert shape(r)[1] == ("heading", 3, "1")


def test_each_heading_regex_row():
    lines = [
        "PART II General",
        "Appendix A Forms",
        "第一章 總則",
        "Chapter 3 Fees",
        "第二節 範圍",
        "5.2.1 Journal reading",
        "5. Requirements",
        "第三條 定義",
        "(a) first item.",
        "(2) second item.",
        "(iv) fourth item.",
    ]
    r = parse_pdf(make_pdf([lines]))
    assert [e.text for e in r.elements] == lines
    assert shape(r) == [
        ("heading", 1, "PART II"),
        ("heading", 1, "Appendix A"),
        ("heading", 1, "第一章"),
        ("heading", 2, "Chapter 3"),
        ("heading", 2, "第二節"),
        ("heading", 5, "5.2.1"),
        ("heading", 3, "5"),
        ("heading", 3, "第三條"),
        ("list_item", 8, "(a)"),
        ("list_item", 8, "(2)"),
        ("list_item", 9, "(iv)"),
    ]


def test_twelve_words_is_a_heading_thirteen_is_a_clause():
    twelve = "3 One two three four five six seven eight nine ten eleven"
    thirteen = "3 One two three four five six seven eight nine ten eleven twelve"
    assert shape(parse_pdf(make_pdf([[twelve, "Body follows."]])))[0] == ("heading", 3, "3")
    assert shape(parse_pdf(make_pdf([[thirteen, "Body follows."]])))[0] == ("paragraph", 3, "3")


def test_start_line_guard_keeps_wrapped_number_as_text():
    r = parse_pdf(make_pdf([["The minimum requirement is", "90 points are required each cycle."]]))
    assert len(r.elements) == 1
    assert r.elements[0].text == "The minimum requirement is 90 points are required each cycle."
    assert shape(r) == [("paragraph", None, None)]
    assert (r.elements[0].line_start, r.elements[0].line_end) == (1, 2)


def test_lower_case_next_line_makes_a_clause_not_a_heading():
    lower = parse_pdf(make_pdf([["5 Requirements", "the Fellow shall attend."]]))
    assert shape(lower) == [("paragraph", 3, "5")]
    assert lower.elements[0].text == "5 Requirements the Fellow shall attend."
    upper = parse_pdf(make_pdf([["5 Requirements", "The Fellow shall attend."]]))
    assert shape(upper) == [("heading", 3, "5"), ("paragraph", None, None)]


def test_wrapped_clause_with_a_verb_is_a_paragraph_not_a_heading():
    # dev-0017 (Ivan, 2026-12-11): pypdf wraps clause 6.1 after "three-year"; it was a heading and "Cycle." its body.
    out = parse_pdf(make_pdf([["6 Minimum CME/CPD Requirement",
                               "6.1 The minimum CME/CPD requirement is 90 Points in each three-year",
                               "Cycle.",
                               "6.2 The minimum annual CME/CPD requirement is 10 Points."]]))
    assert shape(out) == [("heading", 3, "6"), ("paragraph", 4, "6.1"), ("paragraph", 4, "6.2")]
    assert out.elements[1].text == "6.1 The minimum CME/CPD requirement is 90 Points in each three-year Cycle."


def test_a_short_heading_without_a_verb_stays_a_heading_before_a_sentence():
    # The fix is limited to the clause: "8 Exclusions" has no verb, so it stays a heading (its next line has one).
    out = parse_pdf(make_pdf([["8 Exclusions", "Participation in the following activities will not be awarded CME Points."]]))
    assert shape(out) == [("heading", 3, "8"), ("paragraph", None, None)]


def test_roman_i_rule():
    after_h = parse_pdf(make_pdf([["1 Items", "(g) seven.", "(h) eight.", "(i) nine.", "(ii) roman two."]]))
    assert shape(after_h)[1:] == [
        ("list_item", 8, "(g)"),
        ("list_item", 8, "(h)"),
        ("list_item", 8, "(i)"),
        ("list_item", 9, "(ii)"),
    ]
    alone = parse_pdf(make_pdf([["1 Items", "(i) first.", "(ii) second."]]))
    assert shape(alone)[1:] == [("list_item", 9, "(i)"), ("list_item", 9, "(ii)")]


def test_no_element_spans_a_page_break():
    r = parse_pdf(make_pdf([["This sentence continues"], ["onto the next page."]]))
    assert [(e.text, e.page) for e in r.elements] == [("This sentence continues", 1), ("onto the next page.", 2)]
    assert [e.ordinal for e in r.elements] == [0, 1]


def test_qc_no_text_on_blank_pdf():
    r = parse_pdf(make_pdf([[]]))
    ok, code, quality, warnings = qc_parse(r)
    assert (ok, code) == (False, "QC_NO_TEXT")
    assert warnings == [{"code": "empty_page", "page": 1}]
    assert quality == {"page_count": 1, "empty_pages": [1], "element_count": 0, "heading_count": 0}


def test_qc_ocr_required_two_of_three_pages_blank():
    r = parse_pdf(make_pdf([["1 Scope", "Text on page one."], [], []]))
    ok, code, quality, warnings = qc_parse(r)
    assert (ok, code) == (False, "QC_OCR_REQUIRED")
    assert warnings == [{"code": "empty_page", "page": 2}, {"code": "empty_page", "page": 3}]
    assert quality["heading_count"] == 1


def test_qc_passes_with_one_of_three_pages_blank():
    r = parse_pdf(make_pdf([["Text on page one."], ["Text on page two."], []]))
    assert qc_parse(r)[:2] == (True, None)


def test_encrypted_pdf_raises_parse_error():
    with pytest.raises(ParseError):
        parse_pdf(make_pdf([["Secret."]], encrypt="pw"))


def test_unreadable_bytes_raise_parse_error():
    with pytest.raises(ParseError):
        parse_pdf(b"%PDF-1.4 not really a pdf")
