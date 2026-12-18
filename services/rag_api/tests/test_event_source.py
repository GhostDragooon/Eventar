"""event_source: the pure rules on hand-made rows, then the invariants as Hypothesis properties over events built through the real RPCs
(local stack only, 200 events at most). A counterexample Hypothesis finds goes into `COUNTEREXAMPLES` as a fixed `@example` so it stays a test."""

import atexit
import json
import os
import secrets
from decimal import ROUND_DOWN, Decimal
from pathlib import Path

import pytest
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from rag_api.forms import event_record, event_source

HKCP = "f2477ea5-f9fb-4d9e-b348-9aab1d70b52c"  # an arbitrary id for the pure tests; the integration tests use ctx(c)["hkcp"], the real one
MAPPING = json.loads(Path(event_source.__file__).with_name("mappings").joinpath("hkcp_cme_application_v1.json").read_text(encoding="utf-8"))
EV = "e0000000-0000-0000-0000-000000000001"


def block(i, start, end, kind="lecture", speaker=None):
    return {"id": f"b{i}", "title": f"Block {i}", "kind": kind, "start_time": start, "end_time": end,
            "topics": [{"title": "t", "speaker_name": speaker}] if speaker else []}


def rows(blocks, partners=1, credit="2", occurrences=None, groups=True, **ev):
    occ = occurrences if occurrences is not None else [{"id": "o1", "starts_at": "2031-03-01T02:00:00+00:00", "ends_at": "2031-03-01T10:00:00+00:00"}]
    grp = [{"id": "g1", "body_id": HKCP, "unit": "hours", "event_accreditations": [
        {"id": "a1", "credit_value": credit, "event_accreditation_occurrences": [{"occurrence_id": o["id"]} for o in occ]}]}] if groups else []
    event = {"id": EV, "title": "T", "timezone": "Asia/Hong_Kong", "venue_name": "V", "venue_address": "A", "co_organiser": None, "sponsor": None,
             "delivery_mode": "online", "learning_objectives": ["o"], "organized_by": [{"name": f"Soc {n}"} for n in range(partners)],
             "contact_title": None, "contact_name": "C", "contact_tel": "1", "contact_fax": None, "contact_email": "a@b.c",
             "submitter_name": "S", "submitter_post": "P", "submitter_organisation": "O", "attachments": "none"} | ev
    return {"event": event, "blocks": blocks, "occurrences": occ, "groups": grp, "audit": []}


T = lambda h, m=0: f"2031-03-01T{h:02d}:{m:02d}:00+00:00"


def test_organiser_is_exactly_one_entry():
    one = event_source.derive(rows([block(1, T(2), T(4))], partners=1), HKCP, "8")
    assert one["record"]["organiser"]["value"] == "Soc 0" and "organiser" not in one["review"]
    for n in (0, 2):
        out = event_source.derive(rows([block(1, T(2), T(4))], partners=n), HKCP, "8")
        assert out["record"] is None and "organiser" in out["review"]


def test_stored_credit_mismatch_goes_to_review_with_both_values():
    out = event_source.derive(rows([block(1, T(2), T(4))], credit="3"), HKCP, "8")
    assert out["hours"]["computed"] == "2.00"
    assert "computed 2" in out["review"]["hours"] and "stored credit is 3" in out["review"]["hours"]
    assert "hours" not in event_source.derive(rows([block(1, T(2), T(4))], credit="2"), HKCP, "8")["review"]


def test_cap_applies_per_day():
    out = event_source.derive(rows([block(1, T(2), T(10))], credit="8"), HKCP, "6")  # 8 h of sessions, cap 6
    assert out["hours"]["per_day"] == {"2031-03-01": "6.00"} and "stored credit is 8" in out["review"]["hours"]


def test_lineage_names_table_column_row_for_every_record_path():
    out = event_source.derive(rows([block(1, T(2), T(4), speaker="Dr A")]), HKCP, "8")
    for path in ("title", "mode", "objectives", "venue", "organiser", "contact.name", "attachments", "sessions/0/start", "sessions/0/cme_eligible"):
        assert out["lineage"][path][0].keys() == {"table", "column", "row_id", "audit_entry"}
    assert out["lineage"]["sessions/0/start"][0]["row_id"] == "b1"


def test_lineage_says_no_audit_record_never_null_and_finds_the_save_entry():
    r = rows([block(1, T(2), T(4))])
    out = event_source.derive(r, HKCP, "8")
    assert out["lineage"]["title"][0]["audit_entry"] == "no audit record" and out["lineage"]["sessions/0/start"][0]["audit_entry"] == "no audit record"
    r["audit"] = [{"id": "x1", "chain_seq": 1, "event_type": "event_details_updated", "subject_id": EV, "payload": {"fields": ["title"], "block_ids": ["b1"]}}]
    out = event_source.derive(r, HKCP, "8")
    assert out["lineage"]["title"][0]["audit_entry"]["id"] == "x1" and out["lineage"]["sessions/0/start"][0]["audit_entry"]["id"] == "x1"
    assert out["lineage"]["venue"][0]["audit_entry"] == "no audit record"  # this save did not change the venue
    assert not any(e["audit_entry"] is None for v in out["lineage"].values() for e in v)


def test_partial_overlap_overlap_and_midnight_are_named_not_counted():
    parts = [block(1, T(1), T(3)), block(2, T(5), T(7)), block(3, T(6), T(8)), block(4, T(15, 30), T(16, 30))]  # 4 crosses 00:00 HKT
    out = event_source.derive(rows(parts, occurrences=[{"id": "o1", "starts_at": T(2), "ends_at": T(9)}]), HKCP, "8")
    flags = {s["topic"]["value"]: s["cme_eligible"]["value"] for s in out["record"]["sessions"]}
    assert flags == {"Block 1": False, "Block 2": False, "Block 3": False}  # 1 starts before the occurrence; 2 and 3 overlap
    assert "block:b4" in out["review"] and "block:b1" in out["review"] and "block:b3" in out["review"]


# ---------------------------------------------------------------------------------------------------- properties over real events
LOCAL = os.environ.get("SUPABASE_SERVICE_ROLE_KEY", "unit-test-placeholder") != "unit-test-placeholder"

WINDOW = 1080  # minutes: 08:00 HKT to 02:00 HKT the next day; local midnight is offset 960
MIDNIGHT = 960
NAMES = ["Dr. Alex Alpha", "dr. alex  alpha", " Dr. Blair Beta", "Dr. Blair Beta ", "Dr. Casey Gamma"]
KINDS = ["lecture", "lecture", "lecture", "workshop", "break", "transition"]


@st.composite
def specs(draw):
    n = draw(st.integers(1, 3))
    cuts = sorted(draw(st.lists(st.integers(0, WINDOW // 30).map(lambda k: k * 30), min_size=2 * n, max_size=2 * n, unique=True)))
    occs = list(zip(cuts[::2], cuts[1::2]))
    blocks = []
    for _ in range(draw(st.integers(1, 5))):
        s = draw(st.integers(0, WINDOW // 30 - 1)) * 30
        blocks.append((s, min(WINDOW, s + draw(st.sampled_from([30, 60, 90, 150, 240]))), draw(st.sampled_from(KINDS)), draw(st.one_of(st.none(), st.sampled_from(NAMES)))))
    return {"occs": occs, "blocks": blocks, "hkcp": draw(st.sets(st.integers(0, len(occs) - 1))), "hkam": draw(st.sets(st.integers(0, len(occs) - 1))),
            "credit": draw(st.sampled_from(["1", "2", "3", "6.5"])), "cap": draw(st.sampled_from([None, "2", "8"]))}


def oracle(spec):
    """From the spec alone: (eligible block indexes, hours under the cap), written without the mapper's code."""
    ok = set()
    for i, (s, e, kind, _) in enumerate(spec["blocks"]):
        if kind in ("break", "transition") or s < MIDNIGHT <= e:
            continue
        if any(spec["occs"][o][0] <= s and e <= spec["occs"][o][1] for o in spec["hkcp"]):
            ok.add(i)
    clash = {i for i in ok for j in ok if i != j and (spec["blocks"][i][0] < MIDNIGHT) == (spec["blocks"][j][0] < MIDNIGHT)
             and spec["blocks"][i][0] < spec["blocks"][j][1] and spec["blocks"][j][0] < spec["blocks"][i][1]}
    ok -= clash
    day = {}
    for i in ok:
        s, e = spec["blocks"][i][:2]
        day[s < MIDNIGHT] = day.get(s < MIDNIGHT, 0) + e - s
    cap = Decimal(spec["cap"]) if spec["cap"] else None
    q = lambda m: (min(Decimal(m) / 60, cap) if cap else Decimal(m) / 60).quantize(Decimal("0.01"), ROUND_DOWN)
    return ok, sum((q(m) for m in day.values()), Decimal(0))


# A spec Hypothesis shrank to a failure is pasted here and runs as a fixed example forever.
# 1: a block ending exactly at local midnight. The record's HH:MM end can not say 24:00, so it is refused and named (the first oracle had counted it).
COUNTEREXAMPLES: list[dict] = [
    {"occs": [(0, 300)], "blocks": [(0, 240, "lecture", None)], "hkcp": {0}, "hkam": set(), "credit": "2", "cap": "2"},  # 4 h in one day under a 2 h cap
    {"occs": [(0, 960)], "blocks": [(720, 960, "lecture", None)], "hkcp": {0}, "hkam": set(), "credit": "1", "cap": None},
]


_ctx: dict = {}


def ctx(c):
    """Fixtures the integration tests make themselves: an active organiser_admin staff row (random email, removed at exit) and the HKCP body id, looked up by short name
    because every `supabase db reset` gives the body a new id."""
    from rag_api import postgrest
    if not _ctx:
        staff = postgrest.send(c, "POST", "/rest/v1/staff", headers={"Prefer": "return=representation"}, json={
            "email": f"test-{secrets.token_hex(4)}@rls-test.invalid", "full_name": "test organiser", "role": "organiser_admin",
            "organisation_id": "00000000-0000-0000-0000-000000000001", "status": "active"})[0]["id"]
        hkcp = postgrest.send(c, "GET", "/rest/v1/accrediting_bodies", params={"short_name": "eq.HKCP", "select": "id"})[0]["id"]
        _ctx.update(staff=staff, hkcp=hkcp)

        def remove():
            from rag_api.privileged.client import privileged_client
            with privileged_client() as k:
                k.delete(f"/rest/v1/staff?id=eq.{staff}")
        atexit.register(remove)
    return _ctx


def _rpc(c, name, **p):
    from rag_api import postgrest
    return postgrest.send(c, "POST", f"/rest/v1/rpc/{name}", json=p)


def build(c, staff, spec, year=2031):
    from datetime import UTC, datetime, timedelta

    from rag_api import postgrest
    base = datetime(year, 3, 1, 0, 0, tzinfo=UTC)  # 08:00 HKT = 00:00 UTC
    at = lambda m: (base + timedelta(minutes=m)).isoformat()
    ev = postgrest.send(c, "POST", "/rest/v1/events", headers={"Prefer": "return=representation"}, json={
        "title": "Property fixture", "start_time": at(0), "end_time": at(WINDOW), "timezone": "Asia/Hong_Kong", "venue_name": "V", "venue_address": "1 Road",
        "city": "HK", "country": "HK", "latitude": 22.3, "longitude": 114.1, "created_by": staff, "organisation_id": "00000000-0000-0000-0000-000000000001",
        "organized_by": [{"name": "Soc", "url": None}]})[0]
    eid = ev["id"]
    try:
        _fill(c, staff, spec, eid, at)
    except BaseException:
        c.delete(f"/rest/v1/events?id=eq.{eid}")
        raise
    return eid


def _fill(c, staff, spec, eid, at):
    from rag_api import postgrest
    _rpc(c, "set_event_submission_details", p_event_id=eid, p_actor_override=staff, p_details={
        "delivery_mode": "online", "learning_objectives": ["o"], "contact_name": "C", "contact_tel": "1", "contact_email": "a@b.c",
        "submitter_name": "S", "submitter_post": "P", "submitter_organisation": "O", "attachments": "none"})
    default = postgrest.send(c, "GET", "/rest/v1/event_occurrences", params={"event_id": f"eq.{eid}", "select": "id"})[0]["id"]
    ids = []
    for n, (s, e) in enumerate(spec["occs"]):
        if n == 0:
            ids.append(_rpc(c, "update_event_occurrence", p_occurrence_id=default, p_starts_at=at(s), p_ends_at=at(e), p_actor_override=staff)["id"])
        else:
            ids.append(_rpc(c, "add_event_occurrence", p_event_id=eid, p_starts_at=at(s), p_ends_at=at(e), p_actor_override=staff)["id"])
    for n, (s, e, kind, who) in enumerate(spec["blocks"]):
        postgrest.send(c, "POST", "/rest/v1/agenda_blocks", json={"event_id": eid, "start_time": at(s), "end_time": at(e), "kind": kind, "title": f"b{n}",
                                                                   "display_order": n, "topics": [{"title": "t", "speaker_name": who}] if who else []})
    hkcp = ctx(c)["hkcp"]
    other = postgrest.send(c, "GET", "/rest/v1/organisation_body_authorisations", params={"organisation_id": "eq.00000000-0000-0000-0000-000000000001", "body_id": f"neq.{hkcp}", "status": "eq.active", "select": "body_id", "limit": "1"})[0]["body_id"]
    for body, links in ((hkcp, spec["hkcp"]), (other, spec["hkam"])):
        if not links:
            continue
        g = _rpc(c, "add_event_accreditation_group", p_event_id=eid, p_body_id=body, p_category_code=None, p_unit="hours", p_award_scheme="explicit_schedule", p_actor_override=staff)
        a = _rpc(c, "add_event_accreditation_row", p_group_id=g["id"], p_credit_value=spec["credit"], p_actor_override=staff)
        for o in sorted(links):
            _rpc(c, "link_accreditation_occurrence", p_accreditation_id=a["id"], p_occurrence_id=ids[o], p_actor_override=staff)


@pytest.mark.skipif(not LOCAL, reason="needs the local Supabase stack (SUPABASE_SERVICE_ROLE_KEY)")
@pytest.mark.integration
@settings(max_examples=200, deadline=None, suppress_health_check=list(HealthCheck), derandomize=False)
@given(specs())
def test_invariants_hold_for_events_built_through_the_rpcs(spec):
    _check(spec)


@pytest.mark.skipif(not LOCAL, reason="needs the local Supabase stack (SUPABASE_SERVICE_ROLE_KEY)")
@pytest.mark.integration
@pytest.mark.parametrize("spec", COUNTEREXAMPLES)
def test_fixed_counterexamples(spec):
    _check(spec)


def _check(spec):
    from rag_api import postgrest
    from rag_api.privileged.client import privileged_client
    with privileged_client() as c:
        k = ctx(c)
        eid = build(c, k["staff"], spec)
        try:
            out = event_source.derive(event_source.read_rows(c, eid), k["hkcp"], spec["cap"])
        finally:
            c.delete(f"/rest/v1/events?id=eq.{eid}")
    ok, hours = oracle(spec)
    sessions = out["record"]["sessions"] if out["record"] else []
    by_title = {s["topic"]["value"]: s for s in sessions}
    # 1. hours equal the capped eligible minutes, and a stored credit that differs is in review with both numbers
    assert Decimal(out["hours"]["computed"]) == hours
    if spec["hkcp"]:
        assert ("hours" in out["review"]) == (Decimal(spec["credit"]) != hours)
        if "hours" in out["review"]:
            assert str(hours) in out["review"]["hours"] and spec["credit"] in out["review"]["hours"]
    # 2. no two eligible sessions overlap
    if out["record"]:
        assert event_record.problems(out["record"]) == []
    # 3. only the oracle's blocks are eligible: other-body occurrences and breaks never count
    assert {t for t, s in by_title.items() if s["cme_eligible"]["value"]} == {f"b{i}" for i in ok}
    # 4. a block across local midnight is refused and named, never listed
    for i, (s, e, _, _) in enumerate(spec["blocks"]):
        if s < MIDNIGHT <= e:
            assert f"b{i}" not in by_title and any(k.startswith("block:") and f"'b{i}'" in v for k, v in out["review"].items())
    # 5. a speaker who appears more than once, in any spelling, is one person on the form
    if out["record"]:
        dossier, _, _ = event_record.to_dossier(out["record"], MAPPING)
        got = [k for k in (MAPPING["speakers"]["name"].format(n=n) for n in range(1, MAPPING["speakers"]["max"] + 1)) if k in dossier]
        want = {" ".join(spec["blocks"][i][3].split()).casefold() for i in ok if spec["blocks"][i][3]}
        assert len(got) == min(len(want), MAPPING["speakers"]["max"])


def test_lineage_cites_the_audit_entry_even_when_the_caller_cannot_read_audit_events(monkeypatch):
    """A signed-in organiser reads no audit_events (staff-only policy): the read must not go through their client, or every field would claim "no audit record"."""
    from contextlib import contextmanager

    seen = []

    def send(client, method, path, **kw):
        seen.append((client, path))
        if "audit_events" in path:
            return [] if client == "user" else [{"id": "a1", "chain_seq": 1, "event_type": "event_created", "subject_type": "event", "subject_id": "e", "payload": {"fields": ["title"]}}]
        return [{"id": "e"}] if path.endswith("/events") else []

    @contextmanager
    def svc():
        yield "service"

    monkeypatch.setattr(event_source.postgrest, "send", send)
    monkeypatch.setattr(event_source, "privileged_client", svc)
    rows = event_source.read_rows("user", "e")
    assert [a["id"] for a in rows["audit"]] == ["a1"]
    assert all(c == "user" for c, p in seen if "audit_events" not in p)
