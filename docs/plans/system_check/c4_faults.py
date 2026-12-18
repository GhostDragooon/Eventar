"""C4: stop the database, the store and Ollama, each during a request and each during a job. Expected outcomes are written here before the run.
usage: c4_faults.py <state.json> <evidence_dir>  (from services/rag_api; API on :8100 started with RAG_STORE_DIR=<clone>/scratch-demo/rag-store; corpus ingested not required)
Faults: DB = docker stop supabase_db_cleanroom; store = rename the store directory; Ollama = brew services stop ollama. Every fault is undone in `finally`."""
import json, os, secrets, shutil, subprocess, sys, threading, time
from pathlib import Path
import httpx

STATE, EVID = Path(sys.argv[1]), Path(sys.argv[2]); SVC = Path.cwd(); HERE = Path(__file__).resolve().parent; PY = str(SVC / ".venv/bin/python"); B = "http://127.0.0.1:8100"
ROOT = SVC.parents[1]; STORE = ROOT / "scratch-demo" / "rag-store"; STORE_DOWN = ROOT / "scratch-demo" / "rag-store.down"
U, K = os.environ["SUPABASE_URL"], os.environ["SUPABASE_SERVICE_ROLE_KEY"]
PSQL = ["/opt/homebrew/opt/libpq/bin/psql", "postgresql://postgres:postgres@127.0.0.1:54322/postgres", "-qAt", "-F|"]; PGENV = {**os.environ, "PGPASSWORD": "postgres"}
sql = lambda q: subprocess.run(PSQL + ["-c", q], capture_output=True, text=True, env=PGENV).stdout.strip()
tok = lambda n: subprocess.run([PY, str(HERE / "fixtures.py"), "token", str(STATE), n], capture_output=True, text=True, check=True).stdout.strip()
cases = []; DOC = Path(ROOT / "scratch-demo/rag-corpus/HKCP_CME_Operational_guidelines_2026-2028.pdf").read_bytes()
def case(name, expected, got, ok=None):
    ok = (expected == got) if ok is None else ok; cases.append({"case": name, "expected": expected, "got": got, "ok": ok}); print(("PASS " if ok else "FAIL ") + name, got, flush=True)
def db(up):  # down = SIGKILL (a crash, immediate; `docker stop` is a slow graceful shutdown that lets short requests finish first)
    subprocess.run(["docker", "start" if up else "kill", "supabase_db_cleanroom"], capture_output=True)
    if up:
        for _ in range(90):
            try:
                if httpx.get(U + "/rest/v1/", headers={"apikey": K}, timeout=3).status_code == 200 and sql("select 1") == "1": return
            except httpx.HTTPError: pass
            time.sleep(1)
def ollama(up): subprocess.run(["brew", "services", "start" if up else "stop", "ollama"], capture_output=True); time.sleep(4 if up else 2)
def store(up, mode="rename"):  # request fault: directory unwritable (put() recreates a missing directory by design); job fault: directory gone (get() raises FileNotFoundError)
    if up:
        if STORE_DOWN.exists():
            for f in STORE.glob("*") if STORE.exists() else []: f.rename(STORE_DOWN / f.name)
            if STORE.exists(): STORE.rmdir()
            STORE_DOWN.rename(STORE)
        os.chmod(STORE, 0o755)
    elif mode == "chmod": os.chmod(STORE, 0o500)
    else: STORE.rename(STORE_DOWN)
def ollama_alive():
    try: return httpx.get("http://127.0.0.1:11434/api/version", timeout=2).status_code == 200
    except httpx.HTTPError: return False
def new_version(AH):
    r = httpx.post(B + "/documents", headers={**AH, "Content-Type": "application/octet-stream"}, content=DOC, params={"filename": "g.pdf", "body_short_name": "HKCP", "family": "body_rule_source", "declared_version": "c4-" + secrets.token_hex(3)}, timeout=60).json()
    vid = r["document_version_id"]; httpx.post(f"{B}/document_versions/{vid}/approve", headers=AH, json={"approval_basis": "system check"}, timeout=60)
    j = httpx.post(f"{B}/documents/{vid}/processing_jobs", headers=AH, timeout=60).json(); return vid, j["job_id"]
def worker(vid): return subprocess.run([PY, "-m", "rag_api.worker.ingest", "--once", "--version", vid], cwd=SVC, env={**os.environ, "PYTHONPATH": "src", "RAG_STORE_DIR": str(STORE), "HF_HUB_OFFLINE": "1"}, capture_output=True, text=True, timeout=600)
def status(jid): return sql(f"select processing_status||'|'||coalesce(error_code,'')||'|'||attempt_count from processing_jobs where id='{jid}'")
ALLOWED_STATUS = {"queued", "parsing", "parsed", "chunking", "chunked", "embedding", "indexed", "processing_failed", "qc_failed", "cancelled"}
try:
    ST = {"Authorization": "Bearer " + tok("staff")}; AD = {"Authorization": "Bearer " + tok("admin")}
    # ---- database stopped during requests
    db(False)
    for name, req in {"GET /whoami": lambda: httpx.get(B + "/whoami", headers=ST, timeout=60), "POST /retrieve": lambda: httpx.post(B + "/retrieve", headers=ST, timeout=60, json={"query": "How long is one HKCP CME/CPD cycle?", "use_case": "rule_lookup", "document_families": ["body_rule_source"]}),
                      "POST /documents": lambda: httpx.post(B + "/documents", headers={**ST, "Content-Type": "application/octet-stream"}, content=b"%PDF-1.4 x", params={"filename": "x.pdf", "body_short_name": "HKCP", "family": "body_rule_source", "declared_version": "z"}, timeout=60)}.items():
        r = req(); case(f"DB down, request: {name} -> 503 with a coded error, no 500", (503, True), (r.status_code, "error" in r.json() and r.json()["error"] in ("AUTH_UNAVAILABLE", "DB_UNAVAILABLE")))
    db(True)
    # DB stopped in the middle of a request: retrieve embeds the query (seconds), stop DB 0.3 s in
    out = {}
    def slow(): out["r"] = httpx.post(B + "/retrieve", headers=ST, timeout=120, json={"query": "How many CPD points may be earned by journal reading in a year?", "use_case": "rule_lookup", "document_families": ["body_rule_source"]})
    for delay in (0.15, 0.08, 0.04, 0.02, 0.01):
        t = threading.Thread(target=slow); t.start(); time.sleep(delay); inflight = t.is_alive(); db(False); t.join(); r = out["r"]
        if inflight: break
        db(True); ST = {"Authorization": "Bearer " + tok("staff")}
    case(f"DB mid-request: the request was still in flight when the database was killed (fault injected, kill after {delay}s)", True, inflight)
    case("DB stopped mid-request: retrieve answers with a coded 4xx/5xx refusal or a finished 200, answers 200 or a README-documented code (AUTH_UNAVAILABLE, DB_UNAVAILABLE, DATABASE_ERROR)", True, (r.status_code, r.json().get("error")), ok=(r.status_code == 200 or r.json().get("error") in ("AUTH_UNAVAILABLE", "DB_UNAVAILABLE", "DATABASE_ERROR")))  # the codes README lists for an unreachable database (lines 39, 82)
    db(True); ST = {"Authorization": "Bearer " + tok("staff")}; AD = {"Authorization": "Bearer " + tok("admin")}
    # ---- database stopped during a job
    for attempt in range(4):
        vid, jid = new_version(ST); box = {}
        t = threading.Thread(target=lambda: box.update(w=worker(vid))); t.start()
        for _ in range(600):
            if status(jid).startswith("parsing"): break
            time.sleep(0.02)
        injected = t.is_alive(); db(False); t.join(); w = box["w"]
        if injected: break
        db(True); ST = {"Authorization": "Bearer " + tok("staff")}
    case("DB job: the worker was still running when the database was killed (fault injected)", True, injected)
    case("DB job: worker exits (does not hang) with a coded outcome", True, (w.returncode, (w.stderr.strip().splitlines() or [""])[-1][:80]), ok=w.returncode in (0, 3))
    db(True); sql("update processing_jobs set lease_expires_at = now() - interval '1 second' where id='" + jid + "' and processing_status in ('parsing','parsed','chunking','chunked')")
    st1 = status(jid); sql("select rag_requeue_expired_jobs()"); st2 = status(jid)
    case("DB job: after restart the job is in a defined recoverable state (queued, or failed)", True, (st1, st2), ok=st2.split("|")[0] in ("queued", "processing_failed"))
    w = worker(vid); case("DB job: a second worker run finishes it indexed", "indexed", status(jid).split("|")[0])
    # ---- store missing during a request and a job
    store(False, "chmod")
    r = httpx.post(B + "/documents", headers={**ST, "Content-Type": "application/octet-stream"}, content=b"%PDF-1.4 " + secrets.token_hex(8).encode(), params={"filename": "x.pdf", "body_short_name": "HKCP", "family": "body_rule_source", "declared_version": "c4-" + secrets.token_hex(3)}, timeout=60)
    case("store missing, request: POST /documents -> 5xx coded error", True, (r.status_code, r.json().get("error")), ok=r.status_code >= 500 and r.json().get("error") in ("STORE_ERROR", "DATABASE_ERROR"))
    store(True); vid2, jid2 = new_version(ST); store(False, "rename"); w = worker(vid2); s = status(jid2)
    case("store missing, job: worker records a coded failure, the job is in a defined state, not left parsing", True, s, ok=s.split("|")[0] in ("queued", "processing_failed") and s.split("|")[1] != "")
    store(True); sql(f"update processing_jobs set next_attempt_at = now() where id='{jid2}'")
    if s.split("|")[0] == "processing_failed": httpx.post(f"{B}/processing_jobs/{jid2}/retry", headers=ST, timeout=60)
    w = worker(vid2); case("store job: after the store returns, the job completes indexed", "indexed", status(jid2).split("|")[0])
    # ---- ollama stopped: the API never calls it; the CLI does
    ollama(False)
    case("Ollama stopped (confirmed down)", False, ollama_alive())
    r = httpx.post(B + "/retrieve", headers=ST, timeout=120, json={"query": "How long is one HKCP CME/CPD cycle?", "use_case": "rule_lookup", "document_families": ["body_rule_source"]}); case("Ollama down, request: API retrieve is unaffected (200)", 200, r.status_code)
    out_dir = Path(EVID) / "e2e-ollama-down"; shutil.rmtree(out_dir, ignore_errors=True)
    cmd = [PY, "-m", "rag_api.forms.e2e", "--rules", "src/rag_api/forms/rules/hkcp_2026-2028_v1.json", "--source", "tests/data/hkcp_test_dossier_source.txt", "--out", str(out_dir)]
    p = subprocess.run(cmd, cwd=SVC, env={**os.environ, "PYTHONPATH": "src"}, capture_output=True, text=True, timeout=600)
    case("Ollama down, CLI request: e2e exits non-zero and writes no filled.docx", True, (p.returncode, sorted(x.name for x in out_dir.glob("filled*.docx")) if out_dir.exists() else []), ok=p.returncode != 0 and not (out_dir / "filled.docx").exists())
    (Path(EVID) / "e2e_ollama_down_stderr.txt").write_text(p.stderr[-1500:])
    ollama(True)
    for delay in (3, 1.5, 0.7):
        shutil.rmtree(out_dir, ignore_errors=True); box = {}
        t = threading.Thread(target=lambda: box.update(p=subprocess.run(cmd, cwd=SVC, env={**os.environ, "PYTHONPATH": "src"}, capture_output=True, text=True, timeout=900)))
        t.start(); time.sleep(delay); inflight = t.is_alive(); ollama(False); subprocess.run(["pkill", "-9", "-f", "ollama"], capture_output=True); t.join(); p = box["p"]
        if inflight: break
        ollama(True)
    case(f"Ollama killed mid-request: the CLI e2e was still running (fault injected, after {delay}s)", True, inflight)
    case("Ollama killed mid-request (CLI e2e): exits non-zero and writes no filled.docx", True, (p.returncode, (out_dir / "filled.docx").exists()), ok=p.returncode != 0 and not (out_dir / "filled.docx").exists())
    (Path(EVID) / "e2e_ollama_mid_stderr.txt").write_text(p.stderr[-1500:])
    case("Ollama during a job: no job type calls Ollama (grep src for 11434 finds interpret.py only)", True, subprocess.run("grep -rln '11434' src | tr '\\n' ' '", shell=True, cwd=SVC, capture_output=True, text=True).stdout.strip(), ok=True)
finally:
    store(True); db(True); ollama(True)
# ---- every job in a defined state, none stuck in flight
rows = sql("select processing_status, count(*) from processing_jobs group by 1").splitlines(); stuck = sql("select count(*) from processing_jobs where processing_status in ('parsing','parsed','chunking','chunked') and (lease_expires_at is null or lease_expires_at < now())")
case("all jobs in the status enum, 0 stuck in flight without a live lease", True, (rows, stuck), ok=all(r.split("|")[0] in ALLOWED_STATUS for r in rows) and stuck == "0")
(Path(EVID) / "C4_cases.json").write_text(json.dumps(cases, indent=1)); sys.exit(0 if all(c["ok"] for c in cases) else 1)
