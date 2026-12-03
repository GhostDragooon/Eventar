import pytest

from evaluation.forms.metrics import (
    citation_coverage,
    citation_support_rate,
    citation_verbatim,
    field_extraction_recall,
    field_map_accuracy,
    match_fields,
)
from rag_api.forms.models import GoldMap, PredictedMap

SHA = "a" * 64
OTHER_SHA = "b" * 64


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


def box(key, x, y=0, w=10, h=10, **over):
    return fld(key, pdf_field_name=None, rect={"x": x, "y": y, "w": w, "h": h}, **over)


def base(fields, sha=SHA, **over):
    data = {
        "template_sha256": sha,
        "template_filename": "form.pdf",
        "fill_method": "acroform",
        "page_count": 2,
        "extraction_tool_version": "tool-1",
        "value_registry_version": "vr-1",
        "fields": fields,
    }
    data.update(over)
    return data


def gold(fields, sha=SHA, **over):
    return GoldMap.model_validate(
        base(fields, sha, body_short_name=None, expected_citations=[], reviewer=None,
             review_status="approved", dataset_version="v1", **over)
    )


def pred(fields, citations=(), sha=SHA, **over):
    return PredictedMap.model_validate(base(fields, sha, citations=list(citations), **over))


def cite(key, **over):
    data = {"field_key": key, "source_sha256": SHA, "quote": "q", "review_status": "approved", "verbatim": True, "supports": True}
    data.update(over)
    return data


def test_worked_example_from_the_plan():
    g = gold([fld("a"), fld("b"), fld("c"), fld("d", needs_citation=False)])
    p = pred(
        [
            fld("a"),
            fld("b"),
            fld("d", required=False),  # matched, disagrees on `required`
            fld("extra"),
        ],
        [cite("a"), cite("a", supports=False), cite("b")],
    )
    pairs = [(g, p)]
    assert match_fields(g, p) == {"a": "a", "b": "b", "d": "d"}
    assert field_extraction_recall(pairs) == pytest.approx(0.75)
    assert field_map_accuracy(pairs) == pytest.approx(0.50)
    assert citation_coverage(pairs) == pytest.approx(2 / 3)
    assert citation_support_rate(pairs) == pytest.approx(2 / 3)
    assert citation_verbatim(pairs) == pytest.approx(1.0)


def test_acroform_matches_on_equal_pdf_field_name_and_page():
    g = gold([fld("a", pdf_field_name="N"), fld("b", pdf_field_name="M", page=2)])
    p = pred([fld("x", pdf_field_name="N"), fld("y", pdf_field_name="M", page=1)])
    assert match_fields(g, p) == {"a": "x"}


def test_overlay_iou_threshold():
    g = gold([box("a", 0, w=100, h=1)], fill_method="overlay")
    below = pred([box("p", 0, w=49, h=1)], fill_method="overlay")  # IoU 0.49
    at = pred([box("p", 0, w=50, h=1)], fill_method="overlay")  # IoU 0.50
    assert match_fields(g, below) == {}
    assert match_fields(g, at) == {"a": "p"}


def test_overlay_needs_the_same_page():
    g = gold([box("a", 0)], fill_method="overlay")
    p = pred([box("p", 0, page=2)], fill_method="overlay")
    assert match_fields(g, p) == {}


def test_overlay_takes_the_highest_overlap_first():
    # p overlaps b fully (1.0) and a at 0.667: b wins, a stays unmatched.
    g = gold([box("a", 0), box("b", 2)], fill_method="overlay")
    p = pred([box("p", 2)], fill_method="overlay")
    assert match_fields(g, p) == {"b": "p"}


def test_overlay_ties_go_to_gold_order_then_predicted_order():
    g = gold([box("a", 0), box("b", 0)], fill_method="overlay")
    p = pred([box("p", 0), box("q", 0)], fill_method="overlay")
    assert match_fields(g, p) == {"a": "p", "b": "q"}


def test_each_predicted_field_is_used_once():
    g = gold([box("a", 0), box("b", 0)], fill_method="overlay")
    p = pred([box("p", 0)], fill_method="overlay")
    assert match_fields(g, p) == {"a": "p"}


def test_overlay_touching_rectangles_do_not_match():
    g = gold([box("a", 0)], fill_method="overlay")
    p = pred([box("p", 10)], fill_method="overlay")
    assert match_fields(g, p) == {}


@pytest.mark.parametrize("over", [{"field_type": "date"}, {"required": False}, {"value_source": "event.title"}])
def test_each_attribute_alone_breaks_map_accuracy(over):
    pairs = [(gold([fld("a")]), pred([fld("a", **over)]))]
    assert field_extraction_recall(pairs) == 1.0
    assert field_map_accuracy(pairs) == 0.0


def test_condition_agrees_when_both_null_or_equal_and_pointing_at_the_matched_field():
    cond = {"field_key": "a", "equals": "yes"}
    g = gold([fld("a"), fld("b", condition=cond)])
    same = pred([fld("a"), fld("b", condition=cond)])
    assert field_map_accuracy([(g, same)]) == 1.0
    other_value = pred([fld("a"), fld("b", condition={"field_key": "a", "equals": "no"})])
    assert field_map_accuracy([(g, other_value)]) == 0.5
    dropped = pred([fld("a"), fld("b")])
    assert field_map_accuracy([(g, dropped)]) == 0.5
    added = pred([fld("a", condition={"field_key": "b", "equals": "x"}), fld("b", condition=cond)])
    assert field_map_accuracy([(g, added)]) == 0.5


def test_condition_must_name_the_predicted_field_that_matched_the_gold_reference():
    g = gold([fld("a", pdf_field_name="A"), fld("b", pdf_field_name="B", condition={"field_key": "a", "equals": "y"})])
    # The prediction renames keys: gold a -> predicted p, gold b -> predicted q.
    ok = pred([fld("p", pdf_field_name="A"), fld("q", pdf_field_name="B", condition={"field_key": "p", "equals": "y"})])
    assert field_map_accuracy([(g, ok)]) == 1.0
    wrong = pred([fld("p", pdf_field_name="A"), fld("q", pdf_field_name="B", condition={"field_key": "q2", "equals": "y"}), fld("q2", pdf_field_name="Z")])
    assert field_map_accuracy([(g, wrong)]) == 0.5


def test_condition_on_an_unmatched_reference_disagrees():
    cond = {"field_key": "a", "equals": "y"}
    g = gold([fld("a"), fld("b", condition=cond)])
    p = pred([fld("x", pdf_field_name="X"), fld("b", condition={"field_key": "x", "equals": "y"})])
    assert match_fields(g, p) == {"b": "b"}
    assert field_map_accuracy([(g, p)]) == 0.0


def test_coverage_needs_matched_approved_verbatim_citation():
    g = gold([fld("a"), fld("b"), fld("c"), fld("d")])
    p = pred(
        [fld("a"), fld("b"), fld("c")],
        [
            cite("a"),
            cite("b", review_status="pending"),
            cite("c", verbatim=False),
        ],
    )
    assert citation_coverage([(g, p)]) == pytest.approx(1 / 4)


def test_coverage_counts_a_field_with_one_good_and_one_bad_citation():
    g = gold([fld("a")])
    p = pred([fld("a")], [cite("a", verbatim=False), cite("a")])
    assert citation_coverage([(g, p)]) == 1.0


def test_predicted_needs_citation_is_ignored():
    g = gold([fld("a", needs_citation=True), fld("b", needs_citation=False)])
    p = pred([fld("a", needs_citation=False), fld("b", needs_citation=True)], [cite("a")])
    assert citation_coverage([(g, p)]) == 1.0


def test_support_rate_counts_every_predicted_citation_and_null_is_not_supporting():
    g = gold([fld("a")])
    p = pred(
        [fld("a"), fld("unmatched")],
        [
            cite("a"),
            cite("a", supports=None),
            cite("unmatched", review_status="rejected"),
            cite("a", verbatim=False, supports=True),
        ],
    )
    assert citation_support_rate([(g, p)]) == pytest.approx(2 / 4)
    assert citation_verbatim([(g, p)]) == pytest.approx(3 / 4)


def test_metrics_pool_over_templates():
    g1, g2 = gold([fld("a"), fld("b")]), gold([fld("a")], sha=OTHER_SHA)
    p1, p2 = pred([fld("a")]), pred([fld("a")], sha=OTHER_SHA)
    assert field_extraction_recall([(g1, p1), (g2, p2)]) == pytest.approx(2 / 3)


def test_no_eligible_item_gives_none():
    g = gold([fld("a", needs_citation=False)])
    p = pred([fld("a")])
    assert citation_coverage([(g, p)]) is None
    assert citation_support_rate([(g, p)]) is None
    assert citation_verbatim([(g, p)]) is None
    assert field_extraction_recall([]) is None
    assert field_map_accuracy([]) is None


def test_iou_of_exactly_half_matches_despite_float_noise():
    # 0.9 / (0.9 + 0.45 - 0.45) style arithmetic can land a hair under 0.5 in floating point.
    g = gold([box("a", 3.6, w=0.9, h=1)], fill_method="overlay")
    p = pred([box("p", 3.6, w=0.45, h=1)], fill_method="overlay")
    assert match_fields(g, p) == {"a": "p"}


def test_a_mathematical_tie_goes_to_gold_order_despite_float_noise():
    g = gold([box("a", 31.0, w=20), box("b", 31.2, w=20)], fill_method="overlay")
    p = pred([box("p", 31.1, w=20)], fill_method="overlay")
    assert match_fields(g, p) == {"a": "p"}


def test_coverage_follows_the_matched_predicted_key_not_the_gold_key():
    g = gold([fld("a", pdf_field_name="A"), fld("b", pdf_field_name="B")])
    p = pred(
        [fld("x", pdf_field_name="A"), fld("y", pdf_field_name="B"), fld("a", pdf_field_name="Z")],
        [cite("a")],  # predicted field "a" is the unmatched one: no gold field gets credit
    )
    assert citation_coverage([(g, p)]) == 0.0
    p2 = pred([fld("x", pdf_field_name="A"), fld("y", pdf_field_name="B")], [cite("x")])
    assert citation_coverage([(g, p2)]) == 0.5
