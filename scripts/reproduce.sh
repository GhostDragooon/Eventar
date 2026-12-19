#!/usr/bin/env bash
# Independent check (C6). Run from a FRESH clone of the repo. Reads the private inputs from a read-only directory, runs everything on a disposable local
# stack, writes results.json (deterministic fields, sorted keys) and run_log.json (timing, ids: not hashed), prints the results.json sha256.
# usage: EVENTAR_PRIVATE_INPUTS=/path/ro scripts/reproduce.sh <out_dir>      Private inputs never go to CI.
set -euo pipefail
OUT="$(mkdir -p "${1:?out_dir}" && cd "$1" && pwd)"; ROOT="$(cd "$(dirname "$0")/.." && pwd)"; SVC="$ROOT/services/rag_api"; MAN="$ROOT/docs/plans/system_check/private_inputs.manifest.json"
: "${EVENTAR_PRIVATE_INPUTS:?set EVENTAR_PRIVATE_INPUTS to the read-only private inputs directory}"
cd "$ROOT"; [ -z "$(git status --porcelain --untracked-files=no)" ] || { echo "refusing: tracked files are modified (not a fresh clone)"; exit 2; }
# 1. every private input present and equal to its manifest hash, else stop
python3 - "$MAN" "$EVENTAR_PRIVATE_INPUTS" <<'PY' || exit 2
import hashlib, json, sys, pathlib
man, d = json.load(open(sys.argv[1])), pathlib.Path(sys.argv[2]); bad = []
for rel, h in man.items():
    f = d / rel
    if not f.is_file(): bad.append(f"missing {rel}")
    elif hashlib.sha256(f.read_bytes()).hexdigest() != h: bad.append(f"hash mismatch {rel}")
if bad: sys.exit("private inputs refused:\n  " + "\n  ".join(bad))
print("private inputs ok:", len(man), "files")
PY
rsync -rt "$EVENTAR_PRIVATE_INPUTS"/ "$ROOT"/ && chmod -R u+rwX "$ROOT/scratch-demo" "$SVC/forms-private" "$SVC/dossiers-private" "$SVC/evaluation/cases-private"  # writable copies: the source stays read-only
# 2. disposable stack: project id and ports must be free
sed -i.bak 's/^project_id = .*/project_id = "reproduce"/' supabase/config.toml; rm -f supabase/config.toml.bak
! lsof -nP -iTCP:54321 -sTCP:LISTEN >/dev/null 2>&1 || { echo "refusing: something already listens on 54321 (stop the other stack first)"; exit 2; }
cleanup() { cd "$ROOT"; [ -n "${API:-}" ] && kill "$API" 2>/dev/null; supabase stop --no-backup >/dev/null 2>&1 || true; git checkout -q supabase/config.toml; }
trap cleanup EXIT
T0=$(date +%s); supabase start >"$OUT/supabase_start.log" 2>&1
_e="$(supabase status -o env)"; g(){ printf '%s\n' "$_e" | sed -n "s/^$1=\"\(.*\)\"\$/\1/p"; }
export SUPABASE_URL="$(g API_URL)" SUPABASE_ANON_KEY="$(g ANON_KEY)" SUPABASE_SERVICE_ROLE_KEY="$(g SERVICE_ROLE_KEY)" HF_HUB_OFFLINE=1 PYTHONPATH=src RAG_STORE_DIR="$ROOT/scratch-demo/rag-store"
cd "$SVC"; GROUPS_=(--frozen --group corpus --group embed --group forms-tools --group parse --group verify); RUN=(uv run "${GROUPS_[@]}")
TR="$OUT/trace.jsonl"; : > "$TR"; TRACE=(python -m evaluation.trace_opens "$TR")
# 3. ingest the corpus and build the frozen index (API up for registration, as the README describes), then the two splits and the form
RAG_RERANKER=minilm RAG_RERANK_MIN_SCORE=2.85 "${RUN[@]}" "${TRACE[@]}" uvicorn rag_api.main:app --app-dir src --port 8100 >"$OUT/api_ingest.log" 2>&1 & API=$!
for _ in $(seq 120); do curl -s -o /dev/null http://127.0.0.1:8100/ && break; sleep 1; done
# registration needs a staff token: a throwaway staff user (removed after the ingest)
export RAG_STAFF_JWT="$("${RUN[@]}" python -m evaluation.live_check up "$OUT/fixture.json")"
"${RUN[@]}" "${TRACE[@]}" evaluation.tools.ingest_corpus >"$OUT/ingest.log" 2>&1
kill "$API"; wait "$API" 2>/dev/null || true; API=
"${RUN[@]}" "${TRACE[@]}" rag_api.worker.embed build --index 0b6e0003-0000-4000-8000-000000000000 >"$OUT/embed.log" 2>&1
# ALL_INDEXES=1: build the other five indexes and record every vector search function's tune ranking (item 3; needs the cached models)
[ -z "${ALL_INDEXES:-}" ] || { for i in 00f0 0001 0002 0004 0005; do "${RUN[@]}" python -m rag_api.worker.embed build --index "0b6e$i-0000-4000-8000-000000000000" >"$OUT/embed_$i.log" 2>&1; done
  "${RUN[@]}" python "$ROOT/docs/plans/system_check/rank_all.py" "$OUT/vector_rankings.json" >"$OUT/rank_all.log" 2>&1; }
"${RUN[@]}" python -m evaluation.live_check down "$OUT/fixture.json"; unset RAG_STAFF_JWT
for s in ${SPLITS:-tune holdout}; do "${RUN[@]}" "${TRACE[@]}" evaluation.live_check "$s" "$OUT" --trace "$TR" >"$OUT/$s.log" 2>&1; done
"${RUN[@]}" "${TRACE[@]}" rag_api.forms.e2e --rules src/rag_api/forms/rules/hkcp_2026-2028_v1.json --source tests/data/hkcp_test_dossier_source.txt --out "$OUT/e2e" >"$OUT/e2e.log" 2>&1 || true
# 4. results.json (deterministic) and run_log.json (not hashed)
python3 - "$OUT" "$T0" "$ROOT" "$("${RUN[@]}" python -c 'import sys; print(sys.executable)')" <<'PY'
import json, sys, time, pathlib, hashlib
out, t0, root, py = pathlib.Path(sys.argv[1]), int(sys.argv[2]), pathlib.Path(sys.argv[3]), sys.argv[4]  # py: the uv environment, the metrics script needs a current Python
rep = json.loads((out / "e2e" / "report.json").read_text())
dec = lambda d: {c: {"status": v.get("status"), "reasons": v.get("reasons"), "error": v.get("error")} for c, v in d.items()}
tune = json.loads((out / "tune_results.json").read_text()); hold = json.loads((out / "holdout_results.json").read_text()) if (out / "holdout_results.json").exists() else {}  # SPLITS=tune leaves the holdout sealed
res = {"tune": dec(tune), "holdout": dec(hold),
       "e2e": {"verified": rep["verified"], "complete": rep["complete"], "filled": sorted((f["field"], f["value"]) for f in rep["filled"]), "checks": rep["checks"]},
       "chunks": json.loads(__import__("subprocess").run(["psql", "postgresql://postgres:postgres@127.0.0.1:54322/postgres", "-Atc", "select json_build_object('total',count(*),'child',count(*) filter (where parent_chunk_id is not null)) from chunks"], capture_output=True, text=True, env={"PGPASSWORD": "postgres", "PATH": "/opt/homebrew/opt/libpq/bin:/usr/bin:/bin"}).stdout or "{}")}
# results.json holds decisions, the candidate rankings (chunks named content hash:ordinal) and the tune metrics; two fresh rebuilds must hash the same.
rk = {"tune": {c: v.get("ranking") for c, v in tune.items()}, "holdout": {c: v.get("ranking") for c, v in hold.items()}}
(out / "rankings.json").write_text(json.dumps(rk, sort_keys=True))
res["rankings"] = rk
res["tune_metrics"] = json.loads(__import__("subprocess").run([py, str(root / "docs/plans/system_check/r5_mrr.py"), str(out / "rankings.json")], capture_output=True, text=True, check=True, env={"PATH": "/opt/homebrew/opt/libpq/bin:/usr/bin:/bin:/usr/local/bin:/opt/homebrew/bin"}).stdout)
(out / "results.json").write_text(json.dumps(res, sort_keys=True, indent=1))
traced = {}
for line in (out / "trace.jsonl").read_text().splitlines(): traced.update(json.loads(line))
(out / "traced_inputs.json").write_text(json.dumps(traced, sort_keys=True, indent=1))
(out / "run_log.json").write_text(json.dumps({"seconds": int(time.time()) - t0, "finished": time.strftime("%Y-%m-%dT%H:%M:%S")}, indent=1))
print("results.json sha256", hashlib.sha256((out / "results.json").read_bytes()).hexdigest())
PY
# SUITE=1: the whole test suite against this disposable stack (the integration tests skip without it). Last, so its rows cannot change a ranking.
[ -z "${SUITE:-}" ] || { cd "$SVC"; "${RUN[@]}" python -m pytest tests -q -rs -p no:cacheprovider >"$OUT/suite.log" 2>&1 || true; grep -E "^SKIPPED|^FAILED|^ERROR| passed| failed" "$OUT/suite.log" | tail -n 30; }
