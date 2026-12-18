# System check report (2026-12-18) — STOPPED at C3c, no tag

Stop rule applied: C3c failed one case that is not one of the six findings. Logged, not fixed, `system-check-passed` not tagged. Checks after C3c were not run.
Base: criteria `b9c67089` (frozen), clean room = fresh clone, project_id `cleanroom`, own `HOME`, `supabase start` then `supabase db reset` (212 migrations). Private inputs came from a read-only copy; the reviewed canonical store was in place (161 child chunks on ingest).

| id | check | command | expected | observed | evidence |
|---|---|---|---|---|---|
| C0 | criteria committed first | `git log` | one commit, file unchanged after | `b9c67089` | `system_check_criteria.md` |
| C1a-c | coverage map | `c1_map.py funcs.txt` | 0 unmapped, written reason for untested | 12 routes mapped; 137 functions: 29 mapped, 108 untested with reason (CPD platform, `pnpm test:rls`, not run here); 0 unmapped | `C1_coverage_map.md` (`659d2179`) |
| C2 | journey via API, real JWTs, coverage | `journey.py` | answer key match, byte-identical regenerate, drift empty, combined coverage committed | 9/9 steps pass; Christmas 20 right 0 wrong, verified, complete; regenerate x2 = created = `a542953a…`; drift `[]`; combined coverage 55% of 4349 statements (`worker/ingest.py` 66%, `parsers/pdf.py` 91%) | `C2/journey.json`, `C2_coverage_report.txt` (`56c110dc`) |
| C3a | DB grant grid | `c3a_grid.sql` + `c3a_check.py` after `db reset` | every cell matches | 60 tables x 3 roles x 4 ops = 720 cells, 0 mismatches across statement result, `has_table_privilege`/column privilege, ACL; `event_application_snapshots` INSERT/UPDATE/DELETE from anon, authenticated, service_role all 42501 permission denied (`584113cf` holds); credit_ledger, audit_events, practitioner_licences doctrine cells hold; 0 tables without RLS; 0 anon write cells | `C3a_*` (`134ae5b9`) |
| C3b | application grid | `c3b_grid.py` | each cell equals its expected status | 12 routes x 4 callers = 48 cells, 0 mismatches (expected values written before the run) | `C3/C3b_cells.json` (`6aef3720`) |
| C3c | job transitions | `c3c_jobs.py` | listed transitions only; duplicate key gives 409 `JOB_ALREADY_ACTIVE` | **FAIL 1 of 21 cases.** 20 pass: max attempts (3) ends `processing_failed`, no re-claim, retry from failed and cancelled, cancel while processing keeps the status until the worker finishes, wrong worker refused (55000), cancel/retry in a wrong state 409 `JOB_STATE`, every observed transition in the allowed set. Failing case: the same idempotency key sent twice returns 202 and the same job id, not 409 | `C3/C3c_cases.json` |
| C3d | schemathesis | not run | | stopped | |
| C4 | fault injection | not run | | stopped | |
| C5a-f | six findings | not run | | stopped | |
| C6 | reproduce.sh | not run | | stopped | |

## The failing case
Criterion (from your request): a duplicate idempotency key gives 409 `JOB_ALREADY_ACTIVE`.
Observed: `rag_enqueue_processing_job` does `insert … on conflict (idempotency_key) do nothing`, then returns the existing job id. The API answers 202 with the same job. 409 `JOB_ALREADY_ACTIVE` appears only for a second job on the same version under a different key (tested, passes). One key reused for another version gives 400 (tested, passes).
So the code is a deliberate idempotent replay, and the criterion describes a different behaviour. This is your decision, not a defect I should fix: either the criterion changes to "same key returns the same job, 202", or the API changes to refuse a replay. I changed neither.

## Logged, not fixed
- 33 grants have no matching RLS policy (`C3a_grant_without_policy.txt`): 15 anon SELECT, 18 authenticated write grants. Default deny makes them inert today, but a later permissive policy would activate them. Includes anon SELECT on `credit_ledger`, `audit_events`, `consent_records`, `participation_evidence`. Not verified with data rows (the grid ran on an empty database).
- Coverage 55%: `worker/forms.py` 20%, `worker/indexes.py`, `worker/login.py`, `forms/grid.py`, `verify/*`, `schemas.py` at 0% in the journey.
- 108 of 137 database functions are not exercised here (reasons in the map).
- Journey retrieve used evaluation mode on the arctic index with the frozen reranker settings; normal mode was not exercised.
- `coverage combine` skipped one data file (not investigated).
- Tools `strace`, `syft`, `schemathesis` are not installed here (needed by C3d, C5a, C5e); not installed because the run stopped first.

## Not tested
UI, Word rendering, checked-box glyph, anything after C3c, Seoul (untouched), the original `Eventar` stack (untouched).

## Update 2 (pass resumed, usage limit reached mid-pass, NOT complete, no tag)
Amendment 1 committed (`3b5641a8`). Results: C3c 22 of 22 pass (`16122812`); C3d schemathesis 593 cases, 0 server errors, 0 schema mismatches, cap `--max-examples 25` (`3db41533`; caveat: 8 operations mostly returned 404 under fuzz, so their core logic is covered by C3b/C3c, not by fuzz); C4 19 of 19 pass (`d0dc1e58`; one earlier run killed the DB mid-request and got 500 `DATABASE_ERROR`, which README lists as documented; a later run got 200; no job stuck; no job type calls Ollama). C5 F1+F5: README groups, Makefile groups, tests make their own staff row and look up the HKCP body by short name: 15 passed from a fresh `db reset` with no hand-made fixtures.
Not run: C5 F6 (Docker/syft), fail-open config, F7 (traced inputs, harness commit), F8, claims, C6 reproduce.sh, C2 coverage split, Stage 8 grant note, ponytail-review over `b7035d11..HEAD`, push. Lines not run are BLOCKED/NOT RUN: the tag is withheld.
