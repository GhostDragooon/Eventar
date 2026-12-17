import io
import json
import zipfile
from pathlib import Path

import pytest

etree = pytest.importorskip("lxml.etree")

from rag_api.forms.fill_docx import NS, fill, hours, integrity

REPO = Path(__file__).resolve().parents[3]
W = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'
P = lambda t="": f"<w:p><w:r><w:t>{t}</w:t></w:r></w:p>" if t else "<w:p/>"
BODY = f"""<w:document {W}><w:body>
<w:tbl><w:tr><w:tc>{P("Title")}</w:tc><w:tc>{P()}</w:tc></w:tr><w:tr><w:tc>{P("Objectives:")}{P()}{P()}</w:tc></w:tr></w:tbl>
<w:p><w:r><w:rPr><w:b/></w:rPr><w:t>Tel:</w:t></w:r></w:p>
<w:p><w:r><w:sym w:font="Wingdings 2" w:char="F0A3"/></w:r><w:r><w:t> Online </w:t></w:r><w:r><w:sym w:font="Wingdings 2" w:char="F0A3"/></w:r><w:r><w:t> Hybrid</w:t></w:r></w:p>
<w:p><w:r><w:t>Name ______ Post ______</w:t></w:r></w:p>
<w:p><w:r><w:t>Programme</w:t></w:r></w:p>
<w:p><w:r><w:t>Signature ______</w:t></w:r></w:p>
</w:body></w:document>"""
T = "/w:document/w:body/"


def field(i, xp, kind, src, cls="dossier", vtype="string", options=None, blank=None, prov=None):
    return {"id": i, "xpath": T + xp, "kind": kind, "value_type": vtype, "options": options, "optional": False, "blank_index": blank,
            "source_class": cls, "provenance": prov or {"rule": "verbatim_span", "source": f"event_dossier:{src}"}}


CONTRACT = {"xml_part": "word/document.xml", "fields": [
    field("T1", "w:tbl/w:tr[1]/w:tc[2]", "text_in_cell", "title"),
    field("L1", "w:tbl/w:tr[2]/w:tc[1]", "text_after_label", "obj", vtype="text_lines"),
    field("TEL", "w:p[1]", "text_after_label", "tel"),
    field("MODE", "w:p[2]", "glyph_choice", "mode", vtype="enum", options=["Online", "Hybrid"]),
    field("N1", "w:p[3]", "replace_blank", "name", blank=0),
    field("N2", "w:p[3]", "replace_blank", "post", blank=1),
    field("TK", "w:p[4]", "tick_bullet", "prog", vtype="bool"),
    field("SIG", "w:p[5]", "replace_blank", None, cls="organiser_only", blank=0, prov={"rule": "organiser_only", "source": None}),
]}
SPAN = {"doc": "TEST", "loc": "x", "quote_start": 0, "quote_end": 1}
DOSSIER = {k: {"value": v, "span": SPAN} for k, v in {"title": "Alpha", "obj": "one\ntwo\nthree", "tel": "123", "mode": "Hybrid",
                                                       "name": "Ann", "post": "Chair", "prog": "true"}.items()}


def master() -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("[Content_Types].xml", "<Types/>")
        z.writestr("word/document.xml", BODY)
        z.writestr("word/styles.xml", "<styles/>")
    return buf.getvalue()


def texts(data: bytes) -> list[str]:
    root = etree.fromstring(zipfile.ZipFile(io.BytesIO(data)).read("word/document.xml"))
    return ["".join(p.itertext()) for p in root.iter(f"{{{NS['w']}}}p")]


def changed_only_in_fields(before: bytes, after: bytes, contract: dict) -> bool:
    return integrity(before, after, contract)["changed_only_in_fields"]


def test_every_kind_is_written_in_place_and_nothing_else_changes():
    out, rep = fill(master(), CONTRACT, DOSSIER, "8")
    got = texts(out)
    assert got[1] == "Alpha" and got[3:6] == ["one", "two", "three"] and got[6] == "Tel: 123"
    assert got[8] == "Name Ann Post Chair" and got[10] == "Signature ______"
    syms = etree.fromstring(zipfile.ZipFile(io.BytesIO(out)).read("word/document.xml")).findall(".//w:sym", NS)
    assert [s.get(f"{{{NS['w']}}}char") for s in syms] == ["F0A3", "F052"]
    assert {f["field"] for f in rep["filled"]} == {"T1", "L1", "TEL", "MODE", "N1", "N2"}
    assert {f["field"]: f["reason"] for f in rep["flags"]} == {"TK": "organiser_ticks", "SIG": "organiser_only"}
    assert changed_only_in_fields(master(), out, CONTRACT)
    zin, zout = zipfile.ZipFile(io.BytesIO(master())), zipfile.ZipFile(io.BytesIO(out))
    assert [i.filename for i in zin.infolist()] == [i.filename for i in zout.infolist()]
    assert all(zin.read(n) == zout.read(n) for n in zin.namelist() if n != "word/document.xml")
    assert fill(master(), CONTRACT, DOSSIER, "8")[0] == out  # same inputs, same bytes


def test_a_value_without_dossier_entry_span_or_option_stays_blank_and_is_flagged():
    d = dict(DOSSIER)
    del d["title"]
    d["tel"] = {"value": "123", "span": None}
    d["mode"] = {"value": "Face", "span": SPAN}
    out, rep = fill(master(), CONTRACT, d, "8")
    assert {f["field"]: f["reason"] for f in rep["flags"]} == {"T1": "dossier_value_missing", "TEL": "no_source_span", "MODE": "value_not_in_options",
                                                                "TK": "organiser_ticks", "SIG": "organiser_only"}
    assert texts(out)[1] == "" and texts(out)[6] == "Tel:"


def test_a_location_that_is_not_shaped_as_the_contract_says_is_flagged_not_forced():
    c = {**CONTRACT, "fields": [field("X", "w:p[3]", "glyph_choice", "mode", vtype="enum", options=["Online", "Hybrid"])]}
    assert fill(master(), c, DOSSIER, "8")[1]["flags"] == [{"field": "X", "reason": "location_mismatch", "optional": False}]


def test_hours_rule_caps_at_eight_truncates_and_refuses_bad_times():
    assert hours("09:00", "17:45", "8") == "8.00" and hours("09:00", "12:30", "8") == "3.50" and hours("09:00", "09:20", "8") == "0.33"
    assert hours("09:00", "17:45", None) == "8.75"  # a body that sets no daily cap
    for a, b in (("9:00", "10:00"), ("10:00", "09:00"), ("10:00", "10:00")):
        with pytest.raises(ValueError):
            hours(a, b, "8")


CONTRACT_FILE = REPO / "scratch-demo" / "rag-eval-v1" / "contract_hkcp_v1.json"
FORM = REPO / "scratch-demo" / "rag-corpus" / "HKCP_CME_Application_Form.docx"
DOSSIER_FILE = REPO / "scratch-demo" / "rag-eval-v1" / "dossier_test_v1.json"


@pytest.mark.corpus
def test_real_form_fill_with_the_placeholder_test_dossier():
    if not (CONTRACT_FILE.is_file() and FORM.is_file() and DOSSIER_FILE.is_file()):
        pytest.skip("scratch-demo files absent")
    contract, dossier = json.loads(CONTRACT_FILE.read_text(encoding="utf-8")), json.loads(DOSSIER_FILE.read_text(encoding="utf-8"))
    assert dossier.pop("_test_data") is True
    out, rep = fill(FORM.read_bytes(), contract, dossier, "8")
    assert changed_only_in_fields(FORM.read_bytes(), out, contract)
    assert (len(rep["filled"]), len(rep["flags"])) == (24, 26)
    assert {f["field"] for f in rep["filled"] if f["source_class"] == "rule_derived"} == {"B14", "B24"}


def test_a_value_over_the_blank_forms_capacity_stays_blank_and_names_both_counts_and_nothing_is_truncated():
    from copy import deepcopy

    from rag_api.forms.fill_docx import measure_lines
    contract = deepcopy(CONTRACT)
    root = etree.fromstring(zipfile.ZipFile(io.BytesIO(master())).read("word/document.xml"))
    obj = next(f for f in contract["fields"] if f["id"] == "L1")
    obj["capacity"] = {"lines": measure_lines(root, obj)}
    assert obj["capacity"] == {"lines": 3} and measure_lines(root, next(f for f in contract["fields"] if f["id"] == "T1")) == 1
    for n, ok in ((3, True), (4, False)):
        data, report = fill(master(), contract, {**DOSSIER, "obj": {"value": "\n".join("x" * n for _ in range(n)), "span": SPAN}}, "8")
        assert ("L1" in {r["field"] for r in report["filled"]}) is ok
        if not ok:
            assert [fl["reason"] for fl in report["flags"] if fl["field"] == "L1"] == ["over_capacity: 4 lines, capacity 3"] and "xxxx" not in "".join(texts(data))
