"""Builders that turn what existing components produce into the v1 contracts (`rag_api.schemas`). Offline and test use; the API
process does not import this module."""

from __future__ import annotations

import hashlib
import json

from rag_api import schemas as S
from rag_api.forms.fill_docx import integrity
from rag_api.parsers.route import ROUTING_POLICY_VERSION, TABLES_POLICY_VERSION
from rag_api.retrievers.fusion import K
from rag_api.verify.checks import VERIFIER_VERSION
from rag_api.versions import CHUNK_VERSION, GATE_VERSION, PARSER_POLICY_VERSION

RESERVED = {"organiser_only", "organiser_ticks"}
sha = lambda b: hashlib.sha256(b).hexdigest()
canon = lambda x: json.dumps(x, sort_keys=True, ensure_ascii=False).encode()


def packet_from_retrieve(query: str, response: dict, transformation: S.Transformation | None = None) -> S.RetrievalPacket:
    """`response` is a /retrieve body in evaluation mode (it carries the ranks of every leg)."""
    ranked = lambda ranks: [S.RankedChunk(chunk_id=c, rank=r) for c, r in sorted(ranks.items(), key=lambda kv: kv[1])]
    v = response["pipeline_versions"]
    dense = response["vector_ranks"]
    anchors = [S.SourceAnchor(
        chunk_id=r["chunk_id"], document_version_id=r["document_version_id"], source_sha256=r["source_sha256"], source_title=r["source_title"],
        declared_version=r["declared_version"], page_start=r["source_location"]["page_start"], page_end=r["source_location"]["page_end"],
        section_path=r["source_location"]["section_path"], text=r["text"], content_sha256=r["content_sha256"]) for r in response["results"]]
    return S.RetrievalPacket(
        query_id=response["query_id"], query=query,
        transformation=transformation or S.Transformation(rules_version=None, original=query, transformed=query, applied=[]),
        lexical=ranked(response["lexical_ranks"]),
        dense=S.Dense(embedding_index=v["embedding_index"], embedding_version=None, hits=ranked(dense)),
        fusion=S.Fusion(method="rrf" if v["embedding_index"] else "none", k=K if v["embedding_index"] else None, hits=ranked(response["fused_ranks"])),
        reranking=S.Reranking(model=v["reranker"], hits=[]), anchors=anchors, model_versions=S.ModelVersions(**v),
        gate=S.GateStatus(status=response["status"], reasons=response["gate_reason_codes"]))


def submission_audit(master: bytes, filled: bytes, contract: dict, dossier: dict, report: dict, *, dossier_kind: str, doc_sha256: dict[str, str],
                     verified: frozenset[str] = frozenset(), llm: S.LlmRun | None = None, rendered_pdf: bytes | None = None) -> S.SubmissionAudit:
    """`report` is fill()'s report. `doc_sha256` maps a dossier span's `doc` to the SHA-256 of that source. A filled field is VERIFIED
    only when its id is in `verified` (the independent source check); otherwise it stays REVIEW_REQUIRED."""
    by_id = {f["id"]: f for f in contract["fields"]}
    fields, abstentions = [], []
    for x in report["filled"]:
        src = x["source"]
        span = src["inputs"][0] if "inputs" in src else src  # a rule-derived value rests on its first dossier input
        fields.append(S.ResolvedField(
            form_field_id=x["field"], value=x["value"], status="VERIFIED" if x["field"] in verified else "REVIEW_REQUIRED",
            source_document_sha256=doc_sha256[span["doc"]], rule_reference=src.get("rule_clause"),
            span=S.SourceSpan(location=span["loc"], quote_start=span["quote_start"], quote_end=span["quote_end"])))
    for x in report["flags"]:
        if x["reason"] in RESERVED:
            abstentions.append(S.Abstention(form_field_id=x["field"], reason=x["reason"], reserved=True))
        else:
            # every flag reason except a blank dossier value is ambiguous: the value or its place cannot be trusted
            status = "ABSTAINED_MISSING" if x["reason"] == "dossier_value_missing" else "ABSTAINED_AMBIGUOUS"
            fields.append(S.ResolvedField(form_field_id=x["field"], value=None, status=status, source_document_sha256=None, span=None,
                                          rule_reference=by_id[x["field"]]["provenance"].get("rule_clause")))
    return S.SubmissionAudit(
        dossier_kind=dossier_kind,
        input_hashes={"master": sha(master), "contract": sha(canon(contract)), "dossier": sha(canon(dossier))},
        output_hashes={"docx": sha(filled), **({"pdf": sha(rendered_pdf)} if rendered_pdf else {})},
        fields=fields, abstentions=abstentions, ooxml=S.OoxmlIntegrity(**integrity(master, filled, contract)),
        component_versions={"parser_policy": PARSER_POLICY_VERSION, "routing_policy": ROUTING_POLICY_VERSION, "tables_policy": TABLES_POLICY_VERSION,
                            "chunker": CHUNK_VERSION, "gate": GATE_VERSION, "verifier": VERIFIER_VERSION, "schemas": S.SCHEMA_VERSION},
        llm=llm, unresolved=[f.form_field_id for f in fields if f.status != "VERIFIED"] + [a.form_field_id for a in abstentions if not a.reserved])
