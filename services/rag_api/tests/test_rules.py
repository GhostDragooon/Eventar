"""Gate 3 versioned rule configs: shape, evidence, and portability (a second body is a second file; no code changes)."""

import json
from pathlib import Path

import pytest

from rag_api.forms import rules
from rag_api.forms.fill_docx import hours

CONFIGS = Path(rules.__file__).with_name("rules")
CORPUS = Path(__file__).resolve().parents[3] / "scratch-demo" / "rag-corpus"


def test_a_config_without_a_required_key_or_its_evidence_is_refused(tmp_path):
    bad = tmp_path / "bad.json"
    bad.write_text(json.dumps({"rules_version": "x", "body": "x", "valid_from": 1, "valid_to": 2, "daily_cap_hours": "8", "evidence": {}}))
    with pytest.raises(ValueError, match=r"evidence\.daily_cap_hours"):
        rules.load(bad)


def test_the_hkcp_config_carries_the_eight_hour_cap_and_stores_no_corpus_text():
    cfg = rules.load(CONFIGS / "hkcp_2026-2028_v1.json")
    assert cfg["daily_cap_hours"] == "8" and hours("09:00", "17:45", cfg["daily_cap_hours"]) == "8.00"
    assert all(set(e) - {"cap_token"} == {"source_filename", "source_sha256", "page", "start", "end", "span_sha256"} for e in cfg["evidence"].values())


@pytest.mark.corpus
@pytest.mark.parametrize("name", sorted(p.name for p in CONFIGS.glob("*.json")))
def test_every_evidence_span_matches_its_source_pdf(name):
    if not CORPUS.is_dir():
        pytest.skip("scratch-demo corpus absent")
    assert rules.check_evidence(rules.load(CONFIGS / name), CORPUS) == []


@pytest.mark.corpus
def test_evidence_that_no_longer_matches_is_reported(tmp_path):
    if not CORPUS.is_dir():
        pytest.skip("scratch-demo corpus absent")
    cfg = rules.load(CONFIGS / "hkcp_2026-2028_v1.json")
    cfg["evidence"]["daily_cap_hours"]["start"] += 1
    assert rules.check_evidence(cfg, CORPUS) == ["daily_cap_hours: span hash differs on page 3"]


def test_a_second_body_is_a_config_file_only_and_changes_the_outcome_with_no_code_change():
    hkcp, hkam = (rules.load(CONFIGS / n) for n in ("hkcp_2026-2028_v1.json", "hkam_2026-28_v1.json"))
    assert hkam["daily_cap_hours"] is None  # HKAM sets no daily cap; it leaves the maximum to each College
    assert [hours("09:00", "17:45", c["daily_cap_hours"]) for c in (hkcp, hkam)] == ["8.00", "8.75"]


def test_the_cap_must_be_a_positive_number_and_the_number_the_evidence_states(tmp_path):
    cfg = rules.load(CONFIGS / "hkcp_2026-2028_v1.json")
    for bad in ("-1", "0", "eight", 8):
        (tmp_path / "x.json").write_text(json.dumps({**cfg, "daily_cap_hours": bad}))
        with pytest.raises(ValueError, match="daily_cap_hours must be"):
            rules.load(tmp_path / "x.json")
    if CORPUS.is_dir():  # the span is on the real PDF: it says eight, so a cap of 12 is not what it states
        assert rules.check_evidence({**cfg, "daily_cap_hours": "12"}, CORPUS) == ["daily_cap_hours: the cap is not the number the evidence span states"]
