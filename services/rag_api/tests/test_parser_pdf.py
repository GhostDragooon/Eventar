import hashlib
import io

import pytest
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.cidfonts import UnicodeCIDFont
from reportlab.pdfgen import canvas

from rag_api.chunkers.hierarchical import chunk, coverage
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
    twelve = "3 One Two Three Four Five Six Seven Eight Nine Ten Eleven"
    thirteen = "3 One Two Three Four Five Six Seven Eight Nine Ten Eleven Twelve"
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
    # dev-0017 (Ivan, 2026-12-11): pypdf wraps HKCP Guidelines clause 6.1 (p5); it was a heading and its last word the body.
    out = parse_pdf(make_pdf([["6 Minimum Audit Count",
                               "6.1 The minimum audit count is 40 Units in each two-year",
                               "Term.",
                               "6.2 The minimum yearly audit count is 8 Units."]]))
    assert shape(out) == [("heading", 3, "6"), ("paragraph", 4, "6.1"), ("paragraph", 4, "6.2")]
    assert out.elements[1].text == "6.1 The minimum audit count is 40 Units in each two-year Term."


def test_a_short_heading_without_a_verb_stays_a_heading_before_a_sentence():
    # The fix is limited to the clause: "8 Exclusions" has no verb, so it stays a heading (its next line has one).
    out = parse_pdf(make_pdf([["8 Exclusions", "Members in the groups below will not be given extra Units."]]))
    assert shape(out) == [("heading", 3, "8"), ("paragraph", None, None)]


def test_rule_b_bodyless_numbered_siblings_are_list_items():
    # Rule B (Ivan, 2026-12-11): 8.1 and 8.2 have no body and sit next to their sibling, so they are list items.
    out = parse_pdf(make_pdf([["8 Exclusions", "Activities below earn no Points.", "8.1 Examiner duty", "8.2 Study",
                               "9 Registry", "The College keeps the record."]]))
    assert shape(out) == [("heading", 3, "8"), ("paragraph", None, None), ("list_item", 4, "8.1"),
                          ("list_item", 4, "8.2"), ("heading", 3, "9"), ("paragraph", None, None)]


def test_a_long_mostly_lowercase_numbered_line_wraps_with_a_reason_code():
    r = parse_pdf(make_pdf([["3 The Term", "3.2 The second Term starts right after the board approves each new",
                             "Member once the scheme is running.", "4 Fees", "The College sets the fee."]]))
    assert [(t, n) for t, _, n in shape(r)] == [("heading", "3"), ("paragraph", "3.2"), ("heading", "4"),
                                                ("paragraph", None)]
    assert [w["reason"] for w in r.warnings if w["code"] == "heading_reclassified"] == ["wrapped_long_line"]


def test_a_long_title_case_numbered_heading_before_an_unnumbered_line_stays_a_heading():
    r = parse_pdf(make_pdf([["6 Activities", "6.14 Reviewers of Regional Science Bulletins, Newsletters of Partner",
                             "Societies, and Trade Bulletins Reviewing articles counts as an activity.",
                             "7 Fees", "The College sets the fee."]]))
    assert [(t, n) for t, _, n in shape(r)][:2] == [("heading", "6"), ("heading", "6.14")]
    assert not [w for w in r.warnings if w["code"] == "heading_reclassified"]


def test_a_numbered_line_ending_on_a_function_word_wraps_with_a_reason_code():
    r = parse_pdf(make_pdf([["5 Visitors", "6. Visitors giving short talks related to", "Clinical Practice at events.",
                             "7 Fees", "The College sets the fee."]]))
    assert [(t, n) for t, _, n in shape(r)] == [("heading", "5"), ("paragraph", "6"), ("heading", "7"),
                                                ("paragraph", None)]
    assert r.elements[1].text == "6. Visitors giving short talks related to Clinical Practice at events."
    assert [(w["reason"], w["page"], w["occurrence"]) for w in r.warnings if w["code"] == "heading_reclassified"] == [
        ("wrapped_trailing_word", 1, 1)]


def test_a_numbered_heading_ending_on_a_noun_before_an_unnumbered_line_stays_a_heading():
    r = parse_pdf(make_pdf([["3 Registry", "The College keeps the record.", "4 Appeals", "Appeals go to the Board."]]))
    assert [(t, n) for t, _, n in shape(r)] == [("heading", "3"), ("paragraph", None), ("heading", "4"),
                                                ("paragraph", None)]
    assert not [w for w in r.warnings if w["code"] == "heading_reclassified"]


def test_rule_b_after_a_contents_page_and_its_reason_codes():
    # The contents entries for 8.1 and 8.2 are removed first; only the body copies are reclassified, each with a reason.
    r = parse_pdf(make_pdf([["Contents", "8.1 Examiner duty ........ 4", "8.2 Study ........ 5", "9 Registry ........ 6"],
                            ["8 Exclusions", "Activities below earn no Points.", "8.1 Examiner duty", "8.2 Study",
                             "9 Registry", "The College keeps the record."]]))
    assert shape(r) == [("heading", 3, "8"), ("paragraph", None, None), ("list_item", 4, "8.1"),
                        ("list_item", 4, "8.2"), ("heading", 3, "9"), ("paragraph", None, None)]
    assert [(w["reason"], w["page"], w["text_sha256"], w["occurrence"]) for w in r.warnings
            if w["code"] == "heading_reclassified"] == [
        ("rule_b_bodyless_numbered_sibling", 2, hashlib.sha256(t.encode()).hexdigest(), 1)
        for t in ("8.1 Examiner duty", "8.2 Study")]


def test_rule_b_leaves_consecutive_headings_whose_sections_have_subsections():
    out = parse_pdf(make_pdf([["2 Scope", "2.1 Background", "2.1.1 History", "The College began in 1990.",
                               "2.2 Purpose", "2.2.1 Who", "Every member."]]))
    assert [(t, n) for t, _, n in shape(out)] == [("heading", "2"), ("heading", "2.1"), ("heading", "2.1.1"),
                                                  ("paragraph", None), ("heading", "2.2"), ("heading", "2.2.1"),
                                                  ("paragraph", None)]


def test_rule_b_keeps_a_heading_with_a_child_and_a_lone_bodyless_sibling():
    # 2.2 has a child (2.2.1), so it is not bodyless; that leaves 2.1 alone, and a run needs at least 2.
    out = parse_pdf(make_pdf([["2 Scope", "2.1 Background", "2.2 Purpose", "2.2.1 Who it covers",
                               "Every member on the register.", "3 Cycle", "Three years."]]))
    assert [(t, n) for t, _, n in shape(out)][:4] == [("heading", "2"), ("heading", "2.1"), ("heading", "2.2"),
                                                      ("heading", "2.2.1")]
    assert not [w for w in out.warnings if w["code"] == "heading_reclassified"]


@pytest.mark.xfail(strict=True, reason="deliberate (Ivan, 2026-12-11): 2.1 heads an empty section, so it is a coverage "
                                       "gap and the file fails ingest; held for the bodyless-heading ruling")
def test_a_lone_heading_over_an_empty_section_reaches_coverage():
    els = parse_pdf(make_pdf([["2 Scope", "2.1 Background", "2.2 Purpose", "2.2.1 Who it covers",
                               "Every member on the register.", "3 Cycle", "Three years."]])).elements
    assert coverage(els, chunk(els, body_short_name="X", source_title="t", declared_version="v", effective_from=None))[0] == []


def test_rule_b_leaves_a_dotted_heading_with_a_body():
    out = parse_pdf(make_pdf([["8.1 Examiner duty", "Each session earns one Point.", "8.2 Study", "Grants earn none."]]))
    assert shape(out) == [("heading", 4, "8.1"), ("paragraph", None, None), ("heading", 4, "8.2"), ("paragraph", None, None)]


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
