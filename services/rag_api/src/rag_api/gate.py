"""Stage 3 retrieval gate (B9-S3-D, guideline §10.1). Pure functions of data the router fetched.

Steps 1 and 2 (token, staff and use case) are HTTP errors raised by the router. Steps 3 to 9 raise GateFail,
which the router turns into a 200 `fail` response with one reason code. Steps run in order and stop at the
first failure. Never imports rag_api.privileged.
"""

import hashlib
from pathlib import Path

from rag_api.retrievers.fusion import KEEP

# Evaluation returns the whole fused pool, so recall can be scored at the Stage 7 reranker input (P3, 2026-12-11).
RESULTS = {"production": 5, "evaluation": KEEP}
_OCR = {"suspected", "required"}
_RETIRED = {"superseded", "withdrawn", "archived"}


class GateFail(Exception):
    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


def eligible(review_status: str | None, lifecycle_status: str | None) -> bool:
    """R4.2: approved, and not superseded, withdrawn or archived."""
    return review_status == "approved" and lifecycle_status not in _RETIRED


def hex_sha(value: str | None) -> str:
    return (value or "").removeprefix("\\x")


def check_scope(organisation_id) -> None:
    """Step 3."""
    if not organisation_id:
        raise GateFail("SCOPE_UNRESOLVED")


def check_active_index(rows: list) -> None:
    """Step 4: at least one visible version of the requested families has an active chunk set."""
    if not rows:
        raise GateFail("NO_ACTIVE_INDEX")


def check_candidates(candidates: list[dict], organisation_id) -> list[dict]:
    """Step 5. Returns the eligible candidates, in the order given."""
    org = str(organisation_id)
    for c in candidates:
        if c["scope_type"] == "organisation_private" and str(c["owner_organisation_id"]) != org:
            raise GateFail("CROSS_ORG_CANDIDATE")
    kept = [c for c in candidates if eligible(c["review_status"], c["lifecycle_status"])]
    if kept:
        return kept
    if candidates and all(c["review_status"] == "approved" and c["lifecycle_status"] == "superseded"
                          for c in candidates):
        raise GateFail("SUPERSEDED_ONLY")
    raise GateFail("NO_ELIGIBLE_SOURCE")


def pick(candidates: list[dict], mode: str) -> list[str]:
    """Step 6, first half: the top eligible chunk ids by rank; equal ranks keep the candidates' order (sorted is stable)."""
    top = sorted(candidates, key=lambda c: -c["rank"])[: RESULTS[mode]]
    return [str(c["chunk_id"]) for c in top]


def stored_text_matches(row: dict) -> bool:
    text = row["text"]
    start, end = row["character_start"], row["character_end"]
    return (hashlib.sha256(text.encode("utf-8")).hexdigest() == hex_sha(row["content_sha256"])
            and start is not None and end is not None and len(text) == end - start)


def check_results(chunk_ids: list[str], rows: list[dict], candidates: list[dict]) -> list[dict]:
    """Steps 6 to 9. The pass or fail decision reads the first RESULTS["production"] ids, in every mode, so evaluation
    and production gate alike. Deeper ids (evaluation's Stage 7 pool) are kept only when each passes the same checks
    alone: a bad row past the production depth is left out of the results, never a failed case."""
    head = _check(chunk_ids[:RESULTS["production"]], rows, candidates)
    return head + [r for i in chunk_ids[RESULTS["production"]:] if (r := _alone(i, rows, candidates))]


def _alone(chunk_id: str, rows: list[dict], candidates: list[dict]) -> dict | None:
    try:
        return _check([chunk_id], rows, candidates)[0]
    except GateFail:
        return None


def _check(chunk_ids: list[str], rows: list[dict], candidates: list[dict]) -> list[dict]:
    """Steps 6 to 9 on the second read. `rows` are the fetched chunks; `candidates` the eligible ones.
    Returns the rows in `chunk_ids` order."""
    by_id = {str(r["id"]): r for r in rows}
    picked = [by_id.get(i) for i in chunk_ids]
    found = [r for r in picked if r is not None]
    # 6. Source location.
    if any(r["page_start"] is None for r in found):
        raise GateFail("MISSING_SOURCE_LOCATION")
    # 7. Evidence requirement: every query is a `requirement`; the version must carry a declared version.
    if any(not (r["document_versions"]["declared_version"] or "").strip() for r in found):
        raise GateFail("EVIDENCE_REQUIREMENT_UNMET")
    # 8. Confidence.
    if not any(c["rank"] > 0 for c in candidates):
        raise GateFail("LOW_CONFIDENCE")
    # 9. Hard fails. A chunk the second read no longer returns, or one outside its version's active chunk set, fails the re-check of step 5.
    if len(found) != len(picked) or any(
            not eligible(r["document_versions"]["review_status"], r["document_versions"]["lifecycle_status"])
            or r["chunk_set_id"] != r["document_versions"]["active_chunk_set_id"]  # re-ingested since the search
            for r in found):
        raise GateFail("UNAPPROVED_SOURCE")
    if any(r["document_versions"]["ocr_status"] in _OCR for r in found):
        raise GateFail("OCR_REQUIRED")
    if not all(stored_text_matches(r) for r in found):
        raise GateFail("EVIDENCE_TEXT_MISMATCH")
    return found


def check_rerank_confidence(top_score: float | None, minimum: float | None) -> None:
    """Step 8 with a reranker: the best reranked logit must reach the calibrated minimum. No minimum set, or no reranked candidate: no check."""
    if minimum is not None and top_score is not None and not top_score >= minimum:  # `not >=`, so a NaN score abstains
        raise GateFail("LOW_CONFIDENCE")


def result(row: dict, mode: str) -> dict:
    """One §11.2 result. Every sha is hex (R4.2)."""
    v = row["document_versions"]
    d = v["documents"]
    out = {
        "document_version_id": str(row["document_version_id"]),
        "source_title": Path(d["source_filename"]).stem,
        "source_type": d["family"],
        "declared_version": v["declared_version"],
        "effective_from": v["effective_from"],
        "effective_to": v["effective_to"],
        "chunk_id": str(row["id"]),
        "source_location": {"page_start": row["page_start"], "page_end": row["page_end"],
                            "section_path": row["section_path"]},
        "text": row["text"],
        "content_sha256": hex_sha(row["content_sha256"]),
    }
    if mode == "evaluation":
        out["source_sha256"] = hex_sha(d["source_sha256"])
    return out
