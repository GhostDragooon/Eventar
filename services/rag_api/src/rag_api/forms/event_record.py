"""Event record (v1) to a form's dossier. The record is the organiser's statement of one event, for any accrediting body
(`schemas/event_record_v1.schema.json`); a mapping config (`mappings/<contract>.json`) says which record value fills which dossier key.
No body, form or field id is named in this file. Every value carries provenance: `organiser_entered`, or `extracted_proposal` with the span of the
source text it came from, which counts only once `confirmed` is true and only while that span still supports the value. A proposal that is not
confirmed, or whose span does not support it, is refused and named in `review`; the form field stays blank.
Hours come from the CME eligible sessions: a day's `minutes` is the sum of its eligible sessions, and the rules config's cap is applied later,
in `fill_docx`."""

import json
import re
from datetime import datetime
from itertools import pairwise
from pathlib import Path

from jsonschema import Draft202012Validator

from rag_api.forms import interpret

SCHEMA = json.loads(Path(__file__).with_name("schemas").joinpath("event_record_v1.schema.json").read_text(encoding="utf-8"))
SESSION_FACTS = ("date", "start", "end", "cme_eligible", "speaker", "speaker_qualifications")  # what a day or a speaker is built from
norm = lambda t: " ".join(t.split())
mins = lambda t: int(t[:2]) * 60 + int(t[3:])


def problems(record: dict) -> list[str]:
    """Why the record is not valid: schema errors first, then what a schema cannot say (a real date, a real time, end after start, no two
    eligible sessions overlapping, which would count an hour twice)."""
    errors = sorted(f"{'/'.join(map(str, e.absolute_path)) or '/'}: {e.message}" for e in Draft202012Validator(SCHEMA).iter_errors(record))
    if errors:
        return errors
    out, spans = [], {}
    for i, s in enumerate(record["sessions"]):
        d, a, b = (s[k]["value"] for k in ("date", "start", "end"))
        try:
            datetime.strptime(d, "%Y-%m-%d")
        except ValueError:
            out.append(f"/sessions/{i}/date: {d} is not a date")
        if not all(int(t[:2]) < 24 and int(t[3:]) < 60 for t in (a, b)) or mins(b) <= mins(a):
            out.append(f"/sessions/{i}: {a} to {b} is not a time range")
        elif s["cme_eligible"]["value"]:
            spans.setdefault(d, []).append((mins(a), mins(b), i))
    for d, xs in spans.items():
        xs.sort()
        out += [f"/sessions/{y[2]}: overlaps /sessions/{x[2]} on {d}, both CME eligible" for x, y in pairwise(xs) if y[0] < x[1]]
    return out


def _supports(value, text: str) -> bool:
    """Do the words at a proposal's span state the value? A date and a time by the strict parsers of `interpret`, a list item by item, the rest word for word."""
    if isinstance(value, list):
        return {norm(v) for v in value} <= {norm(line) for line in text.splitlines()}  # each item is a whole line of the span, never a fragment
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
        d = interpret._date(text)
        return isinstance(d, tuple) and d[0] == value
    if re.fullmatch(r"\d{2}:\d{2}", value):
        c = interpret._clocks(text)
        return bool(c) and len(c) == 1 and c[0][0] == value
    return norm(text).casefold() == norm(value).casefold()  # punctuation counts: an email or a phone number is not its words


def retrace(dossier: dict, mapping: dict, source: str | None) -> list[str]:
    """Dossier keys whose proposal span, re-read from the source now, no longer states the value. Independent of `_use`, which set the span."""
    back = {k: {v: r for r, v in e.items()} for k, e in mapping.get("enums", {}).items()}
    bad = []
    for k, d in dossier.items():
        sp = d["span"]
        if sp.get("provenance") != "extracted_proposal":
            continue
        v = back.get(k, {}).get(d["value"], d["value"])
        if source is None or sp["quote_end"] > len(source) or not _supports(v.split("\n") if k in mapping.get("lists", ()) else v, source[sp["quote_start"]:sp["quote_end"]]):
            bad.append(k)
    return bad


def _use(fact: dict, pointer: str, source: str | None, doc: str | None) -> tuple[object, dict] | str:
    """(value, span) of a fact the organiser can stand behind, or the reason it is refused."""
    p = fact["provenance"]
    if p["kind"] == "organiser_entered":
        return fact["value"], {"doc": "event_record", "loc": pointer, "provenance": "organiser_entered"}
    if not p["confirmed"]:
        return "proposal_not_confirmed"
    if source is None or p["doc"] != doc or p["quote_end"] > len(source):
        return "proposal_source_missing"
    if not _supports(fact["value"], source[p["quote_start"]:p["quote_end"]]):
        return "proposal_span_does_not_support_value"
    return fact["value"], {"doc": doc, "loc": pointer, "provenance": "extracted_proposal", "quote_start": p["quote_start"], "quote_end": p["quote_end"]}


def _dig(record: dict, path: str):
    for part in path.split("."):
        record = record.get(part) if isinstance(record, dict) else None
    return record


def to_dossier(record: dict, mapping: dict, source: str | None = None, doc: str | None = None) -> tuple[dict, dict, list[dict]]:
    """(dossier {key: {value, span}}, review {key: reason}, resolved_none [{field, ...}]). The record must be valid (`problems(record) == []`)."""
    dossier, review, none = {}, {}, []
    for key, path in mapping["scalars"].items():
        if (fact := _dig(record, path)) is None:
            continue
        got = _use(fact, "/" + path.replace(".", "/"), source, doc)
        if isinstance(got, str):
            review[key] = got
            continue
        value, span = got
        value = mapping.get("enums", {}).get(key, {}).get(value, value) if isinstance(value, str) else "\n".join(value)
        dossier[key] = {"value": value, "span": span}
    facts = [(i, {k: _use(s[k], f"/sessions/{i}/{k}", source, doc) for k in SESSION_FACTS if k in s}) for i, s in enumerate(record["sessions"])]
    if refused := [(i, k, r) for i, got in facts for k, r in got.items() if isinstance(r, str)]:
        review["sessions"] = "; ".join(f"{r} at /sessions/{i}/{k}" for i, k, r in refused)  # no day or speaker is built from sessions that are in doubt
    else:
        _days(facts, mapping.get("days"), dossier, review)
        _speakers(facts, mapping.get("speakers"), dossier, review)
    att = record["attachments"]
    if att["value"] == "none":
        none = [{"field": f, "doc": "event_record", "loc": "/attachments", "provenance": "organiser_entered"} for f in mapping.get("resolved_none", {}).get("attachments", [])]
    return dossier, review, none


def _days(facts, cfg, dossier, review) -> None:
    if not cfg:
        return
    by_date: dict[str, list] = {}
    for _, got in facts:
        if got["cme_eligible"][0]:
            by_date.setdefault(got["date"][0], []).append(got)
    dates = sorted(by_date)
    if len(dates) > cfg["max"]:
        review["days"] = f"event_has_{len(dates)}_dates_form_holds_{cfg['max']}"
    for n, d in enumerate(dates[:cfg["max"]], 1):
        sess = by_date[d]
        first, last = min(sess, key=lambda g: g["start"][0]), max(sess, key=lambda g: g["end"][0])
        for name, (value, span) in (("date", sess[0]["date"]), ("start", first["start"]), ("end", last["end"]),
                                    ("minutes", (str(sum(mins(g["end"][0]) - mins(g["start"][0]) for g in sess)), {"doc": "event_record", "loc": f"minutes of eligible sessions on {d}", "provenance": "derived"}))):
            if name in cfg:
                dossier[cfg[name].format(n=n)] = {"value": value, "span": span}


def _speakers(facts, cfg, dossier, review) -> None:
    if not cfg:
        return
    seen: dict[str, dict] = {}  # key: the name with spacing and case ignored
    for i, got in facts:
        if not (got["cme_eligible"][0] and "speaker" in got):
            continue
        row = seen.setdefault(norm(got["speaker"][0]).casefold(), got)
        if row is not got and "speaker_qualifications" in got:
            if "speaker_qualifications" not in row:
                row["speaker_qualifications"] = got["speaker_qualifications"]
            elif norm(row["speaker_qualifications"][0]) != norm(got["speaker_qualifications"][0]):
                review["speakers"] = f"qualifications_differ_for_{got['speaker'][0]}_at_/sessions/{i}"
    if len(seen) > cfg["max"]:
        review["speakers"] = f"event_has_{len(seen)}_speakers_form_holds_{cfg['max']}"
    for n, got in enumerate(list(seen.values())[:cfg["max"]], 1):
        for name, fact in (("name", got["speaker"]), ("qualifications", got.get("speaker_qualifications"))):
            if fact and name in cfg:
                dossier[cfg[name].format(n=n)] = {"value": fact[0], "span": fact[1]}
