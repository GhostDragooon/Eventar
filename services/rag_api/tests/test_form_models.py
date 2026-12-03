import re
from copy import deepcopy
from pathlib import Path

import pytest
from pydantic import ValidationError

from rag_api.forms.models import (
    VALUE_SOURCES,
    Condition,
    FieldMap,
    FieldSpec,
    GoldCitation,
    GoldMap,
    PredictedCitation,
    PredictedMap,
    Rect,
)

SHA = "a" * 64
SPEC = Path(__file__).resolve().parents[3] / "docs" / "plans" / "rag" / "B9-F1-A-schema-spec.sql"


def fld(key, **over):
    data = {
        "field_key": key,
        "pdf_field_name": key.upper(),
        "page": 1,
        "rect": None,
        "label_text": key,
        "field_type": "text",
        "required": True,
        "condition": None,
        "value_source": "attendee_entered",
    }
    data.update(over)
    return data


def base(fields, **over):
    data = {
        "template_sha256": SHA,
        "template_filename": "form.pdf",
        "fill_method": "acroform",
        "page_count": 1,
        "extraction_tool_version": "tool-1",
        "value_registry_version": "vr-1",
        "fields": fields,
    }
    data.update(over)
    return data


def gold(fields=None, **over):
    data = base(fields or [fld("a"), fld("b")])
    data.update(
        body_short_name=None,
        expected_citations=[],
        reviewer=None,
        review_status="pending",
        dataset_version="v1",
    )
    data.update(over)
    return data


def predicted(fields=None, **over):
    data = base(fields or [fld("a"), fld("b")])
    data.update(citations=[])
    data.update(over)
    return data


def pcite(key="a", **over):
    data = {"field_key": key, "source_sha256": SHA, "quote": "q", "review_status": "approved", "verbatim": True, "supports": True}
    data.update(over)
    return data


def test_valid_maps_parse():
    assert GoldMap.model_validate(gold()).fields[0].needs_citation is True
    assert PredictedMap.model_validate(predicted(citations=[pcite()])).citations[0].supports is True


def test_value_sources_match_the_spec_sql():
    check = re.search(r"value_source\s+text not null check \(value_source in \((.*?)\)\)", SPEC.read_text(), re.S)
    assert check, "value_source check constraint not found in the spec"
    quoted = tuple(re.findall(r"'([^']+)'", check.group(1)))
    assert len(quoted) == 19
    assert VALUE_SOURCES == quoted


@pytest.mark.parametrize(
    "model, data",
    [
        (Rect, {"x": 0, "y": 0, "w": 1, "h": 1}),
        (Condition, {"field_key": "a", "equals": "x"}),
        (FieldSpec, fld("a")),
        (FieldMap, base([fld("a")])),
        (GoldCitation, {"field_key": "a", "source_sha256": SHA, "quote": "q"}),
        (PredictedCitation, pcite()),
        (GoldMap, gold()),
        (PredictedMap, predicted()),
    ],
)
def test_every_model_rejects_an_unknown_key(model, data):
    model.model_validate(data)
    with pytest.raises(ValidationError):
        model.model_validate({**data, "surprise": 1})


@pytest.mark.parametrize("key", ["condition", "rect", "pdf_field_name", "required"])
def test_a_nullable_key_must_be_present(key):
    data = fld("a")
    del data[key]
    with pytest.raises(ValidationError):
        FieldSpec.model_validate(data)


@pytest.mark.parametrize("key", ["body_short_name", "reviewer", "expected_citations", "dataset_version"])
def test_gold_keys_are_required(key):
    data = gold()
    del data[key]
    with pytest.raises(ValidationError):
        GoldMap.model_validate(data)


@pytest.mark.parametrize("key", ["", "A", "a-b", "a b", "x" * 65])
def test_field_key_pattern(key):
    with pytest.raises(ValidationError):
        FieldSpec.model_validate(fld(key))


def test_field_key_at_the_limit():
    FieldSpec.model_validate(fld("x" * 64))


@pytest.mark.parametrize(
    "over",
    [
        {"pdf_field_name": None, "rect": None},
        {"page": 0},
        {"label_text": "  "},
        {"field_type": "radio"},
        {"value_source": "event.price"},
        {"rect": {"x": -1, "y": 0, "w": 1, "h": 1}},
        {"rect": {"x": 0, "y": -1, "w": 1, "h": 1}},
        {"rect": {"x": 0, "y": 0, "w": 0, "h": 1}},
        {"rect": {"x": 0, "y": 0, "w": 1, "h": 0}},
        {"field_type": "signature", "value_source": "practitioner.full_name"},
        {"required": "yes"},
    ],
)
def test_field_spec_rejects(over):
    with pytest.raises(ValidationError):
        FieldSpec.model_validate(fld("a", **over))


def test_signature_is_attendee_entered():
    FieldSpec.model_validate(fld("a", field_type="signature"))


def test_a_rect_alone_locates_a_field():
    FieldSpec.model_validate(fld("a", pdf_field_name=None, rect={"x": 0, "y": 0, "w": 1, "h": 1}))


OVERLAY_RECT = {"x": 0, "y": 0, "w": 1, "h": 1}


@pytest.mark.parametrize(
    "data",
    [
        base([]),
        base([fld("a"), fld("a", pdf_field_name="OTHER")]),
        base([fld("a", pdf_field_name="SAME"), fld("b", pdf_field_name="SAME")]),
        base([fld("a", pdf_field_name=None, rect=OVERLAY_RECT)]),
        base([fld("a", pdf_field_name=None, rect=OVERLAY_RECT)], fill_method="acroform"),
        base([fld("a")], fill_method="overlay"),
        base([fld("a", page=2)]),
        base([fld("a"), fld("b", condition={"field_key": "missing", "equals": "x"})]),
        base([fld("a", condition={"field_key": "a", "equals": "x"})]),
        base([fld("a")], template_sha256="A" * 64),
        base([fld("a")], template_sha256="a" * 63),
        base([fld("a")], value_registry_version="vr-2"),
        base([fld("a")], fill_method="stamp"),
        base([fld("a")], page_count=0),
    ],
)
def test_field_map_rejects(data):
    with pytest.raises(ValidationError):
        FieldMap.model_validate(data)


def test_overlay_map_with_rects_and_conditions_parses():
    FieldMap.model_validate(
        base(
            [
                fld("a", pdf_field_name=None, rect=OVERLAY_RECT),
                fld("b", pdf_field_name=None, rect=OVERLAY_RECT, condition={"field_key": "a", "equals": "yes"}),
            ],
            fill_method="overlay",
        )
    )


def test_two_null_pdf_field_names_are_allowed_on_an_overlay_map():
    FieldMap.model_validate(
        base(
            [fld("a", pdf_field_name=None, rect=OVERLAY_RECT), fld("b", pdf_field_name=None, rect=OVERLAY_RECT)],
            fill_method="overlay",
        )
    )


@pytest.mark.parametrize("quote", ["", "x" * 241])
def test_gold_citation_quote_length(quote):
    with pytest.raises(ValidationError):
        GoldCitation.model_validate({"field_key": "a", "source_sha256": SHA, "quote": quote})


def test_gold_citation_quote_at_the_limit():
    GoldCitation.model_validate({"field_key": "a", "source_sha256": SHA, "quote": "x" * 240})


def test_citation_must_name_a_field_of_its_map():
    cite = {"field_key": "zzz", "source_sha256": SHA, "quote": "q"}
    with pytest.raises(ValidationError):
        GoldMap.model_validate(gold(expected_citations=[cite]))
    with pytest.raises(ValidationError):
        PredictedMap.model_validate(predicted(citations=[pcite("zzz")]))


@pytest.mark.parametrize(
    "over",
    [{"review_status": "maybe"}, {"verbatim": None}, {"supports": "yes"}, {"source_sha256": "z" * 64}, {"quote": ""}],
)
def test_predicted_citation_rejects(over):
    with pytest.raises(ValidationError):
        PredictedCitation.model_validate(pcite(**over))


def test_supports_may_be_null():
    assert PredictedCitation.model_validate(pcite(supports=None)).supports is None


def test_gold_review_status_is_checked():
    with pytest.raises(ValidationError):
        GoldMap.model_validate(gold(review_status="done"))


def test_parsing_does_not_mutate_the_input():
    data = gold()
    before = deepcopy(data)
    GoldMap.model_validate(data)
    assert data == before


@pytest.mark.parametrize(
    "over",
    [{"page": "1"}, {"page": True}, {"page": 1.0}, {"rect": {"x": "1", "y": 0, "w": 1, "h": 1}},
     {"rect": {"x": True, "y": 0, "w": 1, "h": 1}}, {"rect": {"x": 0, "y": 0, "w": float("inf"), "h": 1}},
     {"rect": {"x": 0, "y": 0, "w": float("nan"), "h": 1}}],
)
def test_numbers_are_not_coerced(over):
    with pytest.raises(ValidationError):
        FieldSpec.model_validate(fld("a", **over))


def test_page_count_is_not_coerced():
    with pytest.raises(ValidationError):
        FieldMap.model_validate(base([fld("a")], page_count=1.0))


def test_json_infinity_is_rejected():
    with pytest.raises(ValidationError):
        Rect.model_validate_json('{"x": 0, "y": 0, "w": Infinity, "h": 1}')


def test_integer_coordinates_are_still_fine():
    assert Rect.model_validate({"x": 0, "y": 2, "w": 3, "h": 4}).w == 3
