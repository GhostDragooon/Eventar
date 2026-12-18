"""C3c: job transitions on the running stack. Every observed (from -> to) must be in ALLOWED; every case has an expected outcome written here.
usage: c3c_jobs.py <state.json> <evidence_dir>  (from services/rag_api, API on :8100, ingest worker stopped, 3 SUPABASE_* variables)"""
import json, os, secrets, subprocess, sys
from pathlib import Path
import httpx

STATE, EVID = Path(sys.argv[1]), Path(sys.argv[2]); SVC = Path.cwd(); HERE = Path(__file__).resolve().parent; PY = str(SVC / ".venv/bin/python"); B = "http://127.0.0.1:8100"
U, K = os.environ["SUPABASE_URL"], os.environ["SUPABASE_SERVICE_ROLE_KEY"]
tok = subprocess.run([PY, str(HERE / "fixtures.py"), "token", str(STATE), "staff"], capture_output=True, text=True, check=True).stdout.strip(); AH = {"Authorization": "Bearer " + tok}
SH = {"apikey": K, "Authorization": "Bearer " + K, "Content-Type": "application/json"}
C = httpx.Client(timeout=120)
ALLOWED = {("queued", "parsing"), ("parsing", "queued"), ("parsing", "processing_failed"), ("parsing", "qc_failed"), ("queued", "cancelled"), ("parsing", "cancelled"),
           ("processing_failed", "queued"), ("qc_failed", "queued"), ("cancelled", "queued"), ("parsing", "parsed"), ("parsed", "chunking"), ("chunking", "chunked"), ("chunked", "embedding"), ("embedding", "indexed")}
cases, seen = [], []
def rpc(name, **p): r = C.post(f"{U}/rest/v1/rpc/{name}", headers=SH, json=p); return r.status_code, (r.json() if r.content else None)
def job(jid): return C.get(f"{U}/rest/v1/processing_jobs", headers=SH, params={"id": f"eq.{jid}", "select": "processing_status,attempt_count,maximum_attempts,cancel_requested_at,error_code"}).json()[0]
def track(jid, prev):
    now = job(jid)["processing_status"]
    if now != prev: seen.append((prev, now, jid))
    return now
def case(name, expected, got): cases.append({"case": name, "expected": expected, "got": got, "ok": expected == got}); print(("PASS " if expected == got else "FAIL ") + name, got, flush=True)
def new_version():
    pdf = b"%PDF-1.4\n" + secrets.token_hex(12).encode()
    r = C.post(B + "/documents", headers={**AH, "Content-Type": "application/octet-stream"}, content=pdf, params={"filename": "x.pdf", "body_short_name": "HKAM", "family": "body_rule_source", "declared_version": "sc-" + secrets.token_hex(3)}).json()
    vid = r["document_version_id"]; C.post(f"{B}/document_versions/{vid}/approve", headers=AH, json={"approval_basis": "system check"}); return vid
def enqueue(vid, key=None):
    r = C.post(f"{B}/documents/{vid}/processing_jobs", headers={**AH, **({"Idempotency-Key": key} if key else {})}); return r.status_code, r.json()
def claim(vid, worker="sc-w1"):
    st, rows = rpc("rag_claim_processing_job", p_worker_id=worker, p_worker_version="sc", p_parser_policy_version="sc", p_chunk_version="sc", p_job_type="ingest", p_lease_seconds=60, p_document_version_id=vid)
    return rows[0]["job_id"] if st == 200 and rows else None
def make_due(jid):  # time travel needs the owner role: service_role has no UPDATE on next_attempt_at (C3a), as it should not
    subprocess.run(["/opt/homebrew/opt/libpq/bin/psql", "postgresql://postgres:postgres@127.0.0.1:54322/postgres", "-qAt", "-c", f"update processing_jobs set next_attempt_at = '2000-01-01' where id = '{jid}'"], check=True, env={**os.environ, "PGPASSWORD": "postgres"})
def refused(name, **p):  # SQLSTATE the RPC raised
    st, body = rpc(name, **p); return body.get("code") if isinstance(body, dict) else st

# 1. max attempts: maximum_attempts failures end in processing_failed and nothing claims it again
v = new_version(); st, j = enqueue(v); jid = j["job_id"]; prev = "queued"; case("enqueue returns 202 queued", (202, "queued"), (st, j["processing_status"]))
mx = job(jid)["maximum_attempts"]; last = None
for n in range(mx):
    make_due(jid); c = claim(v); prev = track(jid, prev)
    if c != jid: last = ("claim failed at attempt", n + 1); break
    st, to = rpc("rag_fail_processing_job", p_job_id=jid, p_worker_id="sc-w1", p_error_code="SC_FAIL", p_error_detail_redacted="x", p_retriable=True); prev = track(jid, prev); last = to
case(f"max attempts ({mx}): last retriable failure ends processing_failed", "processing_failed", last)
case("max attempts: attempt_count equals maximum_attempts", mx, job(jid)["attempt_count"])
make_due(jid); case("max attempts: a failed job cannot be claimed", None, claim(v))
case("fail on an already failed job refused (SQLSTATE 55000)", "55000", refused("rag_fail_processing_job", p_job_id=jid, p_worker_id="sc-w1", p_error_code="SC_FAIL", p_error_detail_redacted="x", p_retriable=True))
# 2. retry from failed through the API
r = C.post(f"{B}/processing_jobs/{jid}/retry", headers=AH); prev = track(jid, prev); case("retry from processing_failed via API", (200, "queued", mx + 3), (r.status_code, job(jid)["processing_status"], job(jid)["maximum_attempts"]))
r = C.post(f"{B}/processing_jobs/{jid}/retry", headers=AH); case("retry on a queued job refused", (409, "JOB_STATE"), (r.status_code, r.json().get("error")))
# 3. cancel during processing: stays held until the worker finishes it
make_due(jid); c = claim(v); prev = track(jid, prev); r = C.post(f"{B}/processing_jobs/{jid}/cancel", headers=AH)
case("cancel while processing: accepted, status unchanged, flag set", (200, "parsing", True), (r.status_code, job(jid)["processing_status"], job(jid)["cancel_requested_at"] is not None))
case("finish by a different worker refused (SQLSTATE 55000)", "55000", refused("rag_finish_cancelled_job", p_job_id=jid, p_worker_id="someone-else"))
st, _ = rpc("rag_finish_cancelled_job", p_job_id=jid, p_worker_id="sc-w1"); prev = track(jid, prev); case("worker finishes the cancelled job", "cancelled", job(jid)["processing_status"])
r = C.post(f"{B}/processing_jobs/{jid}/cancel", headers=AH); case("cancel on a cancelled job refused", (409, "JOB_STATE"), (r.status_code, r.json().get("error")))
make_due(jid); case("a cancelled job cannot be claimed", None, claim(v))
r = C.post(f"{B}/processing_jobs/{jid}/retry", headers=AH); prev = track(jid, prev); case("retry from cancelled via API", (200, "queued"), (r.status_code, job(jid)["processing_status"]))
# 4. cancel while queued
v2 = new_version(); st, j2 = enqueue(v2); jid2 = j2["job_id"]; prev2 = "queued"; r = C.post(f"{B}/processing_jobs/{jid2}/cancel", headers=AH); prev2 = track(jid2, prev2)
case("cancel while queued", (200, "cancelled"), (r.status_code, job(jid2)["processing_status"]))
# 5. idempotency
v3 = new_version(); s1, a = enqueue(v3, "sc-key-" + v3); s2, b = enqueue(v3, "sc-key-" + v3)
n0 = len(C.get(f"{U}/rest/v1/processing_jobs", headers=SH, params={"document_version_id": f"eq.{v3}", "select": "id"}).json())
case("Amendment 1: same key replayed on the same version returns 202 and the same job_id", (202, a["job_id"]), (s2, b.get("job_id")))
case("Amendment 1: the replayed response still reports the job as queued", "queued", b.get("processing_status"))
case("Amendment 1: job count for that version unchanged by the replay", (1, 1), (n0, len(C.get(f"{U}/rest/v1/processing_jobs", headers=SH, params={"document_version_id": f"eq.{v3}", "select": "id"}).json())))
s3, b3 = enqueue(v3, "sc-other-" + v3); case("second active job for the same version, different key: 409 JOB_ALREADY_ACTIVE", (409, "JOB_ALREADY_ACTIVE"), (s3, b3.get("error")))
v4 = new_version(); s4, b4 = enqueue(v4, "sc-key-" + v3); case("Amendment 1 added case: same key on another version never returns the first version job", True, s4 >= 400 or b4.get("job_id") != a["job_id"])
case("unapproved version cannot be enqueued", (409, "NOT_APPROVED"), (lambda r: (r.status_code, r.json().get("error")))(C.post(f"{B}/documents/{(lambda p: p['document_version_id'])(C.post(B + '/documents', headers={**AH, 'Content-Type': 'application/octet-stream'}, content=b'%PDF-1.4 ' + secrets.token_hex(8).encode(), params={'filename': 'y.pdf', 'body_short_name': 'HKAM', 'family': 'body_rule_source', 'declared_version': 'sc-' + secrets.token_hex(3)}).json())}/processing_jobs", headers=AH)))
# transitions
bad = [t for t in seen if (t[0], t[1]) not in ALLOWED]
case("every observed transition is in the allowed set", [], bad); case("transitions observed (count)", True, len(seen) >= 10)
(EVID / "C3c_cases.json").write_text(json.dumps({"cases": cases, "transitions": [list(t[:2]) for t in seen]}, indent=1))
sys.exit(0 if all(c["ok"] for c in cases) else 1)
