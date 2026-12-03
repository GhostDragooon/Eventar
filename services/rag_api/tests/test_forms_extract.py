import hashlib
import io
import json
import subprocess
import sys
from pathlib import Path

import pypdf
import pytest
from pydantic import ValidationError
from pypdf import PdfReader, PdfWriter
from pypdf.generic import ArrayObject, DictionaryObject, FloatObject, NameObject, NumberObject, TextStringObject
from reportlab.lib.pdfencrypt import StandardEncryption
from reportlab.pdfgen import canvas

from rag_api.forms.extract import ExtractError, build_overlay_map, extract_acroform
from rag_api.forms.models import FieldMap

VERSION = pypdf.__version__


def make_pdf(pages=1, build=None, size=(300, 400)) -> bytes:
    """A PDF built with reportlab. `build(form, page_number)` adds fields to each page."""
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=size)
    for n in range(1, pages + 1):
        c.drawString(10, 10, f"page {n}")
        if build:
            build(c.acroForm, n)
        c.showPage()
    c.save()
    return buf.getvalue()


def text_form(form, n):
    form.textfield(name="Full Name", tooltip="Your full name", x=10, y=300, width=100, height=20, fieldFlags="required")
    form.checkbox(name="agree", x=10, y=250, size=12, fieldFlags="")


def patch(pdf: bytes, edit) -> bytes:
    """Rewrite widget annotations with pypdf. `edit(widgets, writer)` gets every widget dictionary in order."""
    writer = PdfWriter(clone_from=PdfReader(io.BytesIO(pdf)))
    widgets = [a.get_object() for p in writer.pages for a in p.get("/Annots", [])]
    edit(widgets, writer)
    out = io.BytesIO()
    writer.write(out)
    return out.getvalue()


def by_key(fm: FieldMap) -> dict:
    return {f.field_key: f for f in fm.fields}


def test_text_field_and_checkbox():
    pdf = make_pdf(build=text_form)
    fm, warnings = extract_acroform(pdf, "form.pdf")
    assert warnings == []
    assert [f.field_key for f in fm.fields] == ["full_name", "agree"]
    name, agree = fm.fields
    assert (name.pdf_field_name, name.label_text, name.field_type, name.required) == ("Full Name", "Your full name", "text", True)
    assert (name.page, name.rect.model_dump()) == (1, {"x": 10, "y": 300, "w": 100, "h": 20})
    assert (agree.field_type, agree.required, agree.label_text) == ("checkbox", False, "agree")
    for f in fm.fields:
        assert (f.value_source, f.needs_citation, f.condition) == ("attendee_entered", True, None)
    assert fm.template_sha256 == hashlib.sha256(pdf).hexdigest()
    assert (fm.template_filename, fm.page_count, fm.fill_method, fm.value_registry_version) == ("form.pdf", 1, "acroform", "vr-1")
    assert fm.extraction_tool_version == f"forms-extract-v1+pypdf-{VERSION}"
    FieldMap.model_validate_json(fm.model_dump_json())  # round trip through the file format


def test_fields_come_in_page_order_then_annotation_order():
    def build(form, n):
        form.textfield(name=f"p{n}b", x=10, y=100, width=50, height=10, fieldFlags="")
        form.textfield(name=f"p{n}a", x=10, y=200, width=50, height=10, fieldFlags="")

    fm, _ = extract_acroform(make_pdf(pages=2, build=build), "f.pdf")
    assert [(f.field_key, f.page) for f in fm.fields] == [("p1b", 1), ("p1a", 1), ("p2b", 2), ("p2a", 2)]
    assert fm.page_count == 2


def test_radio_and_choice_are_skipped_with_one_warning_each():
    def build(form, n):
        form.textfield(name="keep", x=10, y=300, width=50, height=10, fieldFlags="")
        form.radio(name="grp", value="a", x=10, y=200, size=12)
        form.radio(name="grp", value="b", x=40, y=200, size=12)
        form.choice(name="pick", value="x", options=["x", "y"], x=10, y=150, width=60, height=20)

    fm, warnings = extract_acroform(make_pdf(build=build), "f.pdf")
    assert [f.field_key for f in fm.fields] == ["keep"]
    assert sorted(w["name"] for w in warnings) == ["grp", "pick"]
    assert {w["code"] for w in warnings} == {"unsupported_field"}
    assert all(set(w) == {"code", "name"} for w in warnings)


def test_pushbutton_flag_is_skipped_and_signature_is_kept():
    def build(form, n):
        form.checkbox(name="push", x=10, y=300, size=12, fieldFlags="")
        form.textfield(name="sig", x=10, y=250, width=50, height=10, fieldFlags="")

    def edit(widgets, writer):
        widgets[0][NameObject("/Ff")] = NumberObject(65536)
        widgets[1][NameObject("/FT")] = NameObject("/Sig")

    fm, warnings = extract_acroform(patch(make_pdf(build=build), edit), "f.pdf")
    assert [(f.field_key, f.field_type) for f in fm.fields] == [("sig", "signature")]
    assert fm.fields[0].value_source == "attendee_entered"
    assert warnings == [{"code": "unsupported_field", "name": "push"}]


def test_widget_without_type_or_name_is_skipped():
    def build(form, n):
        for name in ("keep", "notype", "x"):
            form.textfield(name=name, x=10, y=100 + 20 * len(name), width=50, height=10, fieldFlags="")

    def edit(widgets, writer):
        del widgets[1]["/FT"]
        del widgets[2]["/T"]

    fm, warnings = extract_acroform(patch(make_pdf(build=build), edit), "f.pdf")
    assert [f.field_key for f in fm.fields] == ["keep"]
    assert sorted((w["code"], w["name"]) for w in warnings) == [("unsupported_field", ""), ("unsupported_field", "notype")]


def test_hierarchical_name_and_inherited_type_flags_and_tooltip():
    def edit(widgets, writer):
        kid = widgets[0]
        parent = DictionaryObject({
            NameObject("/T"): TextStringObject("person"),
            NameObject("/FT"): NameObject("/Tx"),
            NameObject("/Ff"): NumberObject(2),
            NameObject("/TU"): TextStringObject("Person tip"),
        })
        kid[NameObject("/T")] = TextStringObject("first")
        for key in ("/FT", "/Ff", "/TU"):
            kid.pop(key, None)
        kid[NameObject("/Parent")] = writer._add_object(parent)

    pdf = make_pdf(build=lambda form, n: form.textfield(name="x", x=10, y=100, width=50, height=10, fieldFlags=""))
    fm, _ = extract_acroform(patch(pdf, edit), "f.pdf")
    f = fm.fields[0]
    assert (f.pdf_field_name, f.field_key, f.label_text, f.field_type, f.required) == ("person.first", "person_first", "Person tip", "text", True)


def test_blank_tooltip_falls_back_to_the_field_name():
    def edit(widgets, writer):
        widgets[0][NameObject("/TU")] = TextStringObject("   ")

    pdf = make_pdf(build=lambda form, n: form.textfield(name="Nick", tooltip="t", x=10, y=100, width=50, height=10, fieldFlags=""))
    fm, _ = extract_acroform(patch(pdf, edit), "f.pdf")
    assert fm.fields[0].label_text == "Nick"


def test_second_widget_with_the_same_name_is_ignored_once_warned():
    def edit(widgets, writer):
        for w in widgets[1:]:
            w[NameObject("/T")] = TextStringObject("dup")
        widgets[0][NameObject("/T")] = TextStringObject("dup")

    def build(form, n):
        for i in range(3):
            form.textfield(name=f"w{i}", x=10, y=100 + 30 * i, width=50, height=10, fieldFlags="")

    fm, warnings = extract_acroform(patch(make_pdf(build=build), edit), "f.pdf")
    assert [f.pdf_field_name for f in fm.fields] == ["dup"]
    assert warnings == [{"code": "repeated_widget", "name": "dup"}]


@pytest.mark.parametrize(
    "rect, expected",
    [
        ([110, 320, 10, 300], {"x": 10, "y": 300, "w": 100, "h": 20}),  # corners given the other way round
        ([10, 300, 10, 320], None),  # zero width
        ([10, 300, 110, 300], None),  # zero height
        ([-5, 300, 100, 320], None),  # x < 0
        ([10, -1, 100, 320], None),  # y < 0
    ],
)
def test_rect_normalised_or_dropped_with_warning(rect, expected):
    def edit(widgets, writer):
        widgets[0][NameObject("/Rect")] = ArrayObject([FloatObject(v) for v in rect])

    pdf = make_pdf(build=lambda form, n: form.textfield(name="r", x=10, y=100, width=50, height=10, fieldFlags=""))
    fm, warnings = extract_acroform(patch(pdf, edit), "f.pdf")
    got = fm.fields[0].rect
    assert (got.model_dump() if got else None) == expected
    assert warnings == ([] if expected else [{"code": "no_rect", "name": "r"}])


def test_field_keys():
    names = ["Full Name", "full-name", "full name 2", "!!!", "ok", "???", "x" * 70, "Ünï"]

    def build(form, n):
        for i, name in enumerate(names):
            form.textfield(name=name, x=10, y=10 + 20 * i, width=50, height=10, fieldFlags="")

    fm, _ = extract_acroform(make_pdf(build=build, size=(300, 400)), "f.pdf")
    keys = [f.field_key for f in fm.fields]
    assert keys[:3] == ["full_name", "full_name_2", "full_name_2_2"]
    assert keys[3] == "field_4"  # n counts the fields emitted so far, this one included
    assert keys[4] == "ok"
    assert keys[5] == "field_6"
    assert keys[6] == "x" * 60
    assert keys[7] == "n"  # non-ASCII runs collapse; the rest of the key is what is left
    assert len(set(keys)) == len(keys)


def test_key_taken_numbers_keep_rising():
    names = ["a b", "a-b", "a_b_2", "a b 2 2"]

    def build(form, n):
        for i, name in enumerate(names):
            form.textfield(name=name, x=10, y=10 + 20 * i, width=50, height=10, fieldFlags="")

    keys = [f.field_key for f in extract_acroform(make_pdf(build=build), "f.pdf")[0].fields]
    assert keys == ["a_b", "a_b_2", "a_b_2_2", "a_b_2_2_2"]


def test_no_form_and_only_unsupported_fields_use_overlay():
    with pytest.raises(ExtractError) as e:
        extract_acroform(make_pdf(), "f.pdf")
    assert e.value.code == "no_acroform_use_overlay"
    def radios(form, n):
        form.radio(name="g", value="a", x=10, y=100, size=12)
        form.radio(name="g", value="b", x=40, y=100, size=12)

    only_radio = make_pdf(build=radios)
    with pytest.raises(ExtractError) as e:
        extract_acroform(only_radio, "f.pdf")
    assert e.value.code == "no_acroform_use_overlay"


def encrypted_pdf() -> bytes:
    buf = io.BytesIO()
    c = canvas.Canvas(buf, encrypt=StandardEncryption("user", ownerPassword="owner"))
    c.drawString(10, 10, "x")
    c.showPage()
    c.save()
    return buf.getvalue()


@pytest.mark.parametrize("fn", ["acroform", "overlay"])
def test_encrypted_and_unreadable_files(fn):
    def run(pdf):
        if fn == "acroform":
            return extract_acroform(pdf, "f.pdf")
        return build_overlay_map(pdf, "f.pdf", "[]")

    with pytest.raises(ExtractError) as e:
        run(encrypted_pdf())
    assert e.value.code == "encrypted_pdf"
    for junk in (b"not a pdf", b"", make_pdf()[:60]):
        with pytest.raises(ExtractError) as e:
            run(junk)
        assert e.value.code == "unreadable_pdf"


def box_spec(**over):
    spec = {
        "field_key": "name", "pdf_field_name": None, "page": 1, "rect": {"x": 10, "y": 20, "w": 100, "h": 12},
        "label_text": "Name", "field_type": "text", "required": True, "condition": None,
        "value_source": "practitioner.full_name",
    }
    spec.update(over)
    return spec


def test_overlay_map_is_built_from_the_spec():
    pdf = make_pdf(pages=2)
    fm, warnings = build_overlay_map(pdf, "flat.pdf", json.dumps([box_spec()]))
    assert warnings == []
    assert (fm.fill_method, fm.page_count, fm.template_filename) == ("overlay", 2, "flat.pdf")
    assert fm.template_sha256 == hashlib.sha256(pdf).hexdigest()
    assert (fm.value_registry_version, fm.extraction_tool_version) == ("vr-1", f"forms-overlay-v1+pypdf-{VERSION}")
    assert fm.fields[0].value_source == "practitioner.full_name"


@pytest.mark.parametrize(
    "spec",
    [
        "not json",
        "{}",
        "[]",
        json.dumps([box_spec(rect=None)]),  # overlay needs a rect
        json.dumps([box_spec(page=3)]),  # past page_count
        json.dumps([box_spec(), box_spec()]),  # duplicate key
        json.dumps([box_spec(surprise=1)]),
    ],
)
def test_bad_overlay_spec_raises_validation_error(spec):
    with pytest.raises(ValidationError):
        build_overlay_map(make_pdf(pages=2), "f.pdf", spec)


# ---- grid.py (needs the forms-tools group: uv run --group forms-tools pytest) ----

SRC = str(Path(__file__).resolve().parents[1] / "src")


def run_grid(*args):
    return subprocess.run([sys.executable, "-m", "rag_api.forms.grid", *args], capture_output=True, text=True, env={"PYTHONPATH": SRC})


def test_grid_draws_a_labelled_grid(tmp_path):
    pytest.importorskip("pypdfium2")
    PIL_Image = pytest.importorskip("PIL.Image")
    pdf = tmp_path / "f.pdf"
    pdf.write_bytes(make_pdf(pages=2))
    out = tmp_path / "grid" / "deep"
    r = run_grid("--pdf", str(pdf), "--out", str(out))
    assert r.returncode == 0, r.stderr
    assert sorted(p.name for p in out.iterdir()) == ["page-1.png", "page-2.png"]
    img = PIL_Image.open(out / "page-1.png").convert("RGB")
    assert img.size == (600, 800)  # 300 x 400 points at 144 dpi
    # a line every 36 points = every 72 pixels; page 1 is nearly blank, so a pixel on the x = 36 line is not white
    assert any(img.getpixel((72, y)) != (255, 255, 255) for y in range(300, 700, 7))


def test_grid_warns_about_a_rotated_page(tmp_path):
    pytest.importorskip("pypdfium2")
    rotated = patch(make_pdf(), lambda widgets, writer: writer.pages[0].rotate(90))
    pdf = tmp_path / "f.pdf"
    pdf.write_bytes(rotated)
    r = run_grid("--pdf", str(pdf), "--out", str(tmp_path / "o"))
    assert r.returncode == 0
    assert {"code": "page_rotated", "page": 1} in [json.loads(line) for line in r.stderr.splitlines() if line.startswith("{")]


def test_grid_exit_1_for_unreadable_file_and_bad_arguments(tmp_path):
    pytest.importorskip("pypdfium2")
    bad = tmp_path / "bad.pdf"
    bad.write_bytes(b"not a pdf")
    assert run_grid("--pdf", str(bad), "--out", str(tmp_path / "o")).returncode == 1
    assert run_grid("--pdf", str(tmp_path / "missing.pdf"), "--out", str(tmp_path / "o")).returncode == 1
    assert run_grid().returncode == 1


# ---- gaps found by the mutation check

def test_a_read_only_checkbox_is_still_a_checkbox():
    # Ff bit 1 (read only) must not be mistaken for the radio or pushbutton bits.
    def edit(widgets, writer):
        widgets[0][NameObject("/Ff")] = NumberObject(1)

    pdf = make_pdf(build=lambda form, n: form.checkbox(name="ro", x=10, y=100, size=12, fieldFlags=""))
    fm, warnings = extract_acroform(patch(pdf, edit), "f.pdf")
    assert warnings == [] and [f.field_type for f in fm.fields] == ["checkbox"]


def test_a_link_annotation_is_not_a_field():
    def build(form, n):
        form.textfield(name="Name", x=10, y=300, width=100, height=20, fieldFlags="")

    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=(300, 400))
    build(c.acroForm, 1)
    c.linkURL("https://example.test", (10, 10, 100, 30))
    c.showPage()
    c.save()
    fm, warnings = extract_acroform(buf.getvalue(), "f.pdf")
    assert warnings == [] and [f.field_key for f in fm.fields] == ["name"]


@pytest.mark.parametrize("fn", [extract_acroform, lambda b, n: build_overlay_map(b, n, "[]")])
def test_a_file_without_a_page_tree_is_unreadable_not_a_crash(fn):
    broken = b"%PDF-1.4\n1 0 obj\n<</Type/Catalog>>\nendobj\ntrailer\n<</Root 1 0 R>>\n%%EOF"
    with pytest.raises(ExtractError) as e:
        fn(broken, "f.pdf")
    assert e.value.code == "unreadable_pdf"


def test_inheritance_stops_after_fifty_parents():
    from rag_api.forms.extract import _inherited

    top = DictionaryObject({NameObject("/FT"): NameObject("/Tx")})
    node = top
    for _ in range(60):
        node = DictionaryObject({NameObject("/Parent"): node})
    assert _inherited(node, "/FT") is None
    near = top
    for _ in range(10):
        near = DictionaryObject({NameObject("/Parent"): near})
    assert _inherited(near, "/FT") == "/Tx"


# ---- review round: hostile files and blank names

def _bad_annotation(edit):
    pdf = make_pdf(build=lambda form, n: form.textfield(name="A", x=10, y=100, width=50, height=10, fieldFlags=""))
    with pytest.raises(ExtractError) as e:
        extract_acroform(patch(pdf, edit), "f.pdf")
    assert e.value.code == "unreadable_pdf"


def test_a_non_dictionary_annotation_is_unreadable_not_a_crash():
    _bad_annotation(lambda widgets, writer: writer.pages[0]["/Annots"].append(NumberObject(5)))


def test_a_non_dictionary_parent_is_unreadable_not_a_crash():
    _bad_annotation(lambda widgets, writer: widgets[0].__setitem__(NameObject("/Parent"), NumberObject(5)))


def test_a_name_valued_flag_is_unreadable_not_a_crash():
    _bad_annotation(lambda widgets, writer: widgets[0].__setitem__(NameObject("/Ff"), NameObject("/x")))


def test_a_parent_loop_is_unreadable_not_a_made_up_name():
    _bad_annotation(lambda widgets, writer: widgets[0].__setitem__(NameObject("/Parent"), widgets[0].indirect_reference))


def test_a_blank_field_name_is_skipped_with_a_warning():
    def edit(widgets, writer):
        widgets[0][NameObject("/T")] = TextStringObject(" ")

    def build(form, n):
        form.textfield(name="x", x=10, y=100, width=50, height=10, fieldFlags="")
        form.textfield(name="keep", x=10, y=200, width=50, height=10, fieldFlags="")

    fm, warnings = extract_acroform(patch(make_pdf(build=build), edit), "f.pdf")
    assert [f.field_key for f in fm.fields] == ["keep"]
    assert warnings == [{"code": "unsupported_field", "name": " "}]
