"""Card B9-S3-E. Run from services/rag_api/ (needs the three Supabase variables, local stack only):

    PYTHONPATH=src uv run python -m evaluation.tools.load_cases --partition development

Upserts the partition's case files into evaluation_cases on (dataset_version, case_id), with the expected versions
and the child chunks that hold each expected quote. A quote that no child chunk holds prints `unresolved <case_id> <source sha, 12 characters> <why>`, one line per quote;
why is `source not indexed` (for example a DOCX until Stage 5) or `quote in no child chunk` (the text is in a parent only, or split across chunks).
The runner does not read this table in Stage 3; F4 and later stages do. Exit 0 prints the counts.
"""

import argparse
import sys
from typing import get_args

from evaluation.runner import CASES_ROOT, Invalid, load_cases
from evaluation.schema import Case, Partition
from rag_api.gate import eligible, hex_sha
from rag_api.postgrest import send
from rag_api.privileged.client import privileged_client


MAX_ROWS = 1000  # supabase/config.toml max_rows: a longer answer is cut without an error


def norm(text: str) -> str:
    return " ".join(text.split())


def active_versions(client) -> dict[str, dict]:
    """source sha (hex) -> {ids: [version ids], chunks: [(chunk id, normalised text)]} for every eligible indexed version."""
    rows = send(client, "GET", "/rest/v1/document_versions", params={
        "select": "id,review_status,lifecycle_status,active_chunk_set_id,documents!inner(source_sha256,family)",
        "active_chunk_set_id": "not.is.null", "documents.family": "eq.body_rule_source"}) or []
    out = {}
    for row in rows:
        if not eligible(row["review_status"], row["lifecycle_status"]):
            continue
        chunks = send(client, "GET", "/rest/v1/chunks", params={
            "chunk_set_id": f"eq.{row['active_chunk_set_id']}", "parent_chunk_id": "not.is.null",
            "select": "id,text", "limit": "10000"}) or []
        if len(chunks) >= MAX_ROWS:
            raise RuntimeError(f"version {row['id']} has {MAX_ROWS} or more child chunks: PostgREST cuts the answer, page it first")
        entry = out.setdefault(hex_sha(row["documents"]["source_sha256"]), {"ids": [], "chunks": []})
        entry["ids"].append(row["id"])
        entry["chunks"] += [(c["id"], norm(c["text"])) for c in chunks]
    return out


def build_row(case: Case, versions: dict[str, dict]) -> tuple[dict, list[str]]:
    """The evaluation_cases row, and one line per expected quote that no child chunk holds."""
    ids = sorted({i for s in case.expected_sources if s.source_sha256 in versions for i in versions[s.source_sha256]["ids"]})
    passages, problems = [], []
    for p in case.expected_passages:
        quote = norm(p.words())
        found = [cid for cid, text in versions.get(p.source_sha256, {"chunks": []})["chunks"] if quote in text]
        if not found:
            why = "source not indexed" if p.source_sha256 not in versions else "quote in no child chunk"
            problems.append(f"unresolved {case.case_id} {p.source_sha256[:12]} {why}")
        passages.append({"source_sha256": p.source_sha256, "quote": p.words(), "chunk_ids": found})
    row = {"case_id": case.case_id, "question": case.question, "use_case": case.use_case,
           "expected_query_class": case.expected_query_class, "answerability": case.answerability,
           "dataset_partition": case.dataset_partition, "dataset_version": case.dataset_version,
           "reviewer": case.reviewer, "review_status": case.review_status, "organisation_scope": None,
           "expected_source_version_ids": ids, "expected_passages": passages}
    return row, problems


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="evaluation.tools.load_cases")
    parser.add_argument("--partition", required=True, choices=get_args(Partition))
    args = parser.parse_args(argv)
    try:
        cases = load_cases(CASES_ROOT, args.partition)
    except Invalid as error:
        print(error, file=sys.stderr)
        return 1
    with privileged_client() as client:
        versions = active_versions(client)
        rows, unresolved = [], 0
        for case in cases:
            row, problems = build_row(case, versions)
            for line in problems:
                print(line)
            unresolved += bool(problems)
            rows.append(row)
        send(client, "POST", "/rest/v1/evaluation_cases", params={"on_conflict": "dataset_version,case_id"},
             headers={"Prefer": "resolution=merge-duplicates,return=minimal"}, json=rows)
    print(f"{len(rows)} cases loaded, {unresolved} unresolved")
    return 0


if __name__ == "__main__":
    sys.exit(main())
