"""Component contracts v1 (frozen 2026-12): what retrieval, field resolution and the submission audit hand to each other.
Strict: unknown keys, wrong types and an evidence status that does not match its evidence are errors, never coerced.
Institution independent: nothing here names an accreditor. Models only; `rag_api.exchange` builds them from component output."""

from __future__ import annotations

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

SCHEMA_VERSION = "contracts-v1"
Sha256 = Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]
EvidenceStatus = Literal["VERIFIED", "REVIEW_REQUIRED", "ABSTAINED_AMBIGUOUS", "ABSTAINED_MISSING"]  # evidence, not accreditation


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, allow_inf_nan=False)


# --- RetrievalPacket -------------------------------------------------------------------------------------------------

class Transformation(Strict):
    rules_version: str | None  # None: no transformation ran, `transformed` is `original`
    original: str
    transformed: str
    applied: list[str]


class RankedChunk(Strict):
    chunk_id: str
    rank: int = Field(ge=1)  # 1-based position in its list


class Dense(Strict):
    embedding_index: str | None  # None: lexical-only path, no dense results
    embedding_version: str | None  # the embedder and its revision, e.g. "mock/hash-1024@1"
    hits: list[RankedChunk]


class Fusion(Strict):
    method: Literal["rrf", "none"]
    k: int | None
    hits: list[RankedChunk]


class Reranking(Strict):
    model: str | None  # None: not run
    hits: list[RankedChunk]


class SourceAnchor(Strict):
    """Where a returned passage lives in its source. `text` is the stored chunk text; `content_sha256` is the hash of that text."""

    chunk_id: str
    document_version_id: str
    source_sha256: Sha256
    source_title: str
    declared_version: str | None
    page_start: int = Field(ge=1)
    page_end: int = Field(ge=1)
    section_path: list[str] | None
    text: str
    content_sha256: Sha256


class ModelVersions(Strict):
    """The pipeline versions a retrieval ran with (the keys of `pipeline_versions` in a /retrieve response)."""

    parser_policy: str
    chunker: str
    embedding_index: str | None
    embedding_version: str | None
    retriever: str
    reranker: str | None
    gate: str


class GateStatus(Strict):
    status: Literal["pass", "fail"]
    reasons: list[str]


class RetrievalPacket(Strict):
    query_id: str
    query: str
    transformation: Transformation
    lexical: list[RankedChunk]
    dense: Dense
    fusion: Fusion
    reranking: Reranking
    anchors: list[SourceAnchor]
    model_versions: ModelVersions
    gate: GateStatus

    @model_validator(mode="after")
    def _anchors_follow_the_gate(self):
        if (self.gate.status == "pass") != bool(self.anchors):
            raise ValueError("a passing gate returns anchors; a failing gate returns none")
        if self.gate.status == "fail" and not self.gate.reasons:
            raise ValueError("a failing gate names its reason")
        return self


# --- ResolvedField ---------------------------------------------------------------------------------------------------

class SourceSpan(Strict):
    """An exact stretch of a source: characters [quote_start, quote_end) of the text at `location`."""

    location: str  # page or section label, as the source carries it
    quote_start: int = Field(ge=0)
    quote_end: int = Field(gt=0)

    @model_validator(mode="after")
    def _ordered(self):
        if self.quote_end <= self.quote_start:
            raise ValueError("quote_end must be after quote_start")
        return self


class ResolvedField(Strict):
    form_field_id: str
    value: str | None
    status: EvidenceStatus
    source_document_sha256: Sha256 | None
    span: SourceSpan | None
    rule_reference: str | None  # the rule clause a rule-derived value applies; None for a value copied from a source

    @model_validator(mode="after")
    def _status_matches_evidence(self):
        proven = self.status in ("VERIFIED", "REVIEW_REQUIRED")
        if proven != (self.value is not None):
            raise ValueError("a value goes with VERIFIED or REVIEW_REQUIRED, and only with those")
        if proven and (self.span is None or self.source_document_sha256 is None):
            raise ValueError("a value needs its source document hash and exact span")
        if not proven and (self.span is not None or self.source_document_sha256 is not None):
            raise ValueError("an abstention carries no evidence")
        return self


# --- SubmissionAudit -------------------------------------------------------------------------------------------------

class Abstention(Strict):
    form_field_id: str
    reason: str
    reserved: bool  # organiser-controlled field, never filled by the engine


class OoxmlIntegrity(Strict):
    parts_identical: bool  # every zip entry except the filled part is byte for byte the master's
    part_names_identical: bool
    changed_only_in_fields: bool  # in the filled part, only contracted field nodes differ from the master


class LlmRun(Strict):
    model: str
    digest: str
    temperature: float
    seed: int
    cached_responses: int = Field(ge=0)


class SubmissionAudit(Strict):
    schema_version: Literal["contracts-v1"] = SCHEMA_VERSION
    dossier_kind: Literal["real", "synthetic_test"]  # a synthetic dossier is never presented as a submission
    input_hashes: dict[str, Sha256]  # master, contract, dossier
    output_hashes: dict[str, Sha256]  # filled DOCX, and the rendered PDF when there is one
    fields: list[ResolvedField]
    abstentions: list[Abstention]
    ooxml: OoxmlIntegrity
    component_versions: dict[str, str]
    llm: LlmRun | None  # None: no model took part
    unresolved: list[str]  # field ids an organiser must still decide

    @model_validator(mode="after")
    def _every_field_is_accounted_for(self):
        ids = [f.form_field_id for f in self.fields] + [a.form_field_id for a in self.abstentions]
        if len(ids) != len(set(ids)):
            raise ValueError("a field is either resolved or abstained, once")
        open_ = {f.form_field_id for f in self.fields if f.status != "VERIFIED"} | {a.form_field_id for a in self.abstentions if not a.reserved}
        if set(self.unresolved) != open_:
            raise ValueError("unresolved must list exactly the fields that are not VERIFIED and not reserved")
        return self
