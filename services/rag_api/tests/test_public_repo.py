"""The remote is public: nothing private may be tracked. Real organiser dossiers, the regulator's form and the scratch corpus stay local."""

import re
import subprocess

TRACKED = subprocess.run(["git", "ls-files"], capture_output=True, text=True, check=True).stdout.split("\n")
FORBIDDEN = re.compile(r"(^|/)(dossiers[^/]*|forms-private|scratch-demo)(/|$)|\.(docx|pdf|safetensors|gguf|onnx)$", re.I)


def test_no_private_or_regulator_file_is_tracked():
    assert [p for p in TRACKED if FORBIDDEN.search(p)] == []
