"""Card B9-S2-B. Run from services/rag_api/:

    uv run --group corpus python -m evaluation.tools.check_quotes

Checks every development case against the corpus in <repo root>/scratch-demo/rag-corpus/:
- every expected passage quote is a whitespace-normalised substring of the text of the file with that source_sha256;
- every unanswerable_basis term has 0 case-insensitive hits across the whole corpus.
Exits 1 on any failure.
"""

import json
import sys
from pathlib import Path

from evaluation.schema import Case
from evaluation.tools.build_manifest import corpus_files, extract_text, sha256

CASES = Path(__file__).resolve().parents[1] / "cases" / "development"


def norm(text: str) -> str:
    return " ".join(text.split())


def main() -> int:
    files, _ = corpus_files()
    if not files:
        print("STATUS: BLOCKED: corpus folder is empty", file=sys.stderr)
        return 1
    corpus = {sha256(p): norm(extract_text(p)[0]) for p in files}
    everything = "\n".join(corpus.values()).casefold()

    paths = sorted(p for p in CASES.glob("*.json") if not p.name.startswith("."))
    if not paths:
        print(f"no cases in {CASES}", file=sys.stderr)
        return 1
    failures: list[str] = []
    for path in paths:
        case = Case.model_validate(json.loads(path.read_text()))
        for passage in case.expected_passages:
            text = corpus.get(passage.source_sha256)
            if text is None:
                failures.append(f"{case.case_id}: no corpus file has sha256 {passage.source_sha256[:12]}")
            elif norm(passage.quote) not in text:
                failures.append(f"{case.case_id}: quote not found: {passage.quote[:60]!r}")
        for term in case.unanswerable_basis or []:
            if not term.strip():
                continue
            hits = everything.count(norm(term).casefold())
            if hits:
                failures.append(f"{case.case_id}: unanswerable_basis term {term!r} has {hits} hit(s)")

    for failure in failures:
        print(failure, file=sys.stderr)
    print(f"checked {len(paths)} case(s) against {len(corpus)} file(s): {len(failures)} failure(s)")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
