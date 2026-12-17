"""Event record v1: schema, provenance, sessions to days and speakers, hours from eligible sessions, and a record-driven e2e run."""

import copy
import json
from pathlib import Path

from test_e2e import job  # noqa: F401  (the fixture: a mini form, contract, manifest and rules)

from rag_api.forms import e2e, event_record, rules
from rag_api.forms.fill_docx import _value

MAPPING = json.loads((Path(event_record.__file__).with_name("mappings") / "hkcp_cme_application_v1.json").read_text())
ENTERED = {"kind": "organiser_entered"}
fact = lambda v, p=None: {"value": v, "provenance": p or ENTERED}


def sess(date, start, end, eligible=True, speaker=None, quals=None, topic="t"):
    return {"date": fact(date), "start": fact(start), "end": fact(end), "topic": fact(topic), "cme_eligible": fact(eligible),
            **({"speaker": fact(speaker)} if speaker else {}), **({"speaker_qualifications": fact(quals)} if quals else {})}


def record(**over):
    r = {"schema_version": "event_record_v1", "title": fact("Alpha Meeting"), "organiser": fact("Org Ltd"), "venue": fact("Hall"), "mode": fact("hybrid"),
         "sessions": [sess("2027-02-01", "09:00", "10:30", speaker="Dr. A", quals="MD"), sess("2027-02-01", "12:00", "13:00", False, topic="lunch"),
                      sess("2027-02-01", "14:00", "15:30", speaker="Dr. A"), sess("2027-02-02", "09:00", "10:00", speaker="Dr. B")],
         "objectives": fact(["one", "two"]), "contact": {"name": fact("Ann"), "tel": fact("123"), "email": fact("a@b.invalid")},
         "submitter": {"name": fact("Jo"), "post": fact("Officer"), "organisation": fact("Org Ltd")}, "attachments": {"value": "none", "provenance": ENTERED}}
    return {**r, **over}


def proposal(start, end, confirmed=True, doc="s.txt"):
    return {"kind": "extracted_proposal", "doc": doc, "quote_start": start, "quote_end": end, "confirmed": confirmed}


def test_a_valid_record_passes_and_each_break_of_the_schema_is_named():
    assert event_record.problems(record()) == []
    no_prov = record(title={"value": "x"})
    no_confirm = record(title=fact("x", {"kind": "extracted_proposal", "doc": "s", "quote_start": 0, "quote_end": 1}))
    eligible_by_proposal = record(sessions=[{**sess("2027-02-01", "09:00", "10:00"), "cme_eligible": fact(True, proposal(0, 1))}])
    assert all(event_record.problems(r) for r in (no_prov, no_confirm, eligible_by_proposal, record(attachments={"value": "none", "provenance": proposal(0, 1)}),
                                                  record(mode=fact("blended")), record(sessions=[]), record(extra=1)))


def test_what_a_schema_cannot_say_is_checked_a_real_date_a_real_range_and_no_double_counted_hour():
    bad = lambda *s: event_record.problems(record(sessions=list(s)))
    assert bad(sess("2027-02-30", "09:00", "10:00"))[0].endswith("is not a date")
    assert "not a time range" in bad(sess("2027-02-01", "10:00", "09:00"))[0] and "not a time range" in bad(sess("2027-02-01", "09:00", "25:00"))[0]
    assert "overlaps" in bad(sess("2027-02-01", "09:00", "10:30"), sess("2027-02-01", "10:00", "11:00"))[0]
    assert bad(sess("2027-02-01", "09:00", "10:30"), sess("2027-02-01", "10:00", "11:00", False)) == []  # a social session may overlap


def test_days_and_speakers_come_from_the_eligible_sessions_and_the_hours_are_their_sum_not_start_to_end():
    d, review, none = event_record.to_dossier(record(), MAPPING)
    v = {k: x["value"] for k, x in d.items()}
    assert (v["day1.date"], v["day1.start"], v["day1.end"], v["day1.minutes"]) == ("2027-02-01", "09:00", "15:30", "180")  # 09:00-15:30 is 6.5 h, the eligible sessions are 3
    assert (v["day2.date"], v["day2.minutes"]) == ("2027-02-02", "60")
    assert (v["speaker1.name"], v["speaker1.qualifications"], v["speaker2.name"]) == ("Dr. A", "MD", "Dr. B") and "speaker3.name" not in v
    assert v["mode"] == "Hybrid" and v["learning_objectives"] == "one\ntwo" and v["submitter.post_title"] == "Officer" and review == {}
    assert [n["field"] for n in none] == ["H01", "H02", "H03", "H04"]
    f = {"source_class": "rule_derived", "provenance": {"inputs": ["event_dossier:day1.start", "event_dossier:day1.end"], "rule_clause": "x"}}
    assert _value(f, d, "8")[0] == "3.00"


def test_the_same_record_gives_each_bodys_cap_from_its_rules_config_and_no_code_changes():
    r = record(sessions=[sess("2027-02-01", "08:00", "12:00"), sess("2027-02-01", "13:00", "18:30")])  # 9.5 eligible hours
    d, _, _ = event_record.to_dossier(r, MAPPING)
    f = {"source_class": "rule_derived", "provenance": {"inputs": ["event_dossier:day1.start", "event_dossier:day1.end"], "rule_clause": "x"}}
    cfgs = [rules.load(Path(rules.__file__).with_name("rules") / n) for n in ("hkcp_2026-2028_v1.json", "hkam_2026-28_v1.json")]
    assert [_value(f, d, c["daily_cap_hours"])[0] for c in cfgs] == ["8.00", "9.50"]  # HKCP caps a day at 8 h, HKAM sets none
    assert cfgs[1]["forms"] == []  # HKAM has no application form in this repo: hours and validity are portable today, a form fill needs its contract and mapping config


def test_a_proposal_counts_only_when_confirmed_and_only_while_its_span_supports_the_value():
    src = "Activity: Alpha Meeting\nDate: 1 February 2027\n"
    at = lambda t: (src.index(t), src.index(t) + len(t))
    ok = record(title=fact("Alpha Meeting", proposal(*at("Alpha Meeting"))))
    assert event_record.to_dossier(ok, MAPPING, src, "s.txt")[0]["title"]["span"] == {"doc": "s.txt", "loc": "/title", "provenance": "extracted_proposal", "quote_start": 10, "quote_end": 23}
    for p, why in ((proposal(*at("Alpha Meeting"), confirmed=False), "proposal_not_confirmed"), (proposal(*at("Activity"), True), "proposal_span_does_not_support_value"),
                   (proposal(*at("Alpha Meeting"), doc="other.txt"), "proposal_source_missing")):
        d, review, _ = event_record.to_dossier(record(title=fact("Alpha Meeting", p)), MAPPING, src, "s.txt")
        assert "title" not in d and review == {"title": why}
    assert event_record.to_dossier(record(title=fact("Alpha Meeting", proposal(0, 5))), MAPPING)[1] == {"title": "proposal_source_missing"}  # no source text at all
    on = record(sessions=[{**sess("2027-02-01", "09:00", "10:00"), "date": fact("2027-02-01", proposal(*at("1 February 2027")))}])
    assert event_record.to_dossier(on, MAPPING, src, "s.txt")[0]["day1.date"]["value"] == "2027-02-01"


def test_a_session_in_doubt_builds_no_day_and_no_speaker_and_more_days_than_the_form_holds_are_named():
    bad = record(sessions=[sess("2027-02-01", "09:00", "10:00", speaker="Dr. A"), {**sess("2027-02-02", "09:00", "10:00"), "start": fact("09:00", proposal(0, 5, confirmed=False))}])
    d, review, _ = event_record.to_dossier(bad, MAPPING, "09:00", "s.txt")
    assert not [k for k in d if k.startswith(("day", "speaker"))] and review == {"sessions": "proposal_not_confirmed at /sessions/1/start"}
    five = record(sessions=[sess(f"2027-02-0{n}", "09:00", "10:00") for n in range(1, 6)])
    d, review, _ = event_record.to_dossier(five, MAPPING)
    assert "day3.date" in d and "day4.date" not in d and review == {"days": "event_has_5_dates_form_holds_3"}


def test_a_record_driven_run_fills_without_a_model_and_a_refused_proposal_fails_the_run(job, tmp_path):  # noqa: F811
    mapping = {"mapping_version": "mini_map", "schema": "event_record_v1", "contract": "mini_v1", "enums": {"mode": {"hybrid": "Hybrid", "online": "Online"}},
               "scalars": {"title": "title", "obj": "objectives", "tel": "contact.tel", "mode": "mode", "name": "contact.name", "post": "submitter.post"},
               "days": {"max": 1, "date": "day{n}.date"}}
    (tmp_path / "map.json").write_text(json.dumps(mapping))
    rec = record(sessions=[sess("2027-01-15", "09:00", "10:00")], title=fact("Alpha"), objectives=fact(["one", "two", "three"]),
                 contact={"name": fact("Ann"), "tel": fact("123"), "email": fact("a@b.invalid")}, submitter={"name": fact("Jo"), "post": fact("Chair"), "organisation": fact("O")})
    (tmp_path / "rec1.json").write_text(json.dumps(rec))
    run = {**job, "record_path": tmp_path / "rec1.json", "mapping_path": tmp_path / "map.json", "ask": None, "model_info": None}
    r = e2e.run(**run)
    assert [k for k, v in r["checks"].items() if v is not True] == ["rendered"]  # the mini job skips the render
    assert r["interpretation_model"] is None and r["record"]["mapping_version"] == "mini_map"
    assert {f["field"]: f["value"] for f in r["filled"]}["MODE"] == "Hybrid" and {f["field"] for f in r["filled"]} >= {"T1", "L1", "TEL", "N1", "N2", "DT"}
    assert all(f["source"]["provenance"] == "organiser_entered" for f in r["filled"])
    for mutate in (lambda x: {**x, "extra": 1}, lambda x: {**x, "title": fact("Alpha", proposal(0, 5, confirmed=False))}):
        (tmp_path / "rec2.json").write_text(json.dumps(mutate(copy.deepcopy(rec))))
        bad = e2e.run(**{**run, "record_path": tmp_path / "rec2.json"})
        assert bad["checks"]["record_valid"] is False or bad["checks"]["no_proposal_refused"] is False
        assert bad["verified"] is False


def test_a_proposal_must_state_the_value_whole_lines_and_exact_punctuation_and_the_run_re_reads_every_span():
    assert not event_record._supports(["an", "Q"], "Lunch break. Questions and answers.")
    assert event_record._supports(["one", "two"], "one\n two \nthree")
    assert not event_record._supports("a.b@x.com", "a-b x com") and not event_record._supports("+852 1234", "852-1234")
    assert event_record._supports("A.B@X.com", " a.b@x.com ")
    src = "Activity: Alpha Meeting\n"
    d, _, _ = event_record.to_dossier(record(title=fact("Alpha Meeting", proposal(10, 23))), MAPPING, src, "s.txt")
    assert event_record.retrace(d, MAPPING, src) == [] and event_record.retrace(d, MAPPING, "Activity: Beta Meeting\n") == ["title"]


def test_a_blank_or_control_character_value_is_not_a_value():
    for bad in ("   ", "A\x0bB", "A\nB", "A\rB"):
        assert event_record.problems(record(title=fact(bad)))
    assert event_record.problems(record(objectives=fact(["ok", "a\nb"])))
    from rag_api.forms.fill_docx import _value
    f = {"source_class": "dossier", "options": None, "provenance": {"source": "event_dossier:t"}}
    assert _value(f, {"t": {"value": "  ", "span": {"x": 1}}}, "8")[2] == "dossier_value_missing"


def test_one_speaker_is_one_row_whatever_the_spacing_and_case_and_the_first_qualifications_given_are_kept_and_a_clash_is_named():
    r = record(sessions=[sess("2027-02-01", "09:00", "10:00", speaker="Dr. A"), sess("2027-02-01", "10:00", "11:00", speaker="dr.  a", quals="MD PhD"), sess("2027-02-02", "09:00", "10:00", speaker="Dr. B")])
    d, review, _ = event_record.to_dossier(r, MAPPING)
    assert d["speaker1.name"]["value"] == "Dr. A" and d["speaker1.qualifications"]["value"] == "MD PhD" and d["speaker2.name"]["value"] == "Dr. B" and review == {}
    clash = record(sessions=[sess("2027-02-01", "09:00", "10:00", speaker="Dr. A", quals="MD"), sess("2027-02-01", "10:00", "11:00", speaker="Dr. A", quals="FRCP")])
    assert "qualifications_differ" in event_record.to_dossier(clash, MAPPING)[1]["speakers"]
