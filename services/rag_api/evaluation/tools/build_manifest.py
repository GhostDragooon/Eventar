"""Card B9-S2-B. Run from services/rag_api/:

    uv run --group corpus python -m evaluation.tools.build_manifest

Reads <repo root>/scratch-demo/rag-corpus/ (gitignored, never committed) and writes evaluation/corpus_manifest.json.
The proposed metadata (body_short_name, family, declared_version) comes from PROPOSED below, read off each file's
title page; every entry stays metadata_review "pending" until Ivan confirms it with the case review. A rerun keeps the
metadata already in corpus_manifest.json (so a review is not reset) and refuses when a listed file is missing or changed.
"""

import hashlib
import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[4]
CORPUS = REPO_ROOT / "scratch-demo" / "rag-corpus"
MANIFEST = Path(__file__).resolve().parents[1] / "corpus_manifest.json"

# Keyed by source_sha256, so a changed file loses its proposal instead of inheriting it.
PROPOSED = {
    "1c0d7dbc5874f2e0adf652723bbde88f8035dca58a562fb84bfbdbd4253d045c": ("HKCP", "body_rule_source", "2026-2028"),
    "00919b631591ae81cc116cda0116bf0be83018bf3066afabb3f7c64b2ee25ae0": ("HKCP", "body_rule_source", "2026-2028"),
    "f7ab8dc2008aadd009e80ea743fa0d47fc0351b70a0cb68e929dd8e1bb503200": ("HKCP", "body_rule_source", None),
    "090ab2060da6397497c32ad0431238bbe9c3d484f034d334e147db20f1417e87": ("MCHK", "body_rule_source", None),
    "fe6c07b3c32c48f1a42397087e765bd8066fba1eec089170b2097467333e57be": ("HKAM", "body_rule_source", "2026-28"),
}


def extract_text(path: Path) -> tuple[str, int | None]:
    """Return (text, page_count). PDF: pypdf page.extract_text() joined with newlines. DOCX: every paragraph and
    every table cell in document order (nested tables included); page_count is None."""
    suffix = path.suffix.lower()
    try:
        import docx  # noqa: F401  (only to check the corpus group is installed)
    except ModuleNotFoundError:
        sys.exit("python-docx is missing: run with `uv run --group corpus python -m ...` from services/rag_api/")
    if suffix == ".pdf":
        from pypdf import PdfReader

        reader = PdfReader(path)
        return "\n".join(page.extract_text() for page in reader.pages), len(reader.pages)
    if suffix == ".docx":
        import docx
        from docx.table import Table

        parts: list[str] = []

        def walk(container):
            for item in container.iter_inner_content():
                if isinstance(item, Table):
                    # row.cells repeats a merged cell once per column or row it spans; read each cell once.
                    seen = set()
                    for row in item.rows:
                        for cell in row.cells:
                            if cell._tc not in seen:
                                seen.add(cell._tc)
                                walk(cell)
                else:
                    parts.append(item.text)

        walk(docx.Document(path))
        return "\n".join(parts), None
    raise ValueError(f"unsupported file type: {path.name}")


def corpus_files() -> tuple[list[Path], list[Path]]:
    files = sorted(p for p in CORPUS.glob("*") if p.is_file() and not p.name.startswith("."))
    supported = [p for p in files if p.suffix.lower() in (".pdf", ".docx")]
    return supported, [p for p in files if p not in supported]


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> int:
    files, skipped = corpus_files()
    if not files:
        print(f"STATUS: BLOCKED: no PDF or DOCX in {CORPUS}", file=sys.stderr)
        return 1
    # Keep reviewed metadata: a rerun must not reset what Ivan confirmed, nor drop a file without saying so.
    old = {e["source_sha256"]: e for e in json.loads(MANIFEST.read_text())} if MANIFEST.exists() else {}
    entries = []
    for path in files:
        text, pages = extract_text(path)
        chars = [c for c in text if not c.isspace()]
        han = sum(1 for c in chars if "一" <= c <= "鿿")
        digest = sha256(path)
        body, family, version = PROPOSED.get(digest, (None, "body_rule_source", None))
        kept = old.get(digest, {})
        entries.append({
            "filename": path.name,
            "source_sha256": digest,
            "file_type": path.suffix.lower().lstrip("."),
            "page_count": pages,
            "char_count": len(chars),
            "zh_hant_share": round(han / len(chars), 3) if chars else 0.0,
            "body_short_name": kept.get("body_short_name", body),
            "family": kept.get("family", family),
            "declared_version": kept.get("declared_version", version),
            "metadata_review": kept.get("metadata_review", "pending"),
        })
    missing = sorted(e["filename"] for d, e in old.items() if d not in {x["source_sha256"] for x in entries})
    if missing:
        print(f"refused: these manifest files are missing or changed in {CORPUS}: {', '.join(missing)}. "
              "Restore them, or delete corpus_manifest.json to start over.", file=sys.stderr)
        return 1
    MANIFEST.write_text(json.dumps(entries, indent=2, ensure_ascii=False) + "\n")
    for path in skipped:
        print(f"skipped (not PDF or DOCX): {path.name}", file=sys.stderr)
    over = [e["filename"] for e in entries if e["zh_hant_share"] > 0.05]
    print(f"wrote {MANIFEST.name}: {len(entries)} file(s); zh_hant_share > 0.05: {', '.join(over) or 'none'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
