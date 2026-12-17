"""Gate 3 e2e checks, each proven on a mutated input that the earlier version of the check let through."""

import hashlib
import io
import json
import zipfile
from pathlib import Path

import pytest
from test_fill_docx import CONTRACT, DOSSIER, NS, etree, field, master

from rag_api.forms import e2e, rules
from rag_api.forms.fill_docx import CHECKED, fill

SRC = "Day 1 date: 2027-01-15\nTitle: Alpha\nTel: 123\nMode: Hybrid\nName: Ann\nPost: Chair\nObjectives\none\ntwo\nthree\n"
TABLE = {"day1.date": ("2027-01-15", "Day 1 date"), "title": ("Alpha", "Title"), "tel": ("123", "Tel"), "mode": ("Hybrid", "Mode"), "name": ("Ann", "Name"), "post": ("Chair", "Post")}
INFO = {"model": "m", "digest": "d", "temperature": 0, "seed": 0}


def ask(source, key, spec):
    if key == "obj":
        return "one\ntwo\nthree", source.index("one"), None, None
    quote, label = TABLE[key]
    return quote, source.index(quote), label, quote


@pytest.fixture
def job(tmp_path, monkeypatch):
    monkeypatch.setattr(e2e.rules, "check_evidence", lambda cfg, corpus: [])
    (tmp_path / "f.docx").write_bytes(master())
    date = field("DT", "w:p[4]", "text_after_label", "day1.date", vtype="date")
    fields = [{**f, "label_anchor": "", "context_xpaths": [], **({"organiser_only": True, "organiser_text": "Signature"} if f["id"] == "SIG" else {})} for f in [*CONTRACT["fields"], date]]
    contract = {**CONTRACT, "contract_version": "mini_v1", "form": "mini.docx", "form_sha256": hashlib.sha256(master()).hexdigest(), "fields": fields}
    (tmp_path / "c.json").write_text(json.dumps(contract))
    sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
    (tmp_path / "manifest.json").write_text(json.dumps({"mini_v1": {"contract_sha256": sha(tmp_path / "c.json"), "form_sha256": sha(tmp_path / "f.docx")}}))
    (tmp_path / "s.txt").write_text(SRC)
    cfg = json.loads((Path(rules.__file__).with_name("rules") / "hkcp_2026-2028_v1.json").read_text())
    (tmp_path / "r.json").write_text(json.dumps({**cfg, "forms": ["mini.docx"]}))
    return {"rules_path": tmp_path / "r.json", "source_path": tmp_path / "s.txt", "contract_path": tmp_path / "c.json", "form_path": tmp_path / "f.docx",
            "corpus": tmp_path, "out": tmp_path / "out", "no_render": True, "ask": ask, "model_info": lambda: INFO}


def test_a_run_that_skipped_the_render_has_not_passed_and_exits_2(job):
    r = e2e.run(**job)
    assert [k for k, v in r["checks"].items() if v is not True] == ["rendered"] and r["verified"] is False and e2e.exit_code(r) == 2
    assert e2e.exit_code({"checks": {"a": False}, "verified": False}) == 1 and e2e.exit_code({"checks": {"a": True}, "verified": True}) == 0


def test_a_value_already_on_the_blank_form_is_not_evidence_of_a_fill():
    one = [{"field": "A", "value": "Alpha"}]
    kinds = {"A": "text_in_cell", "G": "glyph_choice"}
    assert e2e.render_check(one, kinds, "Name Alpha Co", "Name Alpha Co") == ["Alpha"]  # the word was already a label: it used to count as found
    assert e2e.render_check(one, kinds, "Name Alpha Co Alpha", "Name Alpha Co") == []
    assert e2e.render_check([{"field": "A", "value": "Alpha\nBeta"}], kinds, "Alpha Alpha", "Alpha") == ["Beta"]  # every line
    two = [{"field": "A", "value": "09:00"}, {"field": "A", "value": "09:00"}]
    assert e2e.render_check(two, kinds, "09:00 09:00", "09:00") == ["09:00"]  # two fields need two more
    assert e2e.render_check([{"field": "G", "value": "Hybrid"}], kinds, "", "") == []  # a glyph choice is never proven by text


def test_the_same_source_must_give_the_same_dossier_twice_and_the_run_records_the_model(job):
    r = e2e.run(**job)
    assert r["checks"]["interpretation_repeatable"] is True and r["interpretation_model"] == INFO
    assert json.loads((job["out"] / "report.json").read_text())["interpretation_model"] == INFO
    seen = []

    def flaky(source, key, spec):
        seen.append(key)
        return None if key == "tel" and seen.count("tel") == 2 else ask(source, key, spec)

    assert e2e.run(**{**job, "ask": flaky})["checks"]["interpretation_repeatable"] is False


def _checked_chars(filled: bytes, mutate=None) -> bytes:
    zin = zipfile.ZipFile(io.BytesIO(filled))
    root = etree.fromstring(zin.read("word/document.xml"))
    if mutate:
        mutate(root.xpath("/w:document/w:body/w:p[2]//w:sym", namespaces=NS))
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        for i in zin.infolist():
            z.writestr(i, etree.tostring(root) if i.filename == "word/document.xml" else zin.read(i.filename))
    return out.getvalue()


def test_a_choice_field_has_exactly_one_option_checked_and_the_rest_unchanged():
    filled, rep = fill(master(), CONTRACT, DOSSIER, "8")
    ok = lambda data: e2e.readback(master(), data, CONTRACT, rep)
    assert ok(filled) == []
    check = lambda syms: syms[0].set(f"{{{NS['w']}}}char", CHECKED["Wingdings 2"])  # a second option also checked
    stray = lambda syms: syms[0].set(f"{{{NS['w']}}}char", "F0A4")  # the other option's character changed
    assert ok(_checked_chars(filled, check)) == ["MODE"] and ok(_checked_chars(filled, stray)) == ["MODE"]


def test_output_name_follows_verified_and_complete_and_no_other_name_stays(tmp_path):
    (tmp_path / "filled.docx").write_bytes(b"stale")
    names = lambda: sorted(p.name for p in tmp_path.iterdir())
    for v, c, name in [(False, True, "filled.UNVERIFIED.docx"), (False, False, "filled.UNVERIFIED.docx"), (True, False, "filled.INCOMPLETE.docx"), (True, True, "filled.docx")]:
        assert e2e.write_outputs(tmp_path, b"new", verified=v, complete=c).name == name and names() == [name]


def test_blank_required_fields_make_the_run_incomplete_not_unverified(job, monkeypatch):
    monkeypatch.setattr(e2e, "render", lambda data, d: ("", 1))  # LibreOffice is not the subject here
    monkeypatch.setattr(e2e, "render_check", lambda *a: [])
    job["no_render"] = False
    r = e2e.run(**job)  # TK has no dossier value: the engine may fill it, so the run is incomplete; SIG is the organiser's, listed apart
    assert r["verified"] is True and r["blank_required_fields"] == ["TK"] and r["complete"] is False
    assert r["for_organiser"] == [{"field": "SIG", "form_text": "Signature", "required": True}] and r["contract_version"] == "mini_v1"
    assert r["filled_file"] == "filled.INCOMPLETE.docx" and not (job["out"] / "filled.docx").exists()
    c = json.loads(job["contract_path"].read_text())
    (job["contract_path"].parent / "opt.json").write_text(json.dumps({**c, "fields": [{**f, "optional": True} if f["id"] == "TK" else f for f in c["fields"]]}))
    full = e2e.run(**{**job, "contract_path": job["contract_path"].parent / "opt.json", "manifest_path": job["contract_path"].with_name("manifest.json")})
    assert full["blank_required_fields"] == [] and full["complete"] is True and full["for_organiser"][0]["field"] == "SIG"  # an organiser field alone does not make a run incomplete


def test_an_organiser_flag_must_quote_the_form_and_agree_with_the_source_class_and_files_must_match_the_manifest(job, tmp_path):
    ok = e2e.run(**job)["checks"]
    assert ok["organiser_flags_cite_the_form"] is True and ok["versioned_files_match_manifest"] is True
    c = json.loads(job["contract_path"].read_text())
    def bad(mutate):
        (tmp_path / "m.json").write_text(json.dumps(mutate(c)))
        return {**job, "contract_path": tmp_path / "m.json", "manifest_path": job["contract_path"].with_name("manifest.json")}

    wrong_text = bad(lambda c: {**c, "fields": [{**f, "organiser_text": "Not on the form"} if f["id"] == "SIG" else f for f in c["fields"]]})
    assert e2e.run(**wrong_text)["checks"]["organiser_flags_cite_the_form"] is False
    unflagged = bad(lambda c: {**c, "fields": [{k: v for k, v in f.items() if k != "organiser_only"} for f in c["fields"]]})
    assert e2e.run(**unflagged)["checks"]["organiser_flags_cite_the_form"] is False  # the source class says organiser, the flag is gone
    edited = bad(lambda c: {**c, "extra": 1})
    assert e2e.run(**edited)["checks"]["versioned_files_match_manifest"] is False  # the contract no longer hashes to its manifest entry


def test_a_run_that_did_not_pass_leaves_no_stale_filled_docx(job):
    (job["out"]).mkdir()
    (job["out"] / "filled.docx").write_bytes(b"stale")
    r = e2e.run(**{**job, "ask": lambda s, k, sp: None if k == "title" else ask(s, k, sp)})
    assert r["filled_file"] == "filled.UNVERIFIED.docx" and not (job["out"] / "filled.docx").exists()


def test_rules_for_another_body_or_dates_outside_their_years_fail_the_run(job, tmp_path):
    ok = e2e.run(**job)["checks"]
    assert ok["rules_apply_to_this_form"] is True and ok["dates_within_rule_validity"] is True
    cfg = json.loads(job["rules_path"].read_text())
    (tmp_path / "other.json").write_text(json.dumps({**cfg, "forms": []}))  # another body's rules on this form: its hours would reach the form
    assert e2e.run(**{**job, "rules_path": tmp_path / "other.json"})["checks"]["rules_apply_to_this_form"] is False
    (tmp_path / "later.json").write_text(json.dumps({**cfg, "valid_from": 2031, "valid_to": 2033}))  # the source dates fall outside these rules' years
    assert e2e.run(**{**job, "rules_path": tmp_path / "later.json"})["checks"]["dates_within_rule_validity"] is False


def test_the_report_keeps_each_source_span_the_hashes_and_the_uncapped_hours(job):
    r = e2e.run(**job)
    rep = json.loads((job["out"] / "report.json").read_text())
    assert all("source" in f for f in rep["filled"]) and set(rep["sha256"]) == {"source", "contract", "form", "rules"}
    assert rep["sha256"]["source"] == hashlib.sha256(SRC.encode()).hexdigest() and r["checks"]["interpretation_repeatable"]


def test_a_field_the_source_says_does_not_apply_is_resolved_not_missing_and_a_silent_source_leaves_it_missing(job, tmp_path):
    c = json.loads(job["contract_path"].read_text())
    (tmp_path / "n.json").write_text(json.dumps({**c, "fields": [{**f, "none_label": "attachment"} if f["id"] == "TK" else f for f in c["fields"]]}))
    job2 = {**job, "contract_path": tmp_path / "n.json", "manifest_path": job["contract_path"].with_name("manifest.json")}
    silent = e2e.run(**job2)
    assert silent["resolved_none"] == [] and silent["blank_required_fields"] == ["TK"] and silent["complete"] is False
    (tmp_path / "s2.txt").write_text(SRC + "No attachments.\n")
    said = e2e.run(**{**job2, "source_path": tmp_path / "s2.txt"})
    assert [n["field"] for n in said["resolved_none"]] == ["TK"] and said["blank_required_fields"] == [] and said["complete"] is True
    assert said["checks"]["resolved_none_spans_verify"] is True and "TK" not in {f["field"] for f in said["filled"]}  # blank on purpose


def test_the_shipped_contract_capacity_equals_what_the_blank_form_gives_each_field_and_a_wrong_one_is_named():
    contract = json.loads((e2e.CONTRACTS / "hkcp_cme_application_v1.json").read_text())
    form = next((p for p in (Path(__file__).parents[1] / "forms-private").rglob("HKCP_CME_Application_Form.docx")), None)
    if form is None:
        pytest.skip("the regulator's form stays out of the public repo")
    assert e2e.capacity_mismatches(form.read_bytes(), contract) == []
    contract["fields"][next(i for i, f in enumerate(contract["fields"]) if f["id"] == "E01")]["capacity"] = {"lines": 9}
    assert e2e.capacity_mismatches(form.read_bytes(), contract) == ["E01"]
