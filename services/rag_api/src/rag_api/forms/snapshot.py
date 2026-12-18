"""An immutable snapshot of what an accreditor's form was generated from (table `event_application_snapshots`, migration 20261218040000).
`generate` derives the record from the event tables, fills the form from that record alone (no model), and stores the record, lineage, review list, hours,
the contract / rules / mapping versions, the sha256 of the canonical record and the sha256 of the DOCX. `regenerate` reads ONLY the stored record and must give
the same DOCX bytes. `drift` derives the record again from the live rows and names every record path whose value differs from the snapshot."""

import hashlib
import json
import tempfile
from pathlib import Path

from rag_api import postgrest
from rag_api.forms import e2e, event_source
from rag_api.privileged.client import privileged_client

RULES = Path(__file__).with_name("rules")
CONTRACT = e2e.CONTRACTS / "hkcp_cme_application_v1.json"
FORM = e2e.SERVICE / "forms-private" / "hkcp_cme_application_v1" / "HKCP_CME_Application_Form.docx"
CORPUS = e2e.REPO / "scratch-demo" / "rag-corpus"


class SnapshotChanged(ValueError):
    """The files a snapshot is built from changed, or the bytes differ: the one error that means "this snapshot can no longer be rebuilt"."""


sha = lambda b: hashlib.sha256(b).hexdigest()
canon = lambda o: json.dumps(o, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()


def rules_for(short_name: str) -> Path:
    """The rule config whose `body` is this accrediting body's short name; none means this form is not built for the body."""
    for p in sorted(RULES.glob("*.json")):
        if json.loads(p.read_text(encoding="utf-8"))["body"] == short_name.casefold():
            return p
    raise ValueError(f"no rules for accrediting body {short_name!r}")


def fill(record: dict, rules_path: Path, work: Path) -> tuple[bytes, dict]:
    """The form filled from one record. Deterministic: the same record and files give the same bytes."""
    rec = work / "record.json"
    rec.write_bytes(canon(record))  # sorted keys, so a record read back from jsonb fills exactly as the derived one did
    r = e2e.run(rules_path, None, CONTRACT, FORM, CORPUS, work / "out", record_path=rec)
    return (work / "out" / r["filled_file"]).read_bytes(), r


def derive_live(client, event_id: str, body_id: str) -> tuple[dict, Path]:
    body = postgrest.send(client, "GET", "/rest/v1/accrediting_bodies", params={"id": f"eq.{body_id}", "select": "short_name"})
    if not body:
        raise postgrest.PgError("P0002", False, f"accrediting body {body_id} not found")
    rules = rules_for(body[0]["short_name"])
    cap = json.loads(rules.read_text(encoding="utf-8"))["daily_cap_hours"]
    return event_source.derive(event_source.read_rows(client, event_id), body_id, cap), rules


def generate(client, event_id: str, body_id: str, actor: str) -> dict:
    """Store a snapshot. `client` is the caller's, so RLS limits what is read. The write goes through the service role with `actor` (the verified caller's
    staff id), so the RPC's organisation gate applies to that person. A required value missing, or a form that fails its own checks, stores nothing."""
    d, rules = derive_live(client, event_id, body_id)
    if d["record"] is None:
        return {"snapshot": None, "review": d["review"]}
    with tempfile.TemporaryDirectory() as w:
        docx, report = fill(d["record"], rules, Path(w))
    if not report["verified"]:  # a form that failed its own checks is never stored or served
        return {"snapshot": None, "review": d["review"], "unverified": [k for k, v in report["checks"].items() if v is not True]}
    with privileged_client() as svc:  # service role only: the caller (verified upstream) is the actor, so the RPC's organisation gate applies to them
        row = postgrest.send(svc, "POST", "/rest/v1/rpc/create_event_application_snapshot", json={
            "p_event_id": event_id, "p_body_id": body_id, "p_contract_version": report["contract_version"], "p_rules_version": report["rules_version"],
            "p_mapping_version": report["record"]["mapping_version"], "p_record": d["record"], "p_lineage": d["lineage"], "p_review": d["review"], "p_hours": d["hours"],
            "p_record_sha256": sha(canon(d["record"])), "p_output_sha256": sha(docx), "p_actor_override": actor})
    return {"snapshot": row, "review": d["review"], "verified": report["verified"], "complete": report["complete"], "docx": docx}


def regenerate(client, snapshot_id: str) -> bytes:
    """The DOCX again, from the stored record only. Raises when the files it is built from changed or the bytes differ: a snapshot never silently drifts."""
    row = postgrest.send(client, "GET", "/rest/v1/event_application_snapshots", params={"id": f"eq.{snapshot_id}", "select": "*"})
    if not row:
        raise postgrest.PgError("P0002", False, f"snapshot {snapshot_id} not found")
    s = row[0]
    if sha(canon(s["record"])) != s["record_sha256"]:
        raise SnapshotChanged("the stored record no longer matches its hash")
    body = postgrest.send(client, "GET", "/rest/v1/accrediting_bodies", params={"id": f"eq.{s['body_id']}", "select": "short_name"})
    if not body:
        raise postgrest.PgError("P0002", False, f"accrediting body {s['body_id']} not found")
    with tempfile.TemporaryDirectory() as w:
        docx, report = fill(s["record"], rules_for(body[0]["short_name"]), Path(w))
    stored = (s["contract_version"], s["rules_version"], s["mapping_version"])
    now = (report["contract_version"], report["rules_version"], report["record"]["mapping_version"])
    if stored != now:
        raise SnapshotChanged(f"the contract, rules or mapping changed since the snapshot (stored {stored}, now {now}); the form cannot be rebuilt byte for byte")
    if sha(docx) != s["output_sha256"]:
        raise SnapshotChanged("regenerated bytes differ from the stored output hash")
    return docx


def flat(o, path=""):
    """Leaf paths of a record, so a difference can be named."""
    if isinstance(o, dict):
        for k, v in o.items():
            yield from flat(v, f"{path}.{k}" if path else k)
    elif isinstance(o, list):
        for i, v in enumerate(o):
            yield from flat(v, f"{path}[{i}]")
    else:
        yield path, o


def drift(client, snapshot_id: str) -> list[str]:
    """Record paths that differ between the snapshot and a fresh derivation from the live rows. Empty: the hashes match. A record that can no longer be derived
    (a required value now missing) names `record`."""
    row = postgrest.send(client, "GET", "/rest/v1/event_application_snapshots", params={"id": f"eq.{snapshot_id}", "select": "event_id,body_id,record,record_sha256"})
    if not row:
        raise postgrest.PgError("P0002", False, f"snapshot {snapshot_id} not found")
    s = row[0]
    live = derive_live(client, s["event_id"], s["body_id"])[0]["record"]
    if live is None:
        return ["record"]
    if sha(canon(live)) == s["record_sha256"]:
        return []
    a, b = dict(flat(s["record"])), dict(flat(live))
    gone = object()  # a missing key is not the same as None, and 1 is not True or 1.0
    paths = sorted({k.removesuffix(".value") for k in a.keys() | b.keys() if (type(a.get(k, gone)), a.get(k, gone)) != (type(b.get(k, gone)), b.get(k, gone))})
    return paths or ["record"]  # the hashes differ, so something did, even if no leaf shows it
