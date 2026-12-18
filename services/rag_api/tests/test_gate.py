"""B9-S3-D gate: one test per gate code, step order, the verbatim check."""

import hashlib
import uuid

import pytest

from rag_api import gate
from rag_api.gate import GateFail

ORG = str(uuid.uuid4())
OTHER = str(uuid.uuid4())
TEXT = "(a) Journal reading earns 5 points per year."


def cand(rank=0.5, review="approved", lifecycle="draft", scope="global_authority", owner=None, cid=None):
    return {"chunk_id": cid or str(uuid.uuid4()), "document_version_id": str(uuid.uuid4()), "rank": rank,
            "review_status": review, "lifecycle_status": lifecycle, "scope_type": scope, "owner_organisation_id": owner}


def row(cid, text=TEXT, page=2, declared="2026", review="approved", lifecycle="draft", ocr="not_required",
        sha=None, start=10):
    return {"id": cid, "text": text, "content_sha256": "\\x" + (sha or hashlib.sha256(text.encode()).hexdigest()),
            "character_start": start, "character_end": start + len(text), "page_start": page, "page_end": page,
            "section_path": ["2. Requirements"], "document_version_id": str(uuid.uuid4()), "chunk_set_id": "set-1",
            "document_versions": {"active_chunk_set_id": "set-1", "declared_version": declared, "effective_from": None, "effective_to": None,
                                  "review_status": review, "lifecycle_status": lifecycle, "ocr_status": ocr,
                                  "documents": {"source_filename": "dir/HKCP_Guide.pdf", "family": "body_rule_source",
                                                "source_sha256": "\\x" + "ab" * 32}}}


def code(fn, *args):
    with pytest.raises(GateFail) as exc:
        fn(*args)
    return exc.value.code


def results(rows, candidates=None):
    return gate.check_results([r["id"] for r in rows], rows, candidates or [cand()])


# Step 3 and 4.
def test_scope_unresolved():
    assert code(gate.check_scope, None) == "SCOPE_UNRESOLVED"
    gate.check_scope(ORG)


def test_no_active_index():
    assert code(gate.check_active_index, []) == "NO_ACTIVE_INDEX"
    gate.check_active_index([{"id": "v"}])


# Step 5.
def test_cross_org_candidate_beats_eligible_ones():
    good = cand()
    assert code(gate.check_candidates, [good, cand(scope="organisation_private", owner=OTHER)], ORG) == \
        "CROSS_ORG_CANDIDATE"
    assert gate.check_candidates([good, mine := cand(scope="organisation_private", owner=ORG)], ORG) == [good, mine]


def test_ineligible_candidates_are_dropped():
    good = cand()
    kept = gate.check_candidates([cand(review="pending"), good, cand(lifecycle="withdrawn")], ORG)
    assert kept == [good]


def test_zero_candidates_is_no_eligible_source_never_superseded_only():
    assert code(gate.check_candidates, [], ORG) == "NO_ELIGIBLE_SOURCE"


def test_only_unapproved_is_no_eligible_source():
    assert code(gate.check_candidates, [cand(review="pending")], ORG) == "NO_ELIGIBLE_SOURCE"


def test_superseded_only():
    assert code(gate.check_candidates, [cand(lifecycle="superseded"), cand(lifecycle="superseded")], ORG) == \
        "SUPERSEDED_ONLY"
    # One dropped candidate that is not approved-and-superseded turns it into NO_ELIGIBLE_SOURCE.
    assert code(gate.check_candidates, [cand(lifecycle="superseded"), cand(lifecycle="archived")], ORG) == \
        "NO_ELIGIBLE_SOURCE"


def test_pick_orders_by_rank_then_candidate_order_and_caps_by_mode():
    a, b = sorted([str(uuid.uuid4()), str(uuid.uuid4())])
    cs = [cand(rank=0.1, cid=b), cand(rank=0.1, cid=a), cand(rank=0.9)] + [cand(rank=0.01) for _ in range(110)]
    assert gate.pick(cs, "production")[:3] == [cs[2]["chunk_id"], b, a]  # equal ranks keep the candidates' order, not the random id
    assert len(gate.pick(cs, "production")) == 5 and len(gate.pick(cs, "evaluation")) == 100


# Steps 6 to 9.
def test_pass_returns_rows_in_pick_order():
    r1, r2 = row(str(uuid.uuid4())), row(str(uuid.uuid4()))
    assert gate.check_results([r2["id"], r1["id"]], [r1, r2], [cand()]) == [r2, r1]


def test_missing_source_location():
    assert code(results, [row("c1", page=None)]) == "MISSING_SOURCE_LOCATION"


def test_evidence_requirement_unmet():
    assert code(results, [row("c1", declared="  ")]) == "EVIDENCE_REQUIREMENT_UNMET"


def test_low_confidence():
    assert code(results, [row("c1")], [cand(rank=0.0)]) == "LOW_CONFIDENCE"


def test_unapproved_source_on_the_second_read():
    assert code(results, [row("c1", review="changes_required")]) == "UNAPPROVED_SOURCE"
    assert code(results, [row("c1", lifecycle="withdrawn")]) == "UNAPPROVED_SOURCE"


def test_chunk_outside_the_active_set_is_unapproved_source():
    r = row("c1")
    r["document_versions"]["active_chunk_set_id"] = "set-2"  # re-ingested after the search
    assert code(results, [r]) == "UNAPPROVED_SOURCE"


def test_a_row_the_second_read_lost_is_unapproved_source():
    r = row("c1")
    assert code(gate.check_results, ["c1", "c2"], [r], [cand()]) == "UNAPPROVED_SOURCE"


@pytest.mark.parametrize("ocr", ["suspected", "required"])
def test_ocr_required(ocr):
    assert code(results, [row("c1", ocr=ocr)]) == "OCR_REQUIRED"


def test_one_character_change_is_evidence_text_mismatch():
    r = row("c1")
    r["text"] = r["text"][:-1] + "!"  # same length, different sha
    assert code(results, [r]) == "EVIDENCE_TEXT_MISMATCH"


def test_offsets_that_disagree_with_the_text_length_are_a_mismatch():
    r = row("c1")
    r["character_end"] += 1
    assert code(results, [r]) == "EVIDENCE_TEXT_MISMATCH"


def test_step_order_stops_at_the_first_failure():
    # A row failing steps 6, 7, 9.1, 9.2 and 9.3 at once, with no positive rank (8): step 6 wins.
    bad = row("c1", page=None, declared="", review="pending", ocr="required", sha="00" * 32)
    low = [cand(rank=0.0)]
    assert code(results, [bad], low) == "MISSING_SOURCE_LOCATION"
    bad["page_start"] = 1
    assert code(results, [bad], low) == "EVIDENCE_REQUIREMENT_UNMET"
    bad["document_versions"]["declared_version"] = "2026"
    assert code(results, [bad], low) == "LOW_CONFIDENCE"
    assert code(results, [bad]) == "UNAPPROVED_SOURCE"
    bad["document_versions"]["review_status"] = "approved"
    assert code(results, [bad]) == "OCR_REQUIRED"
    bad["document_versions"]["ocr_status"] = "completed"
    assert code(results, [bad]) == "EVIDENCE_TEXT_MISMATCH"


def test_result_shape_hex_shas_and_evaluation_extra():
    r = row("c1")
    out = gate.result(r, "production")
    assert out["source_title"] == "HKCP_Guide" and out["source_type"] == "body_rule_source"
    assert out["content_sha256"] == hashlib.sha256(TEXT.encode()).hexdigest()
    assert out["source_location"] == {"page_start": 2, "page_end": 2, "section_path": ["2. Requirements"]}
    assert "source_sha256" not in out
    assert gate.result(r, "evaluation")["source_sha256"] == "ab" * 32


def test_gate_decides_on_production_depth_and_drops_bad_deeper_rows():
    # P3 review fix: evaluation returns up to 100 rows, but must gate exactly as production (first 5).
    rows = [row(str(uuid.uuid4())) for _ in range(7)]
    rows[5] = row(rows[5]["id"], page=None)  # 6th row: no source location
    ids = [r["id"] for r in rows]
    assert gate.check_results(ids, rows, [cand()]) == rows[:5] + rows[6:]
    rows[2] = row(rows[2]["id"], page=None)  # inside the production depth: the case fails
    assert code(gate.check_results, ids, rows, [cand()]) == "MISSING_SOURCE_LOCATION"
