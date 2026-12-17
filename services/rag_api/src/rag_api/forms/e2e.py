"""End-to-end official-form fill for one body (Gate 3), run offline: rule config, source text, local interpretation, fill of the
ORIGINAL DOCX, checks, render. `python -m rag_api.forms.e2e --rules <rules.json> --source <text>`. Exit 0 only when every check passed (`verified`); `complete` says no required field the engine may fill is blank; `for_organiser` lists the fields only a person may complete.
A key the run could not state with a verified span is REVIEW_REQUIRED and its form field stays blank; the organiser decides."""

import argparse
import hashlib
import io
import json
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

import pdfplumber
from lxml import etree

from rag_api.forms import event_record, interpret, placement, rules
from rag_api.forms.fill_docx import (
    CHECKED,
    NS,
    fill,
    hours,
    hours_text,
    integrity,
    measure_lines,
    over_capacity,
)

REPO = Path(__file__).resolve().parents[5]
SERVICE = Path(__file__).resolve().parents[3]
MAPPINGS = Path(__file__).with_name("mappings")
CONTRACTS = Path(__file__).with_name("contracts")  # versioned contracts and their manifest; the form itself is the regulator's file and stays out of the public repo
PIN = "LibreOffice 26.8"  # the renderer this check is proven with: `soffice --version` must start with it
SOFFICE = [shutil.which("soffice") or "", "/Applications/LibreOffice.app/Contents/MacOS/soffice"]
_flat = lambda t: re.sub(r"\s+", "", t)


def readback(master: bytes, filled: bytes, contract: dict, report: dict) -> list[str]:
    """Each filled field, re-read from the output file, holds its value. A choice field has exactly its chosen option checked and every
    other option still holds the character the blank form had."""
    part = lambda data: etree.fromstring(zipfile.ZipFile(io.BytesIO(data)).read(contract["xml_part"]))
    root, blank = part(filled), part(master)
    by_id = {f["id"]: f for f in contract["fields"]}
    char = lambda sym: sym.get(f"{{{NS['w']}}}char")
    bad = []
    for r in report["filled"]:
        f = by_id[r["field"]]
        node = root.xpath(f["xpath"], namespaces=NS)[0]
        if f["kind"] == "glyph_choice":
            got, was = ([char(s) for s in n.findall(".//w:sym", NS)] for n in (node, blank.xpath(f["xpath"], namespaces=NS)[0]))
            font = node.findall(".//w:sym", NS)[0].get(f"{{{NS['w']}}}font")
            want = f["options"].index(r["value"])
            ok = len(got) == len(was) == len(f["options"]) and all((g == CHECKED[font]) == (i == want) and (i == want or g == w) for i, (g, w) in enumerate(zip(got, was, strict=True)))
        else:
            ok = all(_flat(line) in _flat("".join(node.itertext())) for line in r["value"].split("\n"))
        if not ok:
            bad.append(r["field"])
    return bad


def trace(report: dict, dossier: dict, source: str, keys: dict) -> list[str]:
    """Each dossier value comes from its source span: the words at the span parse to the value."""
    bad = []
    for r in report["filled"]:
        if r["source_class"] == "dossier":
            s = r["source"]
            if interpret._typed(source[s["quote_start"]:s["quote_end"]], keys[s["loc"]]) != r["value"]:
                bad.append(r["field"])
    return bad


def grown_fields(contract: dict, filled: list[dict]) -> set[str]:
    """Growable fields written over their capacity: the only ones whose row may be taller than the blank form's."""
    by_id = {f["id"]: f for f in contract["fields"]}
    return {r["field"] for r in filled if by_id[r["field"]].get("growable") and over_capacity(by_id[r["field"]], r["value"])}


def render_problems(contract_path: Path, contract: dict, blank_pdf: bytes, filled_pdf: bytes, filled: list[dict], kinds: dict[str, str], out: Path) -> list[str]:
    """Why the filled render fails the position check (`placement`), empty when it passes: it is the blank render the cell map was made from, the page count is
    the blank's, every written value is inside its own cell, and nothing outside the written cells moved."""
    try:
        cellmap = json.loads(contract_path.with_name(f"{contract['contract_version']}.cellmap.json").read_text(encoding="utf-8"))
    except FileNotFoundError:
        return ["no cell map beside the contract: run `python -m rag_api.forms.placement`"]
    if placement.raster_hash(blank_pdf) != cellmap["blank_raster_sha256"]:
        return ["the blank render is not the one the cell map was made from (renderer or form changed)"]
    pages = [len(pdfplumber.open(io.BytesIO(b)).pages) for b in (filled_pdf, blank_pdf)]
    ids = [r["field"] for r in filled if r["field"] in cellmap["regions"]] + [f for f, r in cellmap["regions"].items() if r.get("anchor")]
    geo = placement.locate(filled_pdf, cellmap, ids, grown_fields(contract, filled))
    values = {r["field"]: r["value"] for r in filled if kinds[r["field"]] != "glyph_choice" and r["field"] in geo["rects"]}
    out.mkdir(parents=True, exist_ok=True)
    return ([f"pages {pages[0]} against {pages[1]} in the blank form"] if pages[0] != pages[1] else []) + geo["bad"] + placement.placement_problems(filled_pdf, geo["rects"], values) \
        + placement.diff_problems(blank_pdf, filled_pdf, geo, out)


def render(docx: bytes, workdir: Path) -> bytes | None:
    """The DOCX rendered to PDF by the pinned LibreOffice, or None when it is not installed."""
    soffice = next((c for c in SOFFICE if c and Path(c).is_file()), None)
    if soffice is None:
        return None
    version = subprocess.run([soffice, "--version"], capture_output=True, text=True, check=True).stdout.strip()
    if not version.startswith(PIN):
        raise RuntimeError(f"renderer is {version!r}, pinned {PIN!r}")
    src = workdir / "doc.docx"
    src.write_bytes(docx)
    subprocess.run([soffice, "--headless", f"-env:UserInstallation=file://{workdir}/profile", "--convert-to", "pdf", "--outdir", str(workdir), str(src)],
                   check=True, capture_output=True, timeout=300)
    return (workdir / "doc.pdf").read_bytes()


NAMES = ("filled.docx", "filled.INCOMPLETE.docx", "filled.UNVERIFIED.docx")


def organiser_citations_missing(master: bytes, contract: dict) -> list[str]:
    """Every field flagged organiser_only quotes form text found in its own paragraph or a context paragraph, and the flag agrees with its source class."""
    root = etree.fromstring(zipfile.ZipFile(io.BytesIO(master)).read(contract["xml_part"]))
    text = lambda xp: _flat("".join(n.xpath("string(.)") for n in root.xpath(xp, namespaces=NS)))
    return [f["id"] for f in contract["fields"]
            if f.get("organiser_only", False) != (f["source_class"] == "organiser_only")
            or f.get("organiser_only") and (not f.get("organiser_text") or _flat(f["organiser_text"]) not in "".join(text(x) for x in [f["xpath"], *f["context_xpaths"]]))]


def capacity_mismatches(master: bytes, contract: dict) -> list[str]:
    """Every free-text field's contract capacity equals what the blank form gives it."""
    root = etree.fromstring(zipfile.ZipFile(io.BytesIO(master)).read(contract["xml_part"]))
    return [f["id"] for f in contract["fields"] if "capacity" in f and f["capacity"] != {"lines": measure_lines(root, f)}]


def write_outputs(out: Path, filled: bytes, verified: bool, complete: bool) -> Path:
    """filled.docx only when verified and complete; filled.INCOMPLETE.docx when verified with a required field blank; else filled.UNVERIFIED.docx. No other name from an earlier run stays behind."""
    out.mkdir(parents=True, exist_ok=True)
    keep = NAMES[0] if verified and complete else NAMES[1] if verified else NAMES[2]
    (out / keep).write_bytes(filled)
    for n in NAMES:
        if n != keep:
            (out / n).unlink(missing_ok=True)
    return out / keep


def run(rules_path: Path, source_path: Path | None, contract_path: Path, form_path: Path, corpus: Path, out: Path, no_render: bool = False,
        ask=interpret._ask, model_info=interpret.model_info, manifest_path: Path | None = None, record_path: Path | None = None, mapping_path: Path | None = None) -> dict:
    cfg = rules.load(rules_path)
    contract = json.loads(contract_path.read_text(encoding="utf-8"))
    master, source = form_path.read_bytes(), source_path.read_text(encoding="utf-8") if source_path else None
    manifest = json.loads((manifest_path or contract_path.with_name("manifest.json")).read_text(encoding="utf-8")).get(contract["contract_version"], {})
    sha = lambda b: hashlib.sha256(b).hexdigest()
    checks = {"rule_evidence": rules.check_evidence(cfg, corpus) == [],
              "versioned_files_match_manifest": (manifest.get("contract_sha256"), manifest.get("form_sha256")) == (sha(contract_path.read_bytes()), sha(master)),
              "capacity_matches_the_form": capacity_mismatches(master, contract) == [],
              "organiser_flags_cite_the_form": organiser_citations_missing(master, contract) == [],
              "form_is_the_contracted_file": hashlib.sha256(master).hexdigest() == contract["form_sha256"],
              "rules_apply_to_this_form": contract["form"] in cfg["forms"]}
    keys = interpret.keys_from_contract(contract)
    if record_path:  # the organiser's event record instead of a source text: no model, no interpretation
        record, mapping = (json.loads(p.read_text(encoding="utf-8")) for p in (record_path, mapping_path or MAPPINGS / f"{contract['contract_version']}.json"))
        bad = event_record.problems(record)
        build = lambda: event_record.to_dossier(record, mapping, source, source_path.name if source_path else None) if not bad else ({}, {"record": "; ".join(bad)}, [])
        dossier, review, none = build()
        checks["record_valid"] = not bad
        checks["mapping_keys_in_contract"] = mapping["contract"] == contract["contract_version"] and {k for k in dossier if not k.endswith(".minutes")} <= set(keys)
        checks["record_fits_form"] = not {"days", "speakers"} & review.keys()  # an event with more days or speakers than the form holds is not complete
        checks["no_proposal_refused"] = not any("proposal_" in r for r in review.values())
        checks["interpretation_repeatable"] = build() == (dossier, review, none)
    else:
        dossier, review = interpret.interpret(source, keys, source_path.name, ask=ask)
        none = interpret.resolved_none(source, contract, source_path.name)
        checks["interpretation_repeatable"] = interpret.interpret(source, keys, source_path.name, ask=ask) == (dossier, review)
    years = [int(v["value"][:4]) for k, v in dossier.items() if keys.get(k, {}).get("type") == "date"]
    checks["dates_within_rule_validity"] = all(cfg["valid_from"] <= y <= cfg["valid_to"] for y in years)
    checks["resolved_none_spans_verify"] = all("quote_start" not in n or source[n["quote_start"]:n["quote_end"]] == n["quote"] for n in none)
    def fill_checked(refuse: dict[str, str]) -> tuple[bytes, dict]:
        filled, report = fill(master, contract, dossier, cfg["daily_cap_hours"], refuse)
        checks["deterministic"] = filled == fill(master, contract, dossier, cfg["daily_cap_hours"], refuse)[0]
        checks["touched_only_contracted_fields"] = all(integrity(master, filled, contract).values())
        checks["filled_values_read_back"] = readback(master, filled, contract, report) == []
        checks["values_trace_to_source_spans"] = (trace(report, dossier, source, keys) if not record_path else event_record.retrace(dossier, mapping, source) + [r["field"] for r in report["filled"] if r["source_class"] == "dossier" and r["source"]["provenance"] not in ("organiser_entered", "extracted_proposal", "derived")]) == []
        return filled, report

    filled, report = fill_checked({})
    kinds = {f["id"]: f["kind"] for f in contract["fields"]}
    notes = {"rendered_glyph": "NOT VERIFIED (manual Word check)"} if "glyph_choice" in {kinds[r["field"]] for r in report["filled"]} else {}
    if no_render:
        checks["rendered"] = "SKIPPED (--no-render)"
    else:
        with tempfile.TemporaryDirectory() as d1, tempfile.TemporaryDirectory() as d2:
            got, base = render(filled, Path(d1)), render(master, Path(d2))
        if got is None:
            checks["rendered"] = "FAILED: LibreOffice is not installed"
        else:
            bad = render_problems(contract_path, contract, base, got, report["filled"], kinds, out)
            if bad and (grown := grown_fields(contract, report["filled"])):  # the growth did not stay bounded: the field goes to review, blank, and the form is rendered again without it
                filled, report = fill_checked({g: f"growth_rejected: {bad[0]}" for g in grown})
                with tempfile.TemporaryDirectory() as d1:
                    got = render(filled, Path(d1))
                bad = render_problems(contract_path, contract, base, got, report["filled"], kinds, out)
            checks["rendered"] = not bad or f"FAILED: {bad}"
    by_id = {f["id"]: f for f in contract["fields"]}
    capped = {}  # a derived value the rule changed: the uncapped number, so nobody reads 8.00 against a 17:45 end as an error
    for r in report["filled"]:
        if r["source_class"] == "rule_derived":
            ins = [k.removeprefix("event_dossier:") for k in by_id[r["field"]]["provenance"]["inputs"]]
            raw = hours_text(int(dossier[ins[0].rpartition(".")[0] + ".minutes"]["value"]), None) if ins[0].rpartition(".")[0] + ".minutes" in dossier else hours(*(dossier[k]["value"] for k in ins), None)
            if raw != r["value"]:
                capped[r["field"]] = raw
    result = {"rules_version": cfg["rules_version"], "contract_version": contract["contract_version"], "checks": checks, "notes": notes, "interpretation_model": None if record_path else model_info(), **({"record": {"mapping_version": mapping["mapping_version"], "sha256": sha(record_path.read_bytes())}} if record_path else {}),
              "sha256": {**({"source": sha(source.encode())} if source is not None else {}), "contract": sha(contract_path.read_bytes()), "form": sha(master), "rules": sha(rules_path.read_bytes())},
              "filled": [{"field": r["field"], "value": r["value"], "source_class": r["source_class"], "source": r["source"],
                          **({"capped_from": capped[r["field"]]} if r["field"] in capped else {})} for r in report["filled"]],
              "REVIEW_REQUIRED": {"dossier_keys": review, "form_fields": report["flags"]}}
    result["verified"] = all(v is True for v in checks.values())  # a skipped check is not a pass
    done = {r["field"] for r in report["filled"]}
    open_ = [f for f in contract["fields"] if f["id"] not in done]
    resolved = {n["field"] for n in none}  # the source says it does not apply: blank on purpose, so not a missing value
    result["resolved_none"] = none
    result["blank_required_fields"] = [f["id"] for f in open_ if not f["optional"] and not f.get("organiser_only") and f["id"] not in resolved]
    result["for_organiser"] = [{"field": f["id"], "form_text": f["organiser_text"], "required": not f["optional"]} for f in open_ if f.get("organiser_only")]
    result["complete"] = not result["blank_required_fields"]
    result["filled_file"] = write_outputs(out, filled, result["verified"], result["complete"]).name
    (out / "report.json").write_text(json.dumps(result, indent=1), encoding="utf-8")
    return result


def exit_code(r: dict) -> int:
    """0 every check passed; 1 a check failed; 2 nothing failed but a check did not run. Blank required fields do not change it: read `complete`."""
    failed = any(v is False or str(v).startswith("FAILED") for v in r["checks"].values())
    return 1 if failed else 0 if r["verified"] else 2


def main(argv: list[str] | None = None) -> int:
    a = argparse.ArgumentParser(prog="rag_api.forms.e2e")
    a.add_argument("--rules", dest="rules_path", type=Path, required=True)
    a.add_argument("--source", dest="source_path", type=Path, help="the source text to interpret; with --record, the text the record's proposals point into")
    a.add_argument("--record", dest="record_path", type=Path, help="an event record (event_record_v1) to fill from instead of interpreting a source text")
    a.add_argument("--mapping", dest="mapping_path", type=Path, help="the record-to-contract mapping (default: mappings/<contract_version>.json)")
    scratch = REPO / "scratch-demo"
    a.add_argument("--contract", dest="contract_path", type=Path, default=CONTRACTS / "hkcp_cme_application_v1.json")
    a.add_argument("--form", dest="form_path", type=Path, default=SERVICE / "forms-private" / "hkcp_cme_application_v1" / "HKCP_CME_Application_Form.docx")
    a.add_argument("--corpus", type=Path, default=scratch / "rag-corpus")
    a.add_argument("--out", type=Path, default=scratch / "e2e-out")
    a.add_argument("--no-render", action="store_true", help="skip the render check (exit code 2: not verified)")
    args = a.parse_args(argv)
    if not (args.source_path or args.record_path):
        a.error("give --source, or --record")
    r = run(**vars(args))
    print(json.dumps({k: r[k] for k in ("rules_version", "contract_version", "checks", "notes", "verified", "complete", "blank_required_fields", "resolved_none", "for_organiser", "filled_file")}, indent=1))
    print(f"filled {len(r['filled'])} fields; REVIEW_REQUIRED: {len(r['REVIEW_REQUIRED']['dossier_keys'])} dossier keys, {len(r['REVIEW_REQUIRED']['form_fields'])} form fields")
    return exit_code(r)


if __name__ == "__main__":
    sys.exit(main())
