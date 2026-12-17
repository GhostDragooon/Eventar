"""Gate 3 constrained interpretation: the checks around the model, with the model faked. The live run is `make e2e-hkcp`."""

import pytest

from rag_api.forms import interpret

SRC = "Activity: Alpha\nOrganiser: Org Ltd\nDay 1 start: 9:05\n(Registration opens at 08:15.)\n"
KEYS = {
    "title": {"type": "string", "required": True, "enum": None, "label": "Name of Activity"},
    "organizer": {"type": "string", "required": True, "enum": None, "label": "Name of Organizer"},
    "co_organizer": {"type": "string", "required": False, "enum": None, "label": "Co-organizer"},
    "day1.start": {"type": "time", "required": True, "enum": None, "label": "Date(s) and Time"},
    "notes": {"type": "string", "required": False, "enum": None, "label": "Others"},
}


at = SRC.index


def asker(answers):
    return lambda source, key, spec: answers.get(key)


def run(answers):
    return interpret.interpret(SRC, KEYS, "src.txt", ask=asker(answers))


def test_a_verified_copy_becomes_a_value_with_its_exact_span_and_a_typed_time():
    d, review = run({"title": ("Alpha", at("Alpha"), "Activity"), "organizer": ("Org Ltd", at("Org Ltd"), "Organiser"), "day1.start": ("9:05", at("9:05"), "Day 1 start")})
    assert d["title"]["value"] == "Alpha" and SRC[d["title"]["span"]["quote_start"]:d["title"]["span"]["quote_end"]] == "Alpha"
    assert d["day1.start"]["value"] == "09:05" and review == {}


def test_every_way_to_doubt_a_copy_abstains_to_review():
    d, review = run({"title": ("Beta", -1, "Activity"),  # not in the line it was taken from
                     "organizer": ("Org Ltd", at("Org Ltd"), "Organiser"),
                     "day1.start": ("Registration opens at 08:15.", at("Registration"), ""),  # a line with no label naming the item
                     "notes": ("Registration opens at 08:15.", at("Registration"), "")})
    assert review == {"title": "quote_not_in_source", "day1.start": "label_does_not_name_item", "notes": "label_does_not_name_item"} and set(d) == {"organizer"}


def test_a_required_key_the_source_does_not_state_is_review_an_optional_one_is_not():
    d, review = run({})
    assert d == {} and review == {"title": "not_stated", "organizer": "not_stated", "day1.start": "not_stated"}


def test_the_same_words_for_two_keys_go_to_the_required_key_only():
    d, review = run({"organizer": ("Org Ltd", at("Org Ltd"), "Organiser"), "co_organizer": ("Org Ltd", at("Org Ltd"), "Organiser")})
    assert set(d) == {"organizer"} and review["co_organizer"] == "same_words_as_another_key"


def test_a_wrong_type_or_an_option_outside_the_list_abstains():
    keys = {"mode": {"type": "enum", "required": True, "enum": ["Online", "Hybrid"], "label": "Mode"}, "day": {"type": "date", "required": True, "enum": None, "label": "Day"}}
    src = "Mode: Blended\nDay: someday\n"
    d, review = interpret.interpret(src, keys, "s", ask=lambda s, k, sp: {"mode": ("Blended", 6, "Mode"), "day": ("someday", 19, "Day")}[k])
    assert d == {} and review == {"mode": "not_a_valid_enum", "day": "not_a_valid_date"}


def test_the_model_is_asked_on_this_machine_only():
    with pytest.raises(ValueError, match="this machine only"):
        interpret._chat("x", {}, "http://example.com:11434")


def test_keys_come_from_the_contract_and_a_tick_is_never_interpreted():
    contract = {"fields": [
        {"source_class": "dossier", "value_type": "string", "optional": False, "options": None, "label_anchor": "A", "provenance": {"source": "event_dossier:title"}},
        {"source_class": "dossier", "value_type": "bool", "optional": True, "options": None, "label_anchor": "B", "provenance": {"source": "event_dossier:attachment.programme"}},
        {"source_class": "rule_derived", "value_type": "decimal_hours", "optional": False, "options": None, "label_anchor": "C",
         "provenance": {"inputs": ["event_dossier:day1.start", "event_dossier:day1.end"]}},
        {"source_class": "organiser_only", "value_type": "string", "optional": False, "options": None, "label_anchor": "D", "provenance": {}}]}
    assert set(interpret.keys_from_contract(contract)) == {"title", "day1.start", "day1.end"}
