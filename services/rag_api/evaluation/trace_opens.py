"""Trace every file a run reads: `python -m evaluation.trace_opens <out.jsonl> <module> [args...]` runs the module (like `python -m`) under a
Python audit hook on `open`, then appends {path: sha256} for each file opened for reading under ROOT (the repo clone) at exit. Files under
.venv, site-packages, .git, __pycache__ and the model cache are code or tooling, not inputs, and are skipped."""

import atexit
import hashlib
import json
import runpy
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
SKIP = (".venv", "site-packages", ".git/", "__pycache__", ".hypothesis", "node_modules", ".pytest_cache")
seen: set[str] = set()


def _hook(event, args):
    if event == "open" and isinstance(args[0], str | Path) and "w" not in str(args[1] or "r") and "a" not in str(args[1] or "r") and "x" not in str(args[1] or "r"):
        seen.add(str(args[0]))


def _flush(out: Path):
    found = {}
    for p in seen:
        f = Path(p).resolve()
        if f.is_file() and f.is_relative_to(ROOT) and not any(s in str(f) for s in SKIP):
            found[str(f.relative_to(ROOT))] = hashlib.sha256(f.read_bytes()).hexdigest()
    with out.open("a") as fh:
        fh.write(json.dumps(found, sort_keys=True) + "\n")


if __name__ == "__main__":
    out, mod, *rest = sys.argv[1:]
    sys.addaudithook(_hook)
    atexit.register(_flush, Path(out))
    sys.argv = [mod, *rest]
    runpy.run_module(mod, run_name="__main__", alter_sys=True)
