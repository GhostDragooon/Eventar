# System check criteria (frozen 2026-12-18)

Defined before any check ran. This file does not change after its commit. A later correction goes in the report, not here.
Scope: RAG, API, database, jobs, forms, snapshots, Docker image. Not the UI. Word rendering and the checked-box glyph are not tested.
All checks run on a disposable clean-room stack: fresh clone, own `HOME`, project_id `cleanroom`, `supabase start` from empty. The stack is torn down at the end (0 containers).
Not touched: Seoul, the original `Eventar` local stack, frozen components (`scope_v1.json` content, `scope.py`, `gate.py` thresholds, `routers/retrieve.py` logic except where finding fixes below name them). The holdout set stays sealed: no decision, threshold or fix is based on holdout scores or margins.
Tagging: `system-check-passed` only if every check below passes. Otherwise no tag, stop with the report table.
Evidence directory: `docs/plans/system_check/` (one file per check id).

Application database schemas included in C1c and C3a: `public`, `app_private`.
Excluded: `pg_catalog`, `information_schema`, `auth`, `storage`, `graphql`, `graphql_public`, `realtime`, `extensions`, `vault`, `net`, `pgsodium`, `supabase_functions`, `supabase_migrations`, any `pg_*`.
Schemathesis example cap: `--max-examples 25` per operation.

## Checks

| id | check | command | expected |
|---|---|---|---|
| C1a | Routes mapped | list `app.openapi()` paths x methods, plus `/health`, `/whoami` | every route maps to a check id or has a written reason; 0 unmapped |
| C1b | Make targets and scripts mapped | list every Makefile target and every file under `scripts/`, `services/rag_api/scripts` (if any), and every `python -m rag_api.*` entry point | same |
| C1c | DB functions mapped | `pg_proc` join `pg_namespace` for the included schemas | same |
| C2 | Journey via API with real JWTs, under coverage | register PDF, approve, enqueue, ingest, retrieve, form fill, snapshot, regenerate, drift; `coverage` with `COVERAGE_PROCESS_START`, parallel mode, `coverage combine`; source `rag_api` + `forms` + worker modules; omit tests and site-packages | output equals Christmas answer key (20 right, 0 wrong); regenerate byte-identical to stored `output_sha256`; drift `[]`; combined coverage report committed |
| C3a | Database grant grid | after `supabase db reset` (clean-room only): for `anon`, `authenticated`, `service_role` x every application table x SELECT/INSERT/UPDATE/DELETE, compare `has_table_privilege` and a real statement result against `role_table_grants`, `pg_policies` and the expected matrix | every cell matches; `event_application_snapshots` refuses INSERT/UPDATE/DELETE from `authenticated` and `service_role` with SQLSTATE 42501 (confirms `584113cf`) |
| C3b | Application grid | callers: no token, authenticated user without staff row, `organiser_admin`, `eventar_staff` x every route | each cell equals its expected status |
| C3c | Job transitions | max attempts, cancel during processing, retry from failed, duplicate idempotency key | transitions only inside the defined set; duplicate key gives 409 `JOB_ALREADY_ACTIVE` |
| C3d | Schemathesis | OpenAPI dumped from `app.openapi()` to a file (the service serves none), ingest worker stopped, cap above | 0 responses with status 500; 0 schema-mismatched responses |
| C4 | Fault injection | stop DB, stop Ollama, stop file store, each during a request and each during a job | documented error or refusal; no job left outside the defined transitions |
| C5a | F7 traced inputs | Python audit hook on file opens during tune, holdout, `make e2e-hkcp`; hash every repo or store file opened | traced set equals manifest section; `git status --ignored` shows no dependency; fresh clone gives 208 chunks and 0 status changes on tune |
| C5b | Fail-open configuration | hash-pin every config file the gates read; `vacuity.py` empties, deletes a key, inserts NaN in each | service refuses to start or check refuses on every probe, including the 2 audit vacuities |
| C5c | F8 score drift | for the 13 drifted cases save top candidates, chunk ids, raw scores; same environment twice; then 3 single-factor tests (tie break by chunk id, fixed batch order, deterministic torch with fixed threads); stop after these 3 | scores equal exactly with the cause named and fixed, or cause stays open and reported with tune-only margin vs observed drift; holdout drift recorded, not analysed |
| C5d | F1 and F5 | README and Makefile list the uv groups; 5 integration tests create their own staff row and body id | full suite passes from empty, no hand-made fixtures |
| C5e | F6 Docker | exclude private dirs in `.dockerignore`; `import rag_api.main` works under `uv sync --frozen --no-dev` | image starts, import succeeds in image; `docker image save | tar -t` shows no private path; `syft` list has no docling, torch or hypothesis |
| C5f | Claims | recompute R@5 and MRR from saved tune rankings; commit the config hash recipe or remove the claim; reconcile Gate 3 (21 filled, complete=false) with item 16; rewrite handoff from these results only, old figures kept as superseded | each stated and evidenced |
| C6 | Independent reproduction | `scripts/reproduce.sh` from a fresh clone, reads `EVENTAR_PRIVATE_INPUTS`, refuses on missing file or hash mismatch, writes `results.json` (sorted keys, deterministic fields only) and `run_log.json` (not hashed); run in a second clean room with its own `HOME` | two `results.json` hashes equal; hash committed |

## Stop rules
- Only the six findings of C5 may be fixed (F7, fail-open config, F8, F1+F5, F6, claims). Any other failing check is logged, left unfixed, no tag, stop with the report.
- A failed fix from the six stops at its stated criterion; no tag.
- Stage only explicit paths. `git diff --cached --stat` before every commit.

## Amendment 1 (2026-12-18)
Added after the first C3c run. No line above this heading is edited or removed. Owner amendment; the code was not changed.
- Original C3c line: "duplicate idempotency key gives 409 `JOB_ALREADY_ACTIVE`". Superseded by the three lines below.
- Same key replayed on the same version: 202, the same `job_id`, and the job count for that version unchanged.
- A different key while a job is active on that version: 409 `JOB_ALREADY_ACTIVE`.
- Added case: the same custom key on a different `document_version_id` must never return the first version's job. Expected: a new job for the second version, or a refusal.
- Reason: the original criterion contradicted standard idempotency semantics. C3c now has 22 cases (the original 21 under this amendment, plus the added case).
- Tools (clean room only, not in `pyproject.toml` or `uv.lock`): schemathesis via `uvx`; syft as a container (fallback `docker run <image> uv pip list`, the report says which); F7 tracing with a Python audit hook on file opens.
- A check whose tool cannot run is `BLOCKED (tool missing)`; the pass continues and the tag is withheld.
- Pass-wide change: a failing or blocked check does not stop the pass; every check runs so the report is complete. Any failing or blocked line withholds the tag.

## Amendment 2 (2026-12-19, conditional)
Owner amendment, set before the T1+T2 run. No line above this heading is edited or removed. Applies to C6 and C5-F8 only.
- C6 and F8 pass if rankings are identical across clean rooms after treating chunks with identical text from the same document and page as one entry. Any difference involving chunks from different documents or pages fails.
- Reason: identical text from the same source is the same evidence.
- Conditional: if rankings are fully identical, the amendment is not used.
