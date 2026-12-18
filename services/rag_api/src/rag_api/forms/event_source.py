"""The Eventar event tables to `event_record_v1`, with lineage. Nothing here names a form or a body: the chosen accrediting body and the daily cap are arguments.
`derive(rows, body_id, cap)` is pure: `rows` is what `read_rows` fetched, so the same rows always give the same record, lineage and review list.
Every value is `organiser_entered` (a row of the app's own tables). Each record path has a lineage entry: the table, column, row id and the audit entry that last
wrote it (None when no audit entry exists: the older create and edit RPCs do not write one). What cannot be derived is named in `review`, never guessed:
 - organiser: exactly one `organized_by` entry; none or several is review (no primary marker exists).
 - a session is an agenda block. It is CME eligible when it lies wholly inside an occurrence that the chosen body's accreditation links, and is not a break or
   transition. A block that only partly overlaps such an occurrence, overlaps another eligible block, crosses midnight, or has several speakers is named in review.
 - hours are recomputed from the eligible minutes under the cap and compared with the stored credit; a difference is review with both numbers."""

from datetime import datetime
from decimal import Decimal
from zoneinfo import ZoneInfo

from rag_api import postgrest
from rag_api.forms.event_record import norm, problems
from rag_api.forms.fill_docx import hours_text
from rag_api.privileged.client import privileged_client

NON_CME_KINDS = ("break", "transition")
ENTERED = {"kind": "organiser_entered"}
fact = lambda v: {"value": v, "provenance": ENTERED}


def read_rows(client, event_id: str) -> dict:
    """The rows `derive` reads, through PostgREST with whatever role `client` holds. Raises PgError.
    The audit entries are the one exception: audit_events is readable by Eventar staff only, so a signed-in organiser reads none and every lineage entry would
    wrongly say "no audit record". They are read with the service role, only for the subjects of rows `client` could already see, and only their
    field names and ids reach the lineage."""
    get = lambda path, **params: postgrest.send(client, "GET", f"/rest/v1/{path}", params=params)
    event = get("events", id=f"eq.{event_id}", select="*", deleted_at="is.null")
    if not event:
        raise postgrest.PgError("P0002", False, f"event {event_id} not found")
    blocks = get("agenda_blocks", event_id=f"eq.{event_id}", select="*", order="display_order")
    occurrences = get("event_occurrences", event_id=f"eq.{event_id}", select="*", order="ordinal")
    groups = get("event_accreditation_groups", event_id=f"eq.{event_id}",
                 select="*,event_accreditations(*,event_accreditation_occurrences(*))")
    subjects = [event_id] + [o["id"] for o in occurrences] + [g["id"] for g in groups] + [a["id"] for g in groups for a in g["event_accreditations"]]
    with privileged_client() as svc:
        audit = postgrest.send(svc, "GET", "/rest/v1/audit_events", params={"subject_id": f"in.({','.join(subjects)})", "select": "id,chain_seq,event_type,subject_type,subject_id,payload", "order": "chain_seq"})
    return {"event": event[0], "blocks": blocks, "occurrences": occurrences, "groups": groups, "audit": audit}


NO_AUDIT = "no audit record"  # a row saved before auditing, or one that no RPC audits: said plainly, never null


def _audit(rows: dict, row_id: str, field: str | None = None) -> dict | str:
    """The latest audit entry that names this row: for the event row, one whose `fields` holds `field`; for an agenda block, one whose `block_ids` holds it;
    otherwise one about that subject."""
    def names(a):
        p = a["payload"] or {}
        return row_id in p.get("block_ids", []) or (a["subject_id"] == row_id and (field in p.get("fields", []) if field else "fields" not in p))
    hits = [a for a in rows["audit"] if names(a)]
    return {"id": hits[-1]["id"], "chain_seq": hits[-1]["chain_seq"], "event_type": hits[-1]["event_type"]} if hits else NO_AUDIT


def derive(rows: dict, body_id: str, cap: str | None) -> dict:
    """{record (None while anything required is missing), lineage {path: [source]}, review {key: reason}, hours {computed, stored, per_day}}."""
    ev, review, lineage = rows["event"], {}, {}

    def src(path: str, table: str, column: str, row_id: str, field: str | None = None) -> None:
        lineage.setdefault(path, []).append({"table": table, "column": column, "row_id": row_id, "audit_entry": _audit(rows, row_id, field or column)})

    def scalar(path: str, column: str, required: bool = True) -> dict | None:
        if (v := ev.get(column)) in (None, "", []):
            if required:
                review[path] = f"events.{column} is not set"
            return None
        src(path, "events", column, ev["id"], column)
        return fact(v)

    record: dict = {"schema_version": "event_record_v1"}
    for path, column, required in (("title", "title", True), ("co_organiser", "co_organiser", False), ("sponsor", "sponsor", False),
                                   ("mode", "delivery_mode", True), ("objectives", "learning_objectives", True)):
        if (f := scalar(path, column, required)) is not None:
            record[path] = f
    partners = ev.get("organized_by") or []
    if len(partners) == 1 and norm(str(partners[0].get("name", ""))):
        record["organiser"] = fact(norm(partners[0]["name"]))
        src("organiser", "events", "organized_by", ev["id"])
    else:
        review["organiser"] = f"events.organized_by holds {len(partners)} entries; exactly one is needed to name the organiser"
    venue = ", ".join(norm(v) for v in (ev.get("venue_name"), ev.get("venue_address")) if v and norm(v))
    if venue:
        record["venue"] = fact(venue)
        src("venue", "events", "venue_name", ev["id"])
        if ev.get("venue_address"):
            src("venue", "events", "venue_address", ev["id"])
    else:
        review["venue"] = "events.venue_name is not set"
    for obj, parts, req in (("contact", ("title", "name", "tel", "fax", "email"), ("name", "tel", "email")),
                            ("submitter", ("name", "post", "organisation"), ("name", "post", "organisation"))):
        got = {p: f for p in parts if (f := scalar(f"{obj}.{p}", f"{obj}_{p}", p in req)) is not None}
        if all(p in got for p in req):
            record[obj] = got
    if (att := ev.get("attachments")) is None:
        review["attachments"] = "events.attachments is not answered: list the files or say there are none"
    else:
        record["attachments"] = fact(att)
        src("attachments", "events", "attachments", ev["id"], "attachments")

    sessions = _sessions(rows, body_id, review, lineage)
    if sessions:
        record["sessions"] = sessions
    else:
        review.setdefault("sessions", "the event has no usable agenda block")
    hours = _hours(rows, body_id, sessions, cap, review)
    complete = {"title", "organiser", "venue", "mode", "sessions", "objectives", "contact", "submitter", "attachments"} <= record.keys()
    record = record if complete and not problems(record) else None
    return {"record": record, "lineage": lineage, "review": review, "hours": hours}


def _sessions(rows: dict, body_id: str, review: dict, lineage: dict) -> list[dict]:
    ev = rows["event"]
    tz = ZoneInfo(ev["timezone"])
    eligible = {}  # occurrence id -> (start, end, [(accreditation id, occurrence id)]) for the chosen body only
    for g in rows["groups"]:
        if g["body_id"] != body_id:
            continue
        for a in g["event_accreditations"]:
            for link in a["event_accreditation_occurrences"]:
                if o := next((o for o in rows["occurrences"] if o["id"] == link["occurrence_id"]), None):
                    eligible.setdefault(o["id"], (_utc(o["starts_at"]), _utc(o["ends_at"]), []))[2].append((a["id"], o["id"]))
    items = []
    for b in rows["blocks"]:
        s, e = _utc(b["start_time"]), _utc(b["end_time"])
        ls, le = s.astimezone(tz), e.astimezone(tz)
        key = f"block:{b['id']}"
        if ls.date() != le.date():
            review[key] = f"'{b['title']}' ends at or crosses midnight ({ls:%Y-%m-%d %H:%M} to {le:%Y-%m-%d %H:%M}); a session has one date and an end time of 00:00 reads as before its start, so it is left out"
            continue
        inside = [oid for oid, (os_, oe, _) in eligible.items() if os_ <= s and e <= oe]
        if not inside and b["kind"] not in NON_CME_KINDS and any(s < oe and os_ < e for os_, oe, _ in eligible.values()):
            review[key] = f"'{b['title']}' only partly lies inside a CME occurrence; marked not eligible"
        if b["kind"] in NON_CME_KINDS:
            inside = []
        session = {"date": fact(ls.strftime("%Y-%m-%d")), "start": fact(ls.strftime("%H:%M")), "end": fact(le.strftime("%H:%M")),
                   "topic": fact(norm(b["title"])), "cme_eligible": fact(bool(inside))}
        topics = [t for t in (b.get("topics") or []) if norm(t.get("speaker_name") or "")]
        names = {norm(t["speaker_name"]).casefold() for t in topics}
        if len(names) == 1:
            session["speaker"] = fact(norm(topics[0]["speaker_name"]))
            if quals := ", ".join(norm(topics[0][k]) for k in ("speaker_credential", "speaker_affiliation") if norm(topics[0].get(k) or "")):
                session["speaker_qualifications"] = fact(quals)
        elif len(names) > 1:
            review[key] = f"'{b['title']}' has {len(names)} speakers; a session lists one, so none are listed for it"
        items.append({"b": b, "session": session, "inside": inside, "span": (ls.date(), ls.hour * 60 + ls.minute, le.hour * 60 + le.minute)})
    # two eligible blocks that overlap would count an hour twice: both become not eligible and are named
    live = [i for i in items if i["inside"]]
    for x, y in ((x, y) for n, x in enumerate(live) for y in live[n + 1:]):
        if x["span"][0] == y["span"][0] and x["span"][1] < y["span"][2] and y["span"][1] < x["span"][2]:
            for i in (x, y):
                i["inside"] = []
                i["session"]["cme_eligible"] = fact(False)
            review[f"block:{y['b']['id']}"] = f"'{y['b']['title']}' overlaps '{x['b']['title']}', both CME eligible; neither is counted"
    sessions = []
    for n, i in enumerate(items):
        b = i["b"]
        for col, name in (("start_time", "start"), ("end_time", "end"), ("title", "topic")):
            lineage[f"sessions/{n}/{name}"] = [{"table": "agenda_blocks", "column": col, "row_id": b["id"], "audit_entry": _audit(rows, b["id"])}]
        lineage[f"sessions/{n}/cme_eligible"] = [{"table": "event_accreditation_occurrences", "column": "occurrence_id", "row_id": f"{a}:{o}", "audit_entry": _audit(rows, a)}
                                                 for oid in i["inside"] for a, o in eligible[oid][2]] or \
            [{"table": "agenda_blocks", "column": "kind" if b["kind"] in NON_CME_KINDS else "start_time", "row_id": b["id"], "audit_entry": NO_AUDIT}]
        sessions.append(i["session"])
    return sessions


def _hours(rows: dict, body_id: str, sessions: list[dict], cap: str | None, review: dict) -> dict:
    per_day: dict[str, int] = {}
    for s in sessions:
        if s["cme_eligible"]["value"]:
            a, b = (s[k]["value"] for k in ("start", "end"))
            per_day[s["date"]["value"]] = per_day.get(s["date"]["value"], 0) + int(b[:2]) * 60 + int(b[3:]) - int(a[:2]) * 60 - int(a[3:])
    computed = sum(Decimal(hours_text(m, cap)) for m in per_day.values())
    groups = [g for g in rows["groups"] if g["body_id"] == body_id]
    units = {g["unit"] for g in groups}
    stored = sum((max((Decimal(str(a["credit_value"])) for a in g["event_accreditations"]), default=Decimal(0)) for g in groups), Decimal(0))
    out = {"computed": str(computed), "stored": str(stored), "per_day": {d: hours_text(m, cap) for d, m in per_day.items()}, "unit": sorted(u or "hours" for u in units)}
    if not groups:
        review["hours"] = f"computed {computed} h from eligible sessions; the event has no accreditation for the chosen body"
    elif units - {None, "hours"}:
        review["hours"] = f"computed {computed} h; stored credit is in {sorted(u for u in units if u)}, not hours, so it can not be compared"
    elif computed != stored:
        review["hours"] = f"computed {computed} h from eligible sessions under the cap {cap}; stored credit is {stored}"
    return out


_utc = lambda t: datetime.fromisoformat(t)
