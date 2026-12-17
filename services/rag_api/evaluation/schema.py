import hashlib
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, StrictBool, model_validator

Sha256 = Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]
Partition = Literal["development", "frozen_validation", "security", "regression"]
Stratum = Literal[
    "unanswerable", "table_lookup", "multi_section", "zh_hant", "superseded", "exact_value", "narrative"
]
GateStatus = Literal["pass", "fail"]
PREFIX = {"development": "dev", "frozen_validation": "frz", "security": "sec", "regression": "reg"}


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ExpectedSource(_Model):
    source_sha256: Sha256


def quote_hash(quote: str) -> str:
    return hashlib.sha256(" ".join(quote.split()).encode()).hexdigest()


class ExpectedPassage(_Model):
    """The repo is public, so a tracked case carries `quote_sha256` and where the quote sits (`page`, `quote_start`/`quote_end` in the
    whitespace-normalised text of the source) and no `quote`. The words live in the git-ignored evaluation/cases-private/ and are put back
    on load; code that needs them calls `words()`."""

    source_sha256: Sha256
    quote: str | None = Field(default=None, min_length=20, max_length=400)
    quote_sha256: Sha256 | None = None
    page: int | None = Field(default=None, ge=1)
    quote_start: int | None = Field(default=None, ge=0)
    quote_end: int | None = Field(default=None, ge=1)

    @model_validator(mode="after")
    def long_enough_normalised(self):
        if self.quote is None:
            if self.quote_sha256 is None:
                raise ValueError("a passage needs a quote or a quote_sha256")
            return self
        # Matching normalises whitespace, so padding must not count: "e" plus spaces would match almost any chunk.
        if len(" ".join(self.quote.split())) < 20:
            raise ValueError("quote is under 20 characters after whitespace is normalised")
        if self.quote_sha256 not in (None, quote_hash(self.quote)):
            raise ValueError("quote does not match its quote_sha256")
        return self

    def words(self) -> str:
        if self.quote is None:
            raise ValueError(f"quote {self.quote_sha256[:12]} is not restored: put the private case files in evaluation/cases-private/")
        return self.quote


class Case(_Model):
    case_id: str = Field(pattern=r"^(dev|frz|sec|reg)-[0-9]{4}$")
    question: str = Field(pattern=r"\S")
    use_case: Literal["rule_lookup", "source_location", "version_comparison", "pack_authoring_support"]
    expected_query_class: Literal["exact_value", "requirement", "checklist", "comparison", "superseded"]
    answerability: Literal["answerable", "unanswerable"]
    strata: list[Stratum]
    expected_sources: list[ExpectedSource]
    expected_passages: list[ExpectedPassage]
    dataset_partition: Partition
    dataset_version: str
    reviewer: str | None
    review_status: Literal["pending", "approved", "rejected"]
    unanswerable_basis: list[str] | None = None

    @model_validator(mode="after")
    def consistent(self):
        if not self.case_id.startswith(PREFIX[self.dataset_partition]):
            raise ValueError("case_id prefix does not match dataset_partition")
        marked = "unanswerable" in self.strata
        if self.answerability == "answerable":
            if not self.expected_sources or not self.expected_passages:
                raise ValueError("answerable case needs an expected source and an expected passage")
            if marked:
                raise ValueError("answerable case carries the unanswerable stratum")
            if "unanswerable_basis" in self.model_fields_set:
                raise ValueError("unanswerable_basis is allowed only on an unanswerable case")
        else:
            if not marked:
                raise ValueError("unanswerable case lacks the unanswerable stratum")
            if self.expected_sources or self.expected_passages:
                raise ValueError("unanswerable case has expected sources or passages")
            if len({t.strip() for t in self.unanswerable_basis or [] if t.strip()}) < 3:
                raise ValueError("unanswerable_basis needs 3 or more distinct, non-blank search terms")
        sources = {s.source_sha256 for s in self.expected_sources}
        if any(p.source_sha256 not in sources for p in self.expected_passages):
            raise ValueError("expected passage source is not in expected_sources")
        return self


class Result(_Model):
    chunk_id: str
    source_sha256: Sha256
    text: str
    source_location: dict[str, Any]
    content_sha256: str


class Trace(_Model):
    case_id: str
    gate_status: GateStatus
    gate_reason_codes: list[str]
    results: list[Result] = Field(max_length=100)  # the fused pool, rag_api.retrievers.fusion.KEEP
    stored_text_matches: list[StrictBool]

    @model_validator(mode="after")
    def consistent(self):
        if len(self.stored_text_matches) != len(self.results):
            raise ValueError("stored_text_matches and results differ in length")
        if (self.gate_status == "pass") != bool(self.results):
            raise ValueError("a pass trace needs a result; a fail trace has none")
        return self


class CaseOutcome(_Model):
    case_id: str
    gate_status: GateStatus
    passage_recall_at_10: float | None
    reciprocal_rank_at_10: float | None
    gate_reason_codes: list[str] = []


class Report(_Model):
    dataset_version: str
    partition: Partition
    pipeline_versions: dict[str, str]
    case_count: int
    rejected_case_count: int
    cases_per_stratum: dict[str, int]
    metrics: dict[str, float | None | dict[str, float | None]]
    blocking_failures: list[str]
    per_stratum: dict[str, float | None] = {}
    per_case: list[CaseOutcome]
    per_stratum_counts: dict[str, list[float] | None] = {}
    counts: dict[str, list[float] | None | dict[str, list[float] | None]] = {}
