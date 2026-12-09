# B9-S3-C api.py, registration and job routes, ingestion worker

STATUS: DONE (2026-12-09), session "Hanfoff RAG building". Not pushed.

Changed (all under `services/rag_api/`):
- New: `src/rag_api/api.py` (`ApiError`, `Caller`, `current_staff`, `current_caller`, the 400 `INVALID_REQUEST` handler), `src/rag_api/routers/{__init__,documents}.py`, `src/rag_api/store.py`, `src/rag_api/worker/ingest.py`, `tests/test_documents_api.py`, `tests/test_worker_ingest.py`, `tests/test_ingest_integration.py`, this file.
- New, not in the card's file list: `src/rag_api/postgrest.py`. It holds `PgError` and `send`, so the routes and the worker read the SQLSTATE one way (R4.2). The alternative was the worker importing the router module.
- Edited: `settings.py` (`REPO_ROOT`, `RAG_STORE_DIR`), `main.py` (imports from `api.py`, registers the handlers, includes the router), `tests/test_api.py` (monkeypatches retarget to `rag_api.api`).
- No database, migration or TypeScript file.

Choices the card left open (veto-able):
1. A SQLSTATE the card does not map gives 503 `DB_UNAVAILABLE` when R4.2 calls it retriable, else 500 `DATABASE_ERROR`.
2. `POST /documents` looks up the body before it stores the file, so a refused request leaves no file in the store.
3. `VERSION_MISMATCH` fires only when both the stored and the requested `effective_from` are set and differ. A missing stored date is not filled in (no audited path; same open question as the forms `register`).
4. An empty request body gives 400 `INVALID_FILE`, not `INVALID_REQUEST`.
5. The worker returns 3 for any database error at requeue or claim, not only an unreachable database.
6. Each worker pass prints one JSON line on stderr (`{"code":"no_job"}` or `{"job_id","status","error_code","detail"}`). The card did not ask for it; the user lens found `--once` silent in every case.
7. Each cancel checkpoint also renews the lease on the main client, and the run is approved only while it is still `qc_passed` (zero rows: stop). The card relied on the 30 s heartbeat alone, which let a worker whose lease expired keep writing rows a newer attempt owned.
8. On a non-retriable failure the worker records the failure first, then cleans the job's candidate run (best effort) once the status is terminal, so a terminal job leaves no candidate rows and a worker whose lease expired never deletes a new owner's rows.
9. A request whose `Content-Length` is over 25 MiB is refused with 400 `INVALID_FILE` before the token check. A chunked upload with no length is still read in full: cap it at the proxy at deploy.
10. A store write failure gives 500 `STORE_ERROR`; the store fsyncs before its rename. `boundary.py` now also forbids `api.py` from importing `rag_api.privileged`.

Gates (2026-12-09):
- `uv run pytest -q` with the local-stack env: 500 passed (integration included). `-m corpus`: 1 passed.
- `test_ingest_integration.py`: 5 of 5 (happy path and idempotency, cancel, lease recovery after 11 s, concurrent claims, unapproved version). Teardown left 0 `B9S3C-` bodies and organisations; `scratch-demo/rag-store/` was not touched (the store was a temp folder).
- Mutants on the unit tests: 8 of 8 killed (cleanup before the fail call, no step-5 checkpoint, cleanup touching the active run, version status on a requeue, enqueue conflict code, retriable mapping, size limit, lost lease).
- `pnpm exec tsc --noEmit` 0; `pnpm exec eslint .` 0 errors, 11 warnings (baseline); unflagged `pnpm exec vitest run` exit 0, 2657 passed, 825 skipped.
- `credit_ledger` 1892 before and after the Python runs.
- `pnpm exec next build` exit 0 (detached worktree at `ed17f4a`; no TypeScript changed in this card).
- After the review fixes: `uv run pytest -q` with the local stack 515 passed; teardown left 0 `B9S3C-` rows.

Reviews (separate agents, 2026-12-09):
- Dev lens: "fix first". Fixed: the lease gap (choice 7), the body-size gap (9), the `api.py` boundary (10), terminal-failure leftovers (8), fsync (10), test gaps (cancel after step 5, own heartbeat, malformed ids on every route). Kept: choice 3 (date reading) and choice 5 (exit 3). Re-check: five of six fixed; the terminal cleanup ran before the fail call without a lease check, so it moved after the fail call. Mutant for the old order killed.
- User lens: four MAJOR, all fixed: README section "Documents and ingestion" (order, curl example, `RAG_STORE_DIR`, worker command, re-run rules, a table per route error and per job `error_code` with the action), and the per-pass stderr line (choice 6).

Open, needs Ivan:
1. **Duplicate versions under concurrent registration.** `document_versions` has no unique key on `(document_id, declared_version)`, so two simultaneous `POST /documents` with the same file and label can both insert a version. Recommend a one-line migration: `create unique index on public.document_versions (document_id, declared_version)` (check the local table for existing duplicates first). The route would then answer 409 `CONFLICT` to the loser. Not done here: the card adds no migration.
2. Re-registering with a date when the stored version has none drops the date silently (200). The forms `register` fills it in, unaudited (same open question as `set-effective-from`).
3. The same PDF under two labels gives two indexed versions with identical chunks, and nothing supersedes the older one. S3-D retrieval will see both.
