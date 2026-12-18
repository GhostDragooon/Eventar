"""C2: one journey through the running API with real JWTs, under coverage. Run from services/rag_api of the clean room.
usage: journey.py <state.json> <evidence_dir> <cov_dir>   env: the 3 SUPABASE_* variables, HF_HOME. Exit 0 only if every step passes."""
import base64, hashlib, json, os, subprocess, sys, time
from pathlib import Path
import httpx

STATE, EVID, COV = map(Path, sys.argv[1:4])
SVC = Path.cwd(); ROOT = SVC.parents[1]; HERE = Path(__file__).resolve().parent
PY = str(SVC / ".venv" / "bin" / "python"); PORT = 8100; BASE = f"http://127.0.0.1:{PORT}"
ARCTIC = "0b6e0003-0000-4000-8000-000000000000"
ENV = {**os.environ, "PYTHONPATH": f"{HERE}:{SVC}/src:{SVC}", "COVERAGE_PROCESS_START": str(HERE / "coveragerc"), "COVERAGE_FILE": str(COV / ".coverage"),
       "RAG_STORE_DIR": str(ROOT / "scratch-demo" / "rag-store"), "RAG_RERANKER": "minilm", "RAG_RERANK_MIN_SCORE": "2.85", "HF_HUB_OFFLINE": "1", "RAG_API_URL": BASE}
steps = []
def tok(name): return subprocess.run([PY, str(HERE / "fixtures.py"), "token", str(STATE), name], capture_output=True, text=True, check=True).stdout.strip()
def step(name, ok, evidence):
    steps.append({"step": name, "ok": bool(ok), "evidence": evidence}); print(("PASS " if ok else "FAIL ") + name, str(evidence)[:200], flush=True)
def sh(args, extra=None, **kw): return subprocess.run(args, cwd=SVC, env={**ENV, **(extra or {})}, capture_output=True, text=True, **kw)

EVID.mkdir(parents=True, exist_ok=True); COV.mkdir(parents=True, exist_ok=True)
api = subprocess.Popen([PY, "-m", "uvicorn", "rag_api.main:app", "--app-dir", "src", "--port", str(PORT)], cwd=SVC, env=ENV, stdout=open(EVID / "api.log", "w"), stderr=subprocess.STDOUT)
try:
    for _ in range(120):
        try: httpx.get(BASE + "/health", timeout=2); break
        except httpx.HTTPError: time.sleep(1)
    staff, admin = tok("staff"), tok("admin")
    step("health", httpx.get(BASE + "/health").json()["status"] == "ok", "GET /health")
    step("whoami", httpx.get(BASE + "/whoami", headers={"Authorization": "Bearer " + staff}).json()["role"] == "eventar_staff", "GET /whoami as eventar_staff")
    r = sh([PY, "-m", "evaluation.tools.ingest_corpus"], {"RAG_STAFF_JWT": staff, "SUPABASE_SERVICE_ROLE_KEY": os.environ["SUPABASE_SERVICE_ROLE_KEY"]})
    (EVID / "ingest.log").write_text(r.stdout + r.stderr[-4000:])
    lines = [l for l in r.stdout.splitlines() if l.strip()]
    pdfs = [l for l in lines if l.endswith(tuple(" " + str(n) for n in range(1, 1000)))]
    step("register, approve, enqueue, ingest (corpus)", r.returncode == 0 and sum(" indexed " in l for l in lines) >= 4, lines)
    r = sh([PY, "-m", "rag_api.worker.embed", "build", "--index", ARCTIC], {"RAG_STAFF_JWT": staff})
    (EVID / "embed.log").write_text(r.stdout + r.stderr[-4000:])
    step("embed build (arctic index)", r.returncode == 0, (r.stdout + r.stderr).strip().splitlines()[-1:])
    body = {"query": "How long is one HKCP CME/CPD cycle?", "use_case": "rule_lookup", "document_families": ["body_rule_source"], "response_mode": "evaluation", "evaluation_embedding_index_id": ARCTIC}
    with httpx.Client(timeout=900) as c:
        q = c.post(BASE + "/retrieve", json=body, headers={"Authorization": "Bearer " + staff}); d = q.json()
        step("query /retrieve", q.status_code == 200 and d["status"] == "pass" and "gate_reason_codes" in d, {"http": q.status_code, "status": d.get("status"), "reasons": d.get("gate_reason_codes"), "results": len(d.get("results", []))})
        (EVID / "retrieve.json").write_text(json.dumps({k: d[k] for k in ("status", "gate_reason_codes", "pipeline_versions")}, sort_keys=True))
    out = EVID / "e2e-xmas"
    rules = SVC / "src/rag_api/forms/rules/hkcp_2026-2028_v1.json"; dos = SVC / "dossiers-private/xmas-2026"
    r = sh([PY, "-m", "rag_api.forms.e2e", "--rules", str(rules), "--out", str(out), "--record", str(dos / "record.json"), "--source", str(dos / "source.txt")])
    rep = json.loads((out / "report.json").read_text()); key = json.loads((dos / "answer_key.json").read_text())
    filled = {f["field"]: f["value"] for f in rep["filled"]}; right = wrong = 0; bad = []
    for fid, spec in key["fields"].items():
        got = filled.get(fid)
        if spec["class"] == "VALUE":
            if got == spec["expected"]: right += 1
            else: wrong += 1; bad.append(fid)
        elif got not in (None, ""): wrong += 1; bad.append(fid)
    step("form fill (Christmas) equals answer key", right == key["counts"]["VALUE"] and wrong == 0 and rep["verified"] and rep["complete"], {"right": right, "wrong": wrong, "bad": bad, "verified": rep["verified"], "complete": rep["complete"], "file": rep["filled_file"]})
    ev = subprocess.run([PY, "-c", """
import json, sys
sys.path[:0] = ['.', 'src']
import tests.test_event_source as T
from rag_api import postgrest
from rag_api.privileged.client import privileged_client
with privileged_client() as c:
    hk = postgrest.send(c, 'GET', '/rest/v1/accrediting_bodies', params={'short_name': 'eq.HKCP', 'select': 'id'})[0]['id']
    T.HKCP = hk
    staff = postgrest.send(c, 'GET', '/rest/v1/staff', params={'role': 'eq.organiser_admin', 'status': 'eq.active', 'select': 'id', 'limit': '1'})[0]['id']
    spec = {'occs': [(0, 300)], 'blocks': [(0, 120, 'lecture', 'Dr Alpha')], 'hkcp': {0}, 'hkam': set(), 'credit': '2', 'cap': '8'}
    print(json.dumps({'event': T.build(c, staff, spec, year=2027), 'body': hk}))
"""], cwd=SVC, env=ENV, capture_output=True, text=True)
    info = json.loads(ev.stdout.strip().splitlines()[-1]); H = {"Authorization": "Bearer " + admin}
    with httpx.Client(timeout=300) as c:
        s = c.post(f"{BASE}/events/{info['event']}/application-snapshots", json={"body_id": info["body"]}, headers=H); sj = s.json()
        step("snapshot create", s.status_code == 200 and sj.get("snapshot_id") and sj["verified"], {"http": s.status_code, "verified": sj.get("verified"), "complete": sj.get("complete")})
        sid = sj["snapshot_id"]; first = hashlib.sha256(base64.b64decode(sj["docx_base64"])).hexdigest()
        g1 = c.get(f"{BASE}/application-snapshots/{sid}/docx", headers=H).json(); g2 = c.get(f"{BASE}/application-snapshots/{sid}/docx", headers=H).json()
        h1, h2 = (hashlib.sha256(base64.b64decode(g["docx_base64"])).hexdigest() for g in (g1, g2))
        step("snapshot regenerate byte for byte", h1 == h2 == first, {"created": first, "regen1": h1, "regen2": h2, "stored_output_sha256": sj["output_sha256"]})
        dr = c.get(f"{BASE}/application-snapshots/{sid}/drift", headers=H).json()
        step("snapshot drift empty", dr == {"changed": [], "source_changed": False}, dr)
finally:
    api.terminate()
    try: api.wait(timeout=60)
    except subprocess.TimeoutExpired: api.kill()
(EVID / "journey.json").write_text(json.dumps(steps, indent=1, sort_keys=True))
sys.exit(0 if steps and all(s["ok"] for s in steps) else 1)
