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
    d, review = run({"title": ("Alpha", at("Alpha"), "Activity", "Alpha"), "organizer": ("Org Ltd", at("Org Ltd"), "Organiser", "Org Ltd"), "day1.start": ("9:05", at("9:05"), "Day 1 start", "9:05")})
    assert d["title"]["value"] == "Alpha" and SRC[d["title"]["span"]["quote_start"]:d["title"]["span"]["quote_end"]] == "Alpha"
    assert d["day1.start"]["value"] == "09:05" and review == {}


def test_every_way_to_doubt_a_copy_abstains_to_review():
    d, review = run({"title": ("Beta", -1, "Activity", None),  # not in the line it was taken from
                     "organizer": ("Org Ltd", at("Org Ltd"), "Organiser", "Org Ltd"),
                     "day1.start": ("Registration opens at 08:15.", at("Registration"), "", None),  # a line with no label naming the item
                     "notes": ("Registration opens at 08:15.", at("Registration"), "", None)})
    assert review == {"title": "quote_not_in_source", "day1.start": "label_does_not_name_item", "notes": "label_does_not_name_item"} and set(d) == {"organizer"}


def test_a_required_key_the_source_does_not_state_is_review_an_optional_one_is_not():
    d, review = run({})
    assert d == {} and review == {"title": "not_stated", "organizer": "not_stated", "day1.start": "not_stated"}


def test_the_same_words_for_two_keys_fill_neither_not_even_the_required_one():
    d, review = run({"organizer": ("Org Ltd", at("Org Ltd"), "Organiser", "Org Ltd"), "co_organizer": ("Org Ltd", at("Org Ltd"), "Organiser", "Org Ltd")})
    assert d == {} and review["organizer"] == review["co_organizer"] == "same_words_as_another_key"


def test_a_wrong_type_or_an_option_outside_the_list_abstains():
    keys = {"mode": {"type": "enum", "required": True, "enum": ["Online", "Hybrid"], "label": "Mode"}, "day": {"type": "date", "required": True, "enum": None, "label": "Day"}}
    src = "Mode: Blended\nDay: someday\n"
    d, review = interpret.interpret(src, keys, "s", ask=lambda s, k, sp: {"mode": ("Blended", 6, "Mode", "Blended"), "day": ("someday", 19, "Day", "someday")}[k])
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


def test_a_numbered_key_needs_its_own_number_and_last_word_in_the_label():
    spec = {"label": "Date(s) and Time"}
    assert interpret._names("Day 1 start", "day1.start", spec)
    assert not interpret._names("Day 2 start", "day1.start", spec)  # another day: it used to pass on the word "day"
    assert not interpret._names("Day 1 end", "day1.start", spec)  # the end of the same day
    assert not interpret._names("Speaker 2 name", "speaker1.name", {"label": "Speaker"})


def test_a_partial_copy_of_a_date_time_or_enum_value_is_refused():
    keys = {"start": {"type": "time", "required": True, "enum": None, "label": "Start time"}}
    src = "Start time: 5:45 pm\n"
    d, review = interpret.interpret(src, keys, "s", ask=lambda s, k, sp: ("5:45", 12, "Start time", "5:45 pm"))  # "pm" dropped: 17:45 would be filled as 05:45
    assert d == {} and review == {"start": "quote_not_whole_value"}


def test_a_title_stated_inside_the_name_fills_the_title_box_and_leaves_the_bare_name():
    src = "Contact: Dr. Ann Lee, tel 1\n"
    contract = {"fields": [
        {"id": "T", "source_class": "dossier", "provenance": {"source": "event_dossier:contact.title"}, "value_type": "enum", "options": ["Prof.", "Dr."], "label_anchor": "Contact Person", "optional": False},
        {"id": "N", "source_class": "dossier", "provenance": {"source": "event_dossier:contact.name", "strip_leading_option_of": "event_dossier:contact.title"}, "value_type": "string", "options": None, "label_anchor": "Contact Person", "optional": False}]}
    keys = interpret.keys_from_contract(contract)
    ask = lambda s, k, sp: None if k == "contact.title" else ("Dr. Ann Lee", s.index("Dr."), "Contact", "Dr. Ann Lee, tel 1")
    d, review = interpret.interpret(src, keys, "s.txt", ask=ask)
    cut = lambda k: src[d[k]["span"]["quote_start"]:d[k]["span"]["quote_end"]]
    assert (d["contact.title"]["value"], cut("contact.title"), d["contact.name"]["value"], cut("contact.name")) == ("Dr.", "Dr.", "Ann Lee", "Ann Lee") and "contact.title" not in review
    only = lambda s, k, sp: None if k == "contact.title" else ("Dr.", s.index("Dr."), "Contact", "Dr.")  # nothing left of the name: no split
    assert "contact.title" not in interpret.interpret(src, keys, "s.txt", ask=only)[0]
    # "Mr" is not an option of this form: the name stays whole
    assert interpret.interpret("Contact: Mr Ann\n", keys, "s.txt", ask=lambda s, k, sp: None if k == "contact.title" else ("Mr Ann", 9, "Contact", "Mr Ann"))[0]["contact.name"]["value"] == "Mr Ann"


NONE_CONTRACT = {"fields": [{"id": "H01", "none_label": "attachment"}, {"id": "H02", "none_label": "attachment"}, {"id": "X"}]}


@pytest.mark.parametrize("line", ["No attachments.", "There are no attachments", "Attachments: none", "  attachment : N/A  "])
def test_a_source_that_says_the_item_does_not_apply_resolves_it_with_a_span_that_reads_back(line):
    src = f"Title: Alpha\n{line}\nTel: 123\n"
    got = interpret.resolved_none(src, NONE_CONTRACT, "s.txt")
    assert [g["field"] for g in got] == ["H01", "H02"] and all(src[g["quote_start"]:g["quote_end"]] == g["quote"] == line.strip().rstrip(".") for g in got)


def test_a_source_silent_or_only_near_the_phrase_resolves_nothing():
    for src in ("Title: Alpha\nTel: 123\n", "No attachments are missing from the file.\n", "Attachments: programme.pdf\n"):
        assert interpret.resolved_none(src, NONE_CONTRACT, "s.txt") == []
