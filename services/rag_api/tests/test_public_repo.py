"""The remote is public: nothing private may be tracked, anywhere in the repo. Real organiser dossiers, the regulator's form and the scratch corpus stay local."""

import re
import subprocess

ROOT = subprocess.run(["git", "rev-parse", "--show-toplevel"], capture_output=True, text=True, check=True).stdout.strip()
TRACKED = subprocess.run(["git", "-C", ROOT, "ls-files"], capture_output=True, text=True, check=True).stdout.split("\n")
FORBIDDEN = re.compile(r"(^|/)(dossiers[^/]*|forms-private|scratch-demo)(/|$)|\.(docx|pdf|safetensors|gguf|onnx)$", re.I)
OWN = "docs/source-buildpack/"  # Eventar's own architecture documents, the only tracked DOCX


def test_no_private_or_regulator_file_is_tracked():
    assert [p for p in TRACKED if FORBIDDEN.search(p) and not p.startswith(OWN)] == []


def test_no_tracked_case_file_carries_a_quote_of_the_regulator_text():
    import json

    cases = [p for p in TRACKED if re.search(r"(^|/)evaluation/cases/.+\.json$", p)]
    assert cases and [p for p in cases for x in json.loads(open(f"{ROOT}/{p}").read()).get("expected_passages", []) if "quote" in x] == []
