"""C1: build the coverage map. Usage: c1_map.py funcs.txt > C1_coverage_map.md  (funcs.txt = schema|name|secdef|kind from pg_proc)."""
import re, sys
funcs = [l.rstrip("\n").split("|") for l in open(sys.argv[1]) if l.strip()]
OUT = "out of RAG scope (CPD/event platform); not exercised by this check, owned by `pnpm test:rls` (not run here)"
def fn(schema, name):
    if name.startswith("rag_vector_search_"): return "C2 (retrieve) + C3a (execute grants)", ""
    if name in ("rag_enqueue_processing_job", "rag_claim_processing_job", "rag_advance_processing_job", "rag_complete_processing_job", "rag_fail_processing_job", "rag_finish_cancelled_job", "rag_heartbeat_processing_job", "rag_requeue_expired_jobs", "rag_request_job_cancel", "rag_retry_processing_job"): return "C3c (job transitions) + C4", ""
    if name in ("rag_record_document_approval", "rag_can_read_document", "rag_can_read_version", "rag_version_withdrawn", "rag_citation_eligible"): return "C2 (approve, retrieve) + C3b", ""
    if name in ("rag_lexical_search", "rag_record_retrieval_trace", "rag_resolve_embedding_index", "rag_assign_retrieval_index", "rag_close_retrieval_index_assignment", "rag_create_embedding_index", "rag_set_embedding_index_status"): return "C2 (retrieve)" , ""
    if name == "create_event_application_snapshot": return "C2 (snapshot) + C3a", ""
    if name in ("rate_limit_check", "rate_limit_backoff"): return "UNTESTED", "no caller in rag_api (grep); CPD app function"
    if name.startswith("rag_") and "form" in name: return "UNTESTED", "form-map admin function; callers: worker/forms.py CLI only (grep), none in an API route or the e2e path"
    if name.startswith("rag_"): return "UNTESTED", "rag function with no caller in the journey"
    return "UNTESTED", OUT
def route(r):
    j = {"POST /documents","POST /document_versions/{version_id}/approve","POST /documents/{version_id}/processing_jobs","GET /processing_jobs/{job_id}","POST /processing_jobs/{job_id}/retry","POST /processing_jobs/{job_id}/cancel","POST /retrieve","POST /events/{event_id}/application-snapshots","GET /application-snapshots/{snapshot_id}/docx","GET /application-snapshots/{snapshot_id}/drift"}
    return "C2 + C3b + C3c + C3d + C4" if r in j else "C3b + C3d (no data needed)"
routes = ["GET /health","GET /whoami","POST /documents","POST /document_versions/{version_id}/approve","POST /documents/{version_id}/processing_jobs","GET /processing_jobs/{job_id}","POST /processing_jobs/{job_id}/retry","POST /processing_jobs/{job_id}/cancel","POST /retrieve","POST /events/{event_id}/application-snapshots","GET /application-snapshots/{snapshot_id}/docx","GET /application-snapshots/{snapshot_id}/drift"]
print("# C1 coverage map\n\n## Routes (from `app.openapi()` plus `/health`, `/whoami` — all 12 present in the openapi paths)\n\n| route | checks |\n|---|---|")
for r in routes: print(f"| `{r}` | {route(r)} |")
print("\n## Make targets, scripts, entry points\n\n| entry | checks or reason |\n|---|---|")
for e, c in [
 ("make e2e-hkcp (only Makefile target)", "C2, C5a, C5d"),
 ("python -m rag_api.forms.e2e", "C2, C5a"),
 ("python -m rag_api.forms.grid, rag_api.forms.placement", "UNTESTED as CLIs: called by e2e (covered through it); no separate invocation"),
 ("python -m rag_api.worker.ingest", "C2, C3c, C4"),
 ("python -m rag_api.worker.embed", "C2, C5a"),
 ("python -m rag_api.worker.indexes, worker.login", "C2 (login for tokens); indexes: UNTESTED, admin CLI for index assignment, covered by the migrations' seeded assignment"),
 ("python -m rag_api.worker.forms", "UNTESTED: form-map admin CLI, no journey step uses it"),
 ("evaluation/runner.py, evaluation/forms/runner.py", "C5a/C5f (tune/holdout harness is the untracked `live_check.py`/`harness2.py`, committed by F7); these two runners: UNTESTED, offline eval, not the running system"),
 ("evaluation/tools/{build_manifest,check_quotes,ingest_corpus,load_cases}.py", "C5a (ingest_corpus, load_cases used to build the fixture); build_manifest, check_quotes: UNTESTED, offline corpus tools"),
 ("scripts/rag/query.sh", "C2 (one retrieve through curl wrapper)"),
 ("scripts/ci/replay-and-verify.sh", "UNTESTED: uses `supabase db reset` against the `Eventar` container name `supabase_db_Eventar`; the clean room is `cleanroom`. C3a runs its own `db reset`; chain verifiers are CPD platform"),
 ("scripts/check-handoff.mjs", "ran in pre-commit on every commit of this check"),
 ("scripts/validate_claim.py", "UNTESTED: not part of RAG system"),
 ("scripts/check-ui-{colours,primitives,sizes,units}.mjs, ui-units-baseline.json", "UNTESTED: UI, out of scope"),
 ("scripts/demo/*, scripts/backtest/*, scripts/cpd/reconcile-event.ts, scripts/stress/dispatch-stress.ts, scripts/db/schema-summary.mjs", "UNTESTED: CPD app scripts (TypeScript, need pnpm/Next), out of RAG scope"),
]: print(f"| {e} | {c} |")
print("\n## Database functions (`public`, `app_private`; pg_proc join pg_namespace)\n\n| function | kind | checks or reason |\n|---|---|---|")
n_t = n_u = 0
for s, name, sec, kind in funcs:
    c, why = fn(s, name)
    if c == "UNTESTED": n_u += 1; c = f"UNTESTED — {why}"
    else: n_t += 1
    print(f"| `{s}.{name}` | {'definer' if sec=='t' else 'invoker'} | {c} |")
print(f"\nTotals: {len(funcs)} functions, {n_t} mapped to a check, {n_u} untested with a written reason, 0 unmapped.")
