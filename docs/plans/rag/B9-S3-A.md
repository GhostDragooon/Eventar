# B9-S3-A lexical index, search, trace and job definers

STATUS: DONE (2026-12-09). Written by the failed S3-A session (2026-12-07), verified and committed by the session "Hanfoff RAG building".

Changed:
- `supabase/migrations/20261208100000_rag_stage3_lexical_and_jobs.sql`: byte-identical to `docs/plans/rag/B9-S3-A-schema-spec.sql` (`cmp` exit 0). Applied locally only (`supabase migration list --local` lists it); 28 `rag_%` functions (17 + 11). Not on Seoul.
- `tests/rls/rag_stage3.rls.test.ts` (prefix `B9S3A`), this file.

Gates (2026-12-09):
- `pnpm test:rls --maxWorkers=4`, run alone under `scratch-demo/locks/test-rls.lock`, local-stack env from `supabase status -o env` (127.0.0.1 guard): `Tests 2 failed | 780 passed (782)`, `Test Files 2 failed | 63 passed (65)`. NOT CLEAN.
  - The 2 failures are 5 s timeouts on the audit chain: `tests/audit/chain.test.ts` "authenticated cannot call write_audit_event directly (D1)" and `tests/rls/accrediting_body_rule_audit.rls.test.ts` "the audit chain still verifies". Same class as the 2026-12-07 run (`verify_audit_chain` on the large local `audit_events` table). Neither file touches Stage 3. Not rerun alone: the flag rule forbids `RLS_TESTS=1` outside `pnpm test:rls`.
  - `rag_stage3.rls.test.ts` passed: it is not among the failures, it wrote fresh `rag_job_*` audit rows (claimed 5, advanced 3, enqueued 3, retried 3, failed 2, cancel requested 2, cancelled 1, completed 1, lease expired 1), and its teardown left 0 `B9S3A-` jobs and 0 `rag/B9S3A/` documents.
  - A first, bare run had no local env: the guard in `tests/helpers/clients.ts` stopped all 65 files before any write (0 tests ran).
- `credit_ledger`: 1889 before, 1892 after (+3, from the RLS suite's ledger files; nothing deleted).

Dev-lens review (separate agent, 2026-12-09): "commit as is", no BLOCKER. Every card test step present and not weakened; `JOB_CALLS` is exactly the 9 job definers. Open MINOR: the `afterAll` deletes are not each guarded, so one failing delete could leak the auth users and the organisation (the R4.2 `finally` rule names only the Python tests).
