"""The remote is public: nothing private may be tracked, anywhere in the repo. Real organiser dossiers, the regulator's form and the scratch corpus stay local."""

import re
import subprocess

ROOT = subprocess.run(["git", "rev-parse", "--show-toplevel"], capture_output=True, text=True, check=True).stdout.strip()
TRACKED = subprocess.run(["git", "-C", ROOT, "ls-files"], capture_output=True, text=True, check=True).stdout.split("\n")
FORBIDDEN = re.compile(r"(^|/)(dossiers[^/]*|forms-private|scratch-demo)(/|$)|\.(docx|pdf|safetensors|gguf|onnx)$", re.IGNORECASE)
OWN = "docs/source-buildpack/"  # Eventar's own architecture documents, the only tracked DOCX


def test_no_private_or_regulator_file_is_tracked():
    assert [p for p in TRACKED if FORBIDDEN.search(p) and not p.startswith(OWN)] == []


def test_no_tracked_case_file_carries_a_quote_of_the_regulator_text():
    import json

    cases = [p for p in TRACKED if re.search(r"(^|/)evaluation/cases/.+\.json$", p)]
    assert cases and [p for p in cases for x in json.loads(open(f"{ROOT}/{p}").read()).get("expected_passages", []) if "quote" in x] == []


def _words(text: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", text.lower())


def _private_text(path) -> str:
    if path.suffix == ".pdf":
        import pypdf

        return "\n".join(pg.extract_text() or "" for pg in pypdf.PdfReader(str(path)).pages)
    if path.suffix == ".docx":
        import docx

        d = docx.Document(str(path))
        return "\n".join([x.text for x in d.paragraphs] + [c.text for t in d.tables for r in t.rows for c in r.cells])
    return path.read_text(errors="ignore")


def test_no_tracked_graph_or_handoff_repeats_eight_words_of_a_private_source():
    """Graph output and handoffs may name files, never copy their text. Runs where the private sources exist (the owner's machine); CI skips."""
    import pathlib

    import pytest

    here = pathlib.Path(ROOT)
    common = pathlib.Path(subprocess.run(["git", "-C", ROOT, "rev-parse", "--git-common-dir"], capture_output=True, text=True, check=True).stdout.strip())
    dirs = [here / "services/rag_api/dossiers-private/xmas-2026", here / "services/rag_api/dossiers-private/holdout-woundcare-2027",
            here / "scratch-demo/rag-corpus", (common if common.is_absolute() else here / common).parent / "scratch-demo/rag-corpus"]
    private = [p for d in dirs if d.is_dir() for p in d.iterdir() if p.suffix in (".pdf", ".docx", ".txt", ".md", ".json") and p.name != "FROZEN-CODE.txt"]
    if not private:
        pytest.skip("private sources are not on this machine")
    grams = set()
    for p in private:
        w = _words(_private_text(p))
        grams |= {" ".join(w[i : i + 8]) for i in range(len(w) - 7)}
    public = [f for f in TRACKED if f.startswith("graphify-out/") or re.match(r"docs/plans/handoff_.*\.md$", f)]
    hits = []
    for f in public:
        w = _words(pathlib.Path(ROOT, f).read_text(errors="ignore"))
        if any(" ".join(w[i : i + 8]) in grams for i in range(len(w) - 7)):
            hits.append(f)
    assert public and hits == []
