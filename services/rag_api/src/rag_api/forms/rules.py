"""Versioned rule configs (Gate 3). A body's numeric rules (here the daily cap on credited hours) live in `rules/<id>.json`, never in code,
so a second body is a second file. Every value carries evidence: the source file hash, the page, and the character span in the normalised
page text, with the span's hash. No corpus text is stored (the repo remote is public); `check_evidence` re-reads the PDF and compares."""

import hashlib
import json
import re
from decimal import Decimal
from pathlib import Path

from pypdf import PdfReader

from rag_api.normalise import norm

REQUIRED = ("rules_version", "body", "forms", "valid_from", "valid_to", "daily_cap_hours", "evidence")  # forms: the form files these rules apply to; daily_cap_hours: "8", or null when the body sets none
EVIDENCE_FOR = ("daily_cap_hours", "hours_basis")
WORDS = {w: str(i) for i, w in enumerate(["zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "eleven", "twelve"])}


def load(path: str | Path) -> dict:
    cfg = json.loads(Path(path).read_text(encoding="utf-8"))
    if missing := [k for k in REQUIRED if k not in cfg] + [f"evidence.{k}" for k in EVIDENCE_FOR if k not in cfg.get("evidence", {})]:
        raise ValueError(f"rule config {path} lacks {missing}")
    cap = cfg["daily_cap_hours"]
    if cap is not None and not (isinstance(cap, str) and re.fullmatch(r"\d+(\.\d+)?", str(cap)) and Decimal(cap) > 0):
        raise ValueError(f"rule config {path}: daily_cap_hours must be null (the body sets none) or a positive number in a string, not {cap!r}")
    return cfg


def check_evidence(cfg: dict, corpus_dir: str | Path) -> list[str]:
    """Problems found re-reading each evidence span from its PDF. Empty list = every span matches its hash."""
    bad = []
    for name, ev in cfg["evidence"].items():
        pdf = Path(corpus_dir) / ev["source_filename"]
        if not pdf.is_file() or hashlib.sha256(pdf.read_bytes()).hexdigest() != ev["source_sha256"]:
            bad.append(f"{name}: source file missing or changed")
            continue
        text = norm(PdfReader(pdf).pages[ev["page"] - 1].extract_text())
        if hashlib.sha256(text[ev["start"]:ev["end"]].encode()).hexdigest() != ev["span_sha256"]:
            bad.append(f"{name}: span hash differs on page {ev['page']}")
        elif name == "daily_cap_hours" and cfg["daily_cap_hours"] is not None:  # the cap is the number the source span states
            word = ev.get("cap_token", "").casefold()
            if word not in text[ev["start"]:ev["end"]].casefold() or WORDS.get(word, word) != str(Decimal(cfg["daily_cap_hours"]).normalize()):
                bad.append("daily_cap_hours: the cap is not the number the evidence span states")
    return bad
