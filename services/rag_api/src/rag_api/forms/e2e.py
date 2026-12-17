"""End-to-end official-form fill for one body (Gate 3), run offline: rule config, source text, local interpretation, fill of the
ORIGINAL DOCX, checks, render. `python -m rag_api.forms.e2e --rules <rules.json> --source <text>`. Exit 0 only when every check passed.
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

from lxml import etree
from pypdf import PdfReader

from rag_api.forms import interpret, rules
from rag_api.forms.fill_docx import CHECKED, NS, fill, integrity

REPO = Path(__file__).resolve().parents[5]
PIN = "LibreOffice 26.8"  # the renderer this check is proven with: `soffice --version` must start with it
SOFFICE = [shutil.which("soffice") or "", "/Applications/LibreOffice.app/Contents/MacOS/soffice"]
_flat = lambda t: re.sub(r"\s+", "", t)


def readback(filled: bytes, contract: dict, report: dict) -> list[str]:
    """Each filled field, re-read from the output file, holds its value."""
    root = etree.fromstring(zipfile.ZipFile(io.BytesIO(filled)).read(contract["xml_part"]))
    by_id = {f["id"]: f for f in contract["fields"]}
    bad = []
    for r in report["filled"]:
        f = by_id[r["field"]]
        node = root.xpath(f["xpath"], namespaces=NS)[0]
        if f["kind"] == "glyph_choice":
            sym = node.findall(".//w:sym", NS)[f["options"].index(r["value"])]
            ok = sym.get(f"{{{NS['w']}}}char") == CHECKED[sym.get(f"{{{NS['w']}}}font")]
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


def render(docx: bytes, workdir: Path) -> tuple[str, int] | None:
    """(text, page count) of the DOCX rendered to PDF by the pinned LibreOffice, or None when it is not installed."""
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
    pages = PdfReader(workdir / "doc.pdf").pages
    return "\n".join(p.extract_text() for p in pages), len(pages)


def run(rules_path: Path, source_path: Path, contract_path: Path, form_path: Path, corpus: Path, out: Path, no_render: bool = False) -> dict:
    cfg = rules.load(rules_path)
    contract = json.loads(contract_path.read_text(encoding="utf-8"))
    master, source = form_path.read_bytes(), source_path.read_text(encoding="utf-8")
    checks = {"rule_evidence": rules.check_evidence(cfg, corpus) == [],
              "form_is_the_contracted_file": hashlib.sha256(master).hexdigest() == contract["form_sha256"]}
    keys = interpret.keys_from_contract(contract)
    dossier, review = interpret.interpret(source, keys, source_path.name)
    filled, report = fill(master, contract, dossier, cfg["daily_cap_hours"])
    checks["deterministic"] = filled == fill(master, contract, dossier, cfg["daily_cap_hours"])[0]
    checks["touched_only_contracted_fields"] = all(integrity(master, filled, contract).values())
    checks["filled_values_read_back"] = readback(filled, contract, report) == []
    checks["values_trace_to_source_spans"] = trace(report, dossier, source, keys) == []
    if no_render:
        checks["rendered"] = "SKIPPED (--no-render)"
    else:
        with tempfile.TemporaryDirectory() as d1, tempfile.TemporaryDirectory() as d2:
            got, base = render(filled, Path(d1)), render(master, Path(d2))
        if got is None:
            checks["rendered"] = "FAILED: LibreOffice is not installed"
        else:
            missing = [r["field"] for r in report["filled"] if _flat(r["value"].split("\n")[0]) not in _flat(got[0])]
            checks["rendered"] = (not missing and got[1] == base[1]) or f"FAILED: values missing {missing}, pages {got[1]} against {base[1]} in the blank form"
    out.mkdir(parents=True, exist_ok=True)
    (out / "filled.docx").write_bytes(filled)
    result = {"rules_version": cfg["rules_version"], "checks": checks,
              "filled": [{"field": r["field"], "value": r["value"], "source_class": r["source_class"]} for r in report["filled"]],
              "REVIEW_REQUIRED": {"dossier_keys": review, "form_fields": report["flags"]}}
    (out / "report.json").write_text(json.dumps(result, indent=1), encoding="utf-8")
    result["passed"] = all(v is True or str(v).startswith("SKIPPED") for v in checks.values())
    return result


def main(argv: list[str] | None = None) -> int:
    a = argparse.ArgumentParser(prog="rag_api.forms.e2e")
    a.add_argument("--rules", dest="rules_path", type=Path, required=True)
    a.add_argument("--source", dest="source_path", type=Path, required=True)
    scratch = REPO / "scratch-demo"
    a.add_argument("--contract", dest="contract_path", type=Path, default=scratch / "rag-eval-v1" / "contract_hkcp_v1.json")
    a.add_argument("--form", dest="form_path", type=Path, default=scratch / "rag-corpus" / "HKCP_CME_Application_Form.docx")
    a.add_argument("--corpus", type=Path, default=scratch / "rag-corpus")
    a.add_argument("--out", type=Path, default=scratch / "e2e-out")
    a.add_argument("--no-render", action="store_true", help="skip the render check (reported as SKIPPED, never as passed)")
    r = run(**vars(a.parse_args(argv)))
    print(json.dumps({k: r[k] for k in ("rules_version", "checks", "passed")}, indent=1))
    print(f"filled {len(r['filled'])} fields; REVIEW_REQUIRED: {len(r['REVIEW_REQUIRED']['dossier_keys'])} dossier keys, {len(r['REVIEW_REQUIRED']['form_fields'])} form fields")
    return 0 if r["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
