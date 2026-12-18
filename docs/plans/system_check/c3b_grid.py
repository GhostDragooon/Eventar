"""C3b: 4 callers x every route, each cell has an expected status written here BEFORE the run (derived from api.py, routers, RLS function bodies).
Callers: none (no Authorization header), plain (signed-in user, no staff row), admin (organiser_admin), staff (eventar_staff).
usage: c3b_grid.py <state.json> <evidence_dir>   run from services/rag_api with the API on :8100 (ingest worker NOT running) and the 3 SUPABASE_* variables."""
import base64, json, os, secrets, subprocess, sys
from pathlib import Path
import httpx

STATE, EVID = Path(sys.argv[1]), Path(sys.argv[2]); SVC = Path.cwd(); HERE = Path(__file__).resolve().parent; PY = str(SVC / ".venv/bin/python"); B = "http://127.0.0.1:8100"
tok = lambda n: subprocess.run([PY, str(HERE / "fixtures.py"), "token", str(STATE), n], capture_output=True, text=True, check=True).stdout.strip()
H = {"none": {}, "plain": {"Authorization": "Bearer " + tok("plain")}, "admin": {"Authorization": "Bearer " + tok("admin")}, "staff": {"Authorization": "Bearer " + tok("staff")}}
# route -> (expected status for none, plain, admin, staff)
EXP = {
 "GET /health": (200, 200, 200, 200),
 "GET /whoami": (401, 403, 200, 200),
 "POST /documents": (401, 403, 403, 201),
 "POST /document_versions/{v}/approve": (401, 403, 403, 200),
 "POST /documents/{v}/processing_jobs": (401, 403, 403, 202),
 "GET /processing_jobs/{j}": (401, 403, 404, 200),   # admin: rag_can_read_document needs is_eventar_staff or body_admin, so RLS hides the row
 "POST /processing_jobs/{j}/retry": (401, 403, 403, 409),   # job is queued, not failed: JOB_STATE
 "POST /processing_jobs/{j}/cancel": (401, 403, 403, 200),
 "POST /retrieve": (401, 403, 403, 200),
 "POST /events/{e}/application-snapshots": (401, 403, 200, 200),
 "GET /application-snapshots/{s}/docx": (401, 403, 200, 200),
 "GET /application-snapshots/{s}/drift": (401, 403, 200, 200),
}
C = httpx.Client(timeout=300); ids = {}
pdf = b"%PDF-1.4\n" + secrets.token_hex(8).encode(); ver = "sc-" + secrets.token_hex(3)
ev = subprocess.run([PY, "-c", """
import json, sys
sys.path[:0] = ['.', 'src']
import tests.test_event_source as T
from rag_api import postgrest
from rag_api.privileged.client import privileged_client
with privileged_client() as c:
    hk = postgrest.send(c, 'GET', '/rest/v1/accrediting_bodies', params={'short_name': 'eq.HKCP', 'select': 'id'})[0]['id']; T.HKCP = hk
    staff = postgrest.send(c, 'GET', '/rest/v1/staff', params={'role': 'eq.organiser_admin', 'status': 'eq.active', 'select': 'id', 'limit': '1'})[0]['id']
    print(json.dumps({'event': T.build(c, staff, {'occs': [(0, 300)], 'blocks': [(0, 120, 'lecture', 'Dr Alpha')], 'hkcp': {0}, 'hkam': set(), 'credit': '2', 'cap': '8'}, year=2027), 'body': hk}))
"""], cwd=SVC, env={**os.environ, "PYTHONPATH": "src"}, capture_output=True, text=True)
info = json.loads(ev.stdout.strip().splitlines()[-1]); ids["e"] = info["event"]
snap = C.post(f"{B}/events/{ids['e']}/application-snapshots", json={"body_id": info["body"]}, headers=H["admin"]).json(); ids["s"] = snap["snapshot_id"]
ids["v"] = ids["j"] = "00000000-0000-4000-8000-000000000000"   # placeholders for callers that stop at auth
def call(route, who):
    m, p = route.split(" ", 1); url = B + p.format(**ids); kw = {}
    if route == "POST /documents": kw = {"params": {"filename": "x.pdf", "body_short_name": "HKAM", "family": "body_rule_source", "declared_version": ver}, "content": pdf, "headers": {**H[who], "Content-Type": "application/octet-stream"}}
    elif route.endswith("/approve"): kw = {"json": {"approval_basis": "system check"}, "headers": H[who]}
    elif route == "POST /retrieve": kw = {"json": {"query": "How long is one HKCP CME/CPD cycle?", "use_case": "rule_lookup", "document_families": ["body_rule_source"]}, "headers": H[who]}
    elif route.endswith("application-snapshots") and m == "POST": kw = {"json": {"body_id": info["body"]}, "headers": H[who]}
    else: kw = {"headers": H[who]}
    r = C.request(m, url, **kw)
    if who == "staff" and route == "POST /documents": ids["v"] = r.json().get("document_version_id", ids["v"])
    if who == "staff" and route.endswith("/processing_jobs") and m == "POST": ids["j"] = r.json().get("job_id", ids["j"])
    return r.status_code
order = list(EXP); cells = []; bad = []
for route in order:
    for i, who in enumerate(("none", "plain", "admin", "staff")):
        got = call(route, who); cells.append({"route": route, "caller": who, "expected": EXP[route][i], "got": got})
        if got != EXP[route][i]: bad.append(cells[-1])
(EVID / "C3b_cells.json").write_text(json.dumps(cells, indent=1)); print(len(cells), "cells,", len(bad), "mismatches"); [print("MISMATCH", b) for b in bad]
sys.exit(1 if bad else 0)
