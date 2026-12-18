"""Frozen Gate 2 configuration against the live API on one split (local stack only).
usage: python -m evaluation.live_check <tune|holdout> <out_dir> [--trace <trace.jsonl>]
Writes <out_dir>/<split>_results.json (status, reasons, ranking: deterministic, hashed by reproduce.sh) and <split>_scores.json (reranker scores, top chunk ids, ms: not hashed)."""

import json
import os
import secrets
import subprocess
import sys
import time
from pathlib import Path

import httpx

SVC = Path(__file__).resolve().parents[1]
ROOT = SVC.parents[1]
PORT = 8100
BASE = f"http://127.0.0.1:{PORT}"
INDEX = "0b6e0003-0000-4000-8000-000000000000"  # arctic, the frozen index
PSQL = ["/opt/homebrew/opt/libpq/bin/psql", "postgresql://postgres:postgres@127.0.0.1:54322/postgres", "-At", "-v", "ON_ERROR_STOP=1"]


def stack_env() -> dict:
    out = subprocess.run(["supabase", "status", "-o", "env"], capture_output=True, text=True, cwd=ROOT, check=True).stdout
    kv = {k: v.strip('"') for k, v in (l.split("=", 1) for l in out.splitlines() if "=" in l)}
    return {"SUPABASE_URL": kv["API_URL"], "SUPABASE_ANON_KEY": kv["ANON_KEY"], "SUPABASE_SERVICE_ROLE_KEY": kv["SERVICE_ROLE_KEY"]}


def fixture(e: dict) -> tuple[dict, str]:
    run, pw = secrets.token_hex(4), secrets.token_urlsafe(18)[:24]
    email = f"b9eval-{run}@rls-test.invalid"
    h = {"apikey": e["SUPABASE_SERVICE_ROLE_KEY"], "Authorization": "Bearer " + e["SUPABASE_SERVICE_ROLE_KEY"], "Prefer": "return=representation"}
    org = httpx.post(e["SUPABASE_URL"] + "/rest/v1/organisations", headers=h, json={"name": f"B9EVAL-{run}", "slug": f"b9eval-{run}"}).json()[0]["id"]
    uid = httpx.post(e["SUPABASE_URL"] + "/auth/v1/admin/users", headers=h, json={"email": email, "password": pw, "email_confirm": True}).json()["id"]
    sid = httpx.post(e["SUPABASE_URL"] + "/rest/v1/staff", headers=h, json={"email": email, "full_name": f"B9EVAL {run}", "role": "eventar_staff", "organisation_id": org, "status": "active"}).json()[0]["id"]
    tok = httpx.post(e["SUPABASE_URL"] + "/auth/v1/token?grant_type=password", headers={"apikey": e["SUPABASE_ANON_KEY"]}, json={"email": email, "password": pw}).json()["access_token"]
    return {"org": org, "user": uid, "staff": sid, "h": h}, tok


def cleanup(e: dict, f: dict):
    q = (f"delete from retrieval_traces where caller_id::text='{f['user']}' or resolved_organisation_scope::text='{f['org']}'; delete from staff where id='{f['staff']}'; "
         f"delete from retrieval_index_assignments where organisation_id='{f['org']}'; delete from organisations where id='{f['org']}'")
    subprocess.run(PSQL + ["-c", q], capture_output=True, check=True, env={**os.environ, "PGPASSWORD": "postgres"})
    httpx.delete(e["SUPABASE_URL"] + f"/auth/v1/admin/users/{f['user']}", headers=f["h"])


def main(split: str, out: Path, trace: str | None):
    out.mkdir(parents=True, exist_ok=True)
    cases = [c for c in map(json.loads, (ROOT / "scratch-demo/rag-eval-v1/cases_v1_frozen.jsonl").read_text().splitlines()) if c["split"] == split]
    e = stack_env()
    env = {**os.environ, **e, "PYTHONPATH": "src", "HF_HUB_OFFLINE": "1", "RAG_RERANKER": "minilm", "RAG_RERANK_MIN_SCORE": "2.85", "RAG_STORE_DIR": str(ROOT / "scratch-demo/rag-store")}
    cmd = [sys.executable] + (["-m", "evaluation.trace_opens", trace, "uvicorn"] if trace else ["-m", "uvicorn"]) + ["rag_api.main:app", "--app-dir", "src", "--port", str(PORT)]
    api = subprocess.Popen(cmd, cwd=SVC, env=env, stdout=open(out / f"{split}_api.log", "w"), stderr=subprocess.STDOUT)
    f = None
    try:
        for _ in range(180):
            try:
                httpx.get(BASE + "/", timeout=2)
                break
            except httpx.HTTPError:
                time.sleep(1)
        else:
            raise SystemExit("API did not start")
        f, tok = fixture(e)
        results, scores = {}, {}
        with httpx.Client(timeout=900) as cl:
            for c in [{"case_id": "warm", "query": "warm up"}, *cases]:
                body = {"query": c["query"], "use_case": "rule_lookup", "document_families": ["body_rule_source"], "response_mode": "evaluation", "evaluation_embedding_index_id": INDEX}
                t = time.perf_counter()
                r = cl.post(BASE + "/retrieve", json=body, headers={"Authorization": "Bearer " + tok})
                ms = (time.perf_counter() - t) * 1000
                if c["case_id"] == "warm":
                    continue
                if r.status_code != 200:
                    results[c["case_id"]] = {"error": r.status_code}
                    continue
                d = r.json()
                rk = d.get("reranked_ranks", {})
                results[c["case_id"]] = {"status": d["status"], "reasons": d["gate_reason_codes"], "ranking": sorted(rk, key=lambda k: (rk[k], k))}
                scores[c["case_id"]] = {"scores": d.get("reranker_scores", {}), "top": [x.get("chunk_id") for x in d["results"]], "ms": round(ms), "versions": d["pipeline_versions"]}
        # chunk ids are random per database: name a chunk by its content hash and ordinal, which a rebuild reproduces
        rows = subprocess.run(PSQL + ["-F", "|", "-c", "select id, encode(content_sha256,'hex') || ':' || ordinal from chunks"], capture_output=True, text=True, check=True, env={**os.environ, "PGPASSWORD": "postgres"}).stdout.split()
        name = dict(r.split("|") for r in rows)
        for v in results.values():
            if "ranking" in v:
                v["ranking"] = [name[k] for k in v["ranking"]]
        for v in scores.values():
            v["scores"] = {name[k]: x for k, x in v["scores"].items()}
            v["top"] = [name.get(k, k) for k in v["top"]]
        (out / f"{split}_results.json").write_text(json.dumps(results, sort_keys=True, indent=1))
        (out / f"{split}_scores.json").write_text(json.dumps(scores, sort_keys=True))
        print(split, len(results), "cases,", sum("error" in v for v in results.values()), "errors")
    finally:
        if f:
            cleanup(e, f)
        api.terminate()
        api.wait(timeout=30)


if __name__ == "__main__":
    a = sys.argv[1:]
    if a[0] == "up":  # throwaway staff user for the ingest tool: prints a token, remembers ids in <state.json>
        e = stack_env()
        f, tok = fixture(e)
        Path(a[1]).write_text(json.dumps({k: v for k, v in f.items() if k != "h"}))
        print(tok)
        sys.exit(0)
    if a[0] == "down":
        e = stack_env()
        s = json.loads(Path(a[1]).read_text())
        cleanup(e, {**s, "h": {"apikey": e["SUPABASE_SERVICE_ROLE_KEY"], "Authorization": "Bearer " + e["SUPABASE_SERVICE_ROLE_KEY"]}})
        sys.exit(0)
    main(a[0], Path(a[1]), a[a.index("--trace") + 1] if "--trace" in a else None)
