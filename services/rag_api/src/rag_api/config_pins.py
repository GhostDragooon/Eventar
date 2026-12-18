"""Config files the gates read are pinned by sha256 (config_pins.json) and checked for emptiness, so a blanked, truncated or NaN-edited file
stops the service at start instead of silently passing every query. Recipe: `python -m rag_api.config_pins --write` after a reviewed edit."""

import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).parent
PINS = ROOT / "config_pins.json"
FILES = ["scope_v1.json", *sorted(str(p.relative_to(ROOT)) for p in (ROOT / "forms").glob("*/*.json"))]


REQUIRED = {"scope_v1.json": ["bodies", "body_pattern", "year_pattern", "key_patterns", "documents", "lead_words"],
            "forms/contracts/hkcp_cme_application_v1.json": ["fields"], "forms/rules/hkcp_2026-2028_v1.json": [], "forms/mappings/hkcp_cme_application_v1.json": []}


def _missing(rel, data):
    """Required keys that are absent or empty; a contract field with a capacity must carry capacity.lines > 0."""
    out = [f"{rel}: required key '{k}' absent or empty" for k in REQUIRED.get(rel, []) if not data.get(k)]
    out += [f"{rel}: field {f.get('id')} has no capacity.lines > 0" for f in data.get("fields", []) if "capacity" in f and not (isinstance(f["capacity"].get("lines"), int) and f["capacity"]["lines"] > 0)]
    return out


def _nan(token):
    raise ValueError(f"non-finite number {token}")


def verify(root: Path = ROOT, pins: Path = PINS) -> None:
    want = json.loads(pins.read_text())
    problems = []
    for rel in FILES:
        f = root / rel
        if not f.is_file():
            problems.append(f"{rel}: missing")
            continue
        raw = f.read_bytes()
        if hashlib.sha256(raw).hexdigest() != want.get(rel):
            problems.append(f"{rel}: hash differs from config_pins.json")
        try:
            data = json.loads(raw, parse_constant=_nan)
        except ValueError as e:
            problems.append(f"{rel}: {e}")
            continue
        problems += _missing(rel, data)
    if problems:
        raise RuntimeError("config check failed, refusing to start:\n  " + "\n  ".join(problems))


if __name__ == "__main__":
    if "--write" in sys.argv:
        PINS.write_text(json.dumps({r: hashlib.sha256((ROOT / r).read_bytes()).hexdigest() for r in FILES}, indent=1, sort_keys=True) + "\n")
    verify()
    print("config ok")
