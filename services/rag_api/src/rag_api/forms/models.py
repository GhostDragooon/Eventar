"""Field map models for official-form fill (card B9-S2-C of docs/plans/2026-08-29-rag-execution-plan.md, R3.7).

A key with no default is required; a nullable key is present with the value null.
"""

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StrictBool, model_validator

Sha256 = Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]
FieldType = Literal["text", "date", "number", "checkbox", "signature"]
ReviewStatus = Literal["pending", "approved", "rejected"]

# Same strings, same order as the value_source check constraint in docs/plans/rag/B9-F1-A-schema-spec.sql.
VALUE_SOURCES = (
    "attendee_entered",
    "practitioner.full_name",
    "practitioner.first_name",
    "practitioner.last_name",
    "practitioner.salutation",
    "practitioner.email",
    "practitioner.phone",
    "profile.workplace",
    "profile.department",
    "licence.number",
    "licence.type",
    "licence.track",
    "licence.cycle_started_on",
    "event.title",
    "event.start_date",
    "event.end_date",
    "event.venue_name",
    "event.organiser_name",
    "attendance.check_in_date",
)
ValueSource = Literal[VALUE_SOURCES]  # type: ignore[valid-type]


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, allow_inf_nan=False)


class Rect(_Model):
    """PDF points, origin bottom-left."""

    x: float = Field(ge=0)
    y: float = Field(ge=0)
    w: float = Field(gt=0)
    h: float = Field(gt=0)


class Condition(_Model):
    field_key: str
    equals: str


class FieldSpec(_Model):
    field_key: str = Field(pattern=r"^[a-z0-9_]{1,64}$")
    pdf_field_name: str | None
    page: int = Field(ge=1)
    rect: Rect | None
    label_text: str = Field(pattern=r"\S")
    field_type: FieldType
    required: StrictBool
    condition: Condition | None
    value_source: ValueSource
    needs_citation: StrictBool = True

    @model_validator(mode="after")
    def consistent(self):
        if self.pdf_field_name is None and self.rect is None:
            raise ValueError(f"{self.field_key}: needs a pdf_field_name or a rect")
        if self.field_type == "signature" and self.value_source != "attendee_entered":
            raise ValueError(f"{self.field_key}: a signature field is attendee_entered")
        return self


class FieldMap(_Model):
    template_sha256: Sha256
    template_filename: str
    fill_method: Literal["acroform", "overlay"]
    page_count: int = Field(ge=1)
    extraction_tool_version: str
    value_registry_version: Literal["vr-1"]
    fields: list[FieldSpec] = Field(min_length=1)

    @model_validator(mode="after")
    def consistent(self):
        keys = [f.field_key for f in self.fields]
        if len(set(keys)) != len(keys):
            raise ValueError("field_key is not unique")
        names = [f.pdf_field_name for f in self.fields if f.pdf_field_name is not None]
        if len(set(names)) != len(names):
            raise ValueError("a pdf_field_name appears twice")
        needed = "pdf_field_name" if self.fill_method == "acroform" else "rect"
        for f in self.fields:
            if getattr(f, needed) is None:
                raise ValueError(f"{f.field_key}: a {self.fill_method} map needs {needed} on every field")
            if f.page > self.page_count:
                raise ValueError(f"{f.field_key}: page {f.page} is past page_count {self.page_count}")
            if f.condition and (f.condition.field_key == f.field_key or f.condition.field_key not in keys):
                raise ValueError(f"{f.field_key}: condition must name another field of this map")
        return self

    def _check_citations(self, citations) -> None:
        keys = {f.field_key for f in self.fields}
        for c in citations:
            if c.field_key not in keys:
                raise ValueError(f"citation names {c.field_key}, which is not a field of this map")


class GoldCitation(_Model):
    field_key: str
    source_sha256: Sha256
    quote: str = Field(min_length=1, max_length=240)


class GoldMap(FieldMap):
    body_short_name: str | None
    expected_citations: list[GoldCitation]
    reviewer: str | None
    review_status: ReviewStatus
    dataset_version: str

    @model_validator(mode="after")
    def citations_belong(self):
        self._check_citations(self.expected_citations)
        return self


class PredictedCitation(_Model):
    field_key: str
    source_sha256: Sha256
    quote: str = Field(min_length=1, max_length=240)
    review_status: ReviewStatus
    verbatim: StrictBool
    supports: StrictBool | None


class PredictedMap(FieldMap):
    citations: list[PredictedCitation]

    @model_validator(mode="after")
    def citations_belong(self):
        self._check_citations(self.citations)
        return self
