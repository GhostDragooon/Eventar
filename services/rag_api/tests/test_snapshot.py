"""Snapshots against the local stack: generate stores one, regeneration from the stored record is byte identical, drift names the changed field, the row is immutable."""

import pytest

from rag_api import postgrest
from rag_api.forms import snapshot
from rag_api.privileged.client import privileged_client
from tests.test_event_source import HKCP, LOCAL, build

pytestmark = [pytest.mark.integration, pytest.mark.skipif(not LOCAL or not snapshot.FORM.exists(), reason="needs the local Supabase stack and the private HKCP form")]
SPEC = {"occs": [(0, 300)], "blocks": [(0, 120, "lecture", "Dr Alpha")], "hkcp": {0}, "hkam": set(), "credit": "2", "cap": "8"}


def test_snapshot_regenerates_byte_identical_and_drift_names_the_change():
    with privileged_client() as c:
        staff = postgrest.send(c, "GET", "/rest/v1/staff", params={"role": "eq.organiser_admin", "status": "eq.active", "select": "id", "limit": "1"})[0]["id"]
        eid = build(c, staff, SPEC, year=2027)
        try:
            got = snapshot.generate(c, eid, HKCP, staff)
            assert got["snapshot"], (got.get("review"), got.get("unverified"))
            sid = got["snapshot"]["id"]
            assert got["snapshot"]["output_sha256"] == snapshot.sha(got["docx"])
            assert snapshot.regenerate(c, sid) == got["docx"]
            assert snapshot.drift(c, sid) == []
            # a live edit: drift names the field, and the stored record still rebuilds the same bytes
            postgrest.send(c, "PATCH", "/rest/v1/events", params={"id": f"eq.{eid}"}, json={"venue_name": "Another hall"})
            assert snapshot.drift(c, sid) == ["venue"]
            assert snapshot.regenerate(c, sid) == got["docx"]
            # immutable: not even the service role changes or removes a snapshot
            for method, kw in (("PATCH", {"json": {"rules_version": "x"}}), ("DELETE", {})):
                with pytest.raises(postgrest.PgError) as e:
                    postgrest.send(c, method, "/rest/v1/event_application_snapshots", params={"id": f"eq.{sid}"}, **kw)
                assert e.value.code == "42501"
        finally:
            c.delete(f"/rest/v1/events?id=eq.{eid}")


def test_no_snapshot_while_a_required_value_is_missing():
    with privileged_client() as c:
        staff = postgrest.send(c, "GET", "/rest/v1/staff", params={"role": "eq.organiser_admin", "status": "eq.active", "select": "id", "limit": "1"})[0]["id"]
        eid = build(c, staff, SPEC, year=2027)
        try:
            postgrest.send(c, "PATCH", "/rest/v1/events", params={"id": f"eq.{eid}"}, json={"organized_by": []})
            out = snapshot.generate(c, eid, HKCP, staff)
            assert out["snapshot"] is None and "organiser" in out["review"]
            assert postgrest.send(c, "GET", "/rest/v1/event_application_snapshots", params={"event_id": f"eq.{eid}", "select": "id"}) == []
        finally:
            c.delete(f"/rest/v1/events?id=eq.{eid}")


def test_endpoints_refuse_a_role_outside_the_organiser_roles(monkeypatch):
    from fastapi.testclient import TestClient

    from rag_api import api
    from rag_api.auth.membership import Staff
    from rag_api.main import app
    monkeypatch.setattr(api, "verify_token", lambda _t: {"sub": "u", "email": "a@b.c"})
    monkeypatch.setattr(api, "resolve_staff", lambda _t, _c: Staff(id=HKCP, role="attendee", organisation_id=HKCP))
    r = TestClient(app).post("/events/00000000-0000-0000-0000-000000000001/application-snapshots", json={"body_id": HKCP}, headers={"Authorization": "Bearer t.t.t"})
    assert r.status_code == 403


def test_drift_tells_none_from_missing_and_true_from_one(monkeypatch):
    rec = {"a": {"value": None}, "b": {"value": True}, "c": {"value": 1}}
    stored = {"event_id": "e", "body_id": "b", "record": rec, "record_sha256": snapshot.sha(snapshot.canon(rec))}
    for live in ({"a": {}, "b": {"value": True}, "c": {"value": 1}}, {"a": {"value": None}, "b": {"value": 1}, "c": {"value": 1}}, {"a": {"value": None}, "b": {"value": True}, "c": {"value": 1.0}}):
        monkeypatch.setattr(snapshot.postgrest, "send", lambda *_a, **_k: [stored])
        monkeypatch.setattr(snapshot, "derive_live", lambda *_a, live=live: ({"record": live}, None))
        assert snapshot.drift(None, "s") != []


def test_only_a_changed_snapshot_is_a_409_and_a_failed_check_stores_nothing(monkeypatch):
    from fastapi.testclient import TestClient

    from rag_api import api
    from rag_api.auth.membership import Staff
    from rag_api.main import app
    monkeypatch.setattr(api, "verify_token", lambda _t: {"sub": "u", "email": "a@b.c"})
    monkeypatch.setattr(api, "resolve_staff", lambda _t, _c: Staff(id=HKCP, role="organiser_admin", organisation_id=HKCP))
    h, c = {"Authorization": "Bearer t.t.t"}, TestClient(app)
    url = f"/application-snapshots/{HKCP}/docx"
    monkeypatch.setattr(snapshot, "regenerate", lambda *_a, **_k: (_ for _ in ()).throw(snapshot.SnapshotChanged("x")))
    assert c.get(url, headers=h).status_code == 409
    monkeypatch.setattr(snapshot, "regenerate", lambda *_a, **_k: (_ for _ in ()).throw(ValueError("no rules")))
    assert c.get(url, headers=h).status_code == 400
    monkeypatch.setattr(snapshot, "derive_live", lambda *_a: ({"record": {"t": 1}, "review": {}}, None))
    monkeypatch.setattr(snapshot, "fill", lambda *_a, **_k: (b"x", {"verified": False, "checks": {"rendered": False}}))
    out = snapshot.generate(None, "e", "b", actor="a")
    assert out["snapshot"] is None and out["unverified"] == ["rendered"]
