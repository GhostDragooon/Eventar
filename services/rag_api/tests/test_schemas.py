"""Contracts v1: the models are strict, and the existing components can hand their output over through them."""

import json
import pathlib

import pytest
from pydantic import ValidationError
from test_fill_docx import CONTRACT, DOSSIER, SPAN, master
from test_retrieve_hybrid import (  # noqa: F401 - fixtures
    AUTH,
    C2,
    CHUNKS,
    INDEX,
    REQ,
    as_role,
    chunk,
    client,
    embedder,
    fake,
    hybrid,
)

from rag_api import exchange
from rag_api import schemas as S
from rag_api.forms.fill_docx import fill

SHA = "ab" * 32
FIELD = {"form_field_id": "A1", "value": "x", "status": "VERIFIED", "source_document_sha256": SHA, "rule_reference": None,
         "span": {"location": "p2", "quote_start": 0, "quote_end": 3}}
ABSTAIN = {**FIELD, "value": None, "status": "ABSTAINED_MISSING", "source_document_sha256": None, "span": None}


@pytest.mark.parametrize("bad", [
    {**FIELD, "extra": 1},                                       # unknown key
    {**FIELD, "form_field_id": 7},                               # strict: no coercion
    {**FIELD, "span": None},                                     # a value needs its span
    {**FIELD, "source_document_sha256": "xyz"},                  # not a SHA-256
    {**FIELD, "status": "APPROVED"},                             # not an evidence status
    {**ABSTAIN, "value": "x"},                                   # an abstention holds no value
    {**ABSTAIN, "span": FIELD["span"]},                          # nor evidence
    {**FIELD, "span": {"location": "p2", "quote_start": 5, "quote_end": 5}},
])
def test_resolved_field_refuses_what_its_status_does_not_support(bad):
    with pytest.raises(ValidationError):
        S.ResolvedField(**bad)
    S.ResolvedField(**FIELD), S.ResolvedField(**ABSTAIN)


def post(**body):
    return client.post("/retrieve", json={**REQ, "response_mode": "evaluation", **body}, headers=AUTH)


def test_a_hybrid_retrieval_response_becomes_a_packet_and_survives_json(as_role, fake, embedder):  # noqa: F811
    embedder()
    fake(hybrid(**{CHUNKS: [(200, [chunk(), chunk(C2)])]}))
    r = post().json()
    pk = exchange.packet_from_retrieve("journal reading", r)
    assert pk.gate.status == "pass" and pk.fusion.method == "rrf" and pk.fusion.k == 60
    assert [h.chunk_id for h in pk.lexical] == list(r["lexical_ranks"]) and [h.rank for h in pk.dense.hits] == [1, 2]
    assert pk.anchors[0].page_start == 2 and pk.anchors[0].source_sha256 == "cd" * 32 and pk.anchors[0].text == r["results"][0]["text"]
    assert pk.dense.embedding_version == "mock/hash-1024@1" and pk.model_versions.model_dump() == r["pipeline_versions"] and pk.transformation.applied == []
    assert S.RetrievalPacket.model_validate_json(pk.model_dump_json()) == pk


def test_lexical_only_and_failed_gate_responses_also_become_packets(as_role, fake):  # noqa: F811
    fake({"POST /rest/v1/rpc/rag_resolve_embedding_index": [(200, [])], INDEX: [(200, [])],
          "POST /rest/v1/rpc/rag_record_retrieval_trace": [(200, "q")]})
    failed = post().json()
    pk = exchange.packet_from_retrieve("q", failed)
    assert pk.gate.status == "fail" and pk.gate.reasons == ["NO_ACTIVE_INDEX"] and pk.anchors == [] and pk.fusion.method == "none"
    ok = {**failed, "status": "pass", "gate_reason_codes": []}
    with pytest.raises(ValidationError):  # a pass without anchors is refused
        exchange.packet_from_retrieve("q", ok)


def audit(dossier=None, verified=frozenset(), **kw):
    d = dossier or DOSSIER
    out, rep = fill(master(), CONTRACT, d, "8")
    return exchange.submission_audit(master(), out, CONTRACT, d, rep, dossier_kind="synthetic_test", doc_sha256={SPAN["doc"]: SHA},
                                     verified=verified, **kw), rep


def test_a_fill_becomes_a_submission_audit_with_every_field_accounted_for():
    a, _ = audit(verified=frozenset({"T1", "TEL"}))
    status = {f.form_field_id: f.status for f in a.fields}
    assert status == {"T1": "VERIFIED", "L1": "REVIEW_REQUIRED", "TEL": "VERIFIED", "MODE": "REVIEW_REQUIRED", "N1": "REVIEW_REQUIRED", "N2": "REVIEW_REQUIRED"}
    assert {(x.form_field_id, x.reserved) for x in a.abstentions} == {("TK", True), ("SIG", True)}
    assert sorted(a.unresolved) == ["L1", "MODE", "N1", "N2"] and a.ooxml.changed_only_in_fields and a.ooxml.parts_identical
    assert a.dossier_kind == "synthetic_test" and a.llm is None and a.component_versions["verifier"] == "verifier-v1"
    assert S.SubmissionAudit.model_validate_json(a.model_dump_json()) == a
    assert audit(verified=frozenset({"T1", "TEL"}))[0] == a  # same inputs, same audit


def test_blank_fields_become_abstentions_by_reason_and_an_llm_run_is_recorded():
    d = {k: v for k, v in DOSSIER.items() if k not in ("title", "mode")}
    d["tel"] = {"value": "123", "span": None}
    run = S.LlmRun(model="local-test", digest="sha256:00", temperature=0.0, seed=1, cached_responses=3)
    a, _ = audit(d, llm=run)
    status = {f.form_field_id: f.status for f in a.fields}
    assert status["T1"] == "ABSTAINED_MISSING" and status["TEL"] == "ABSTAINED_AMBIGUOUS" and status["MODE"] == "ABSTAINED_MISSING"
    assert a.llm == run and "T1" in a.unresolved


def test_an_audit_that_hides_or_double_counts_a_field_is_refused():
    a, _ = audit()
    with pytest.raises(ValidationError):
        S.SubmissionAudit(**{**a.model_dump(), "unresolved": []})
    with pytest.raises(ValidationError):
        S.SubmissionAudit(**{**a.model_dump(), "abstentions": a.model_dump()["abstentions"] + [{"form_field_id": "T1", "reason": "x", "reserved": False}]})


REAL = pathlib.Path(__file__).resolve().parents[3] / "scratch-demo"


@pytest.mark.corpus
def test_the_real_form_fill_with_the_test_dossier_validates_as_an_audit():
    form, contract_file, dossier_file = REAL / "rag-corpus/HKCP_CME_Application_Form.docx", REAL / "rag-eval-v1/contract_hkcp_v1.json", REAL / "rag-eval-v1/dossier_test_v1.json"
    if not (form.is_file() and contract_file.is_file() and dossier_file.is_file()):
        pytest.skip("scratch-demo files absent")
    contract, dossier = json.loads(contract_file.read_text("utf-8")), json.loads(dossier_file.read_text("utf-8"))
    dossier.pop("_test_data")
    out, rep = fill(form.read_bytes(), contract, dossier, "8")
    docs = {v["span"]["doc"] for v in dossier.values() if v.get("span")}
    a = exchange.submission_audit(form.read_bytes(), out, contract, dossier, rep, dossier_kind="synthetic_test", doc_sha256={d: SHA for d in docs})
    assert len(a.fields) + len(a.abstentions) == 50 and a.ooxml.changed_only_in_fields and a.ooxml.parts_identical
    assert {f.form_field_id for f in a.fields if f.rule_reference} >= {"B14", "B24"}
