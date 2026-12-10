# B9-S4-A hand-back — index functions, three embedding tables, grant tests (2026-12-10)

Card: `docs/plans/2026-08-29-rag-execution-plan.md`, Revision R5, B9-S4-A, with R5.4 items 5, 6, 10, 11 and 12. Status: **DONE. Committed and pushed as `d2b35f53`. Not on Seoul.**

## Files
- `supabase/migrations/20261211100000_rag_stage4_index_functions.sql`:
  - trace definer v2 (`p_vector_ranks`, `p_fused_ranks`, both defaulted);
  - `rag_resolve_embedding_index`;
  - `rag_close_retrieval_index_assignment`.
- `supabase/migrations/20261211110000_rag_emb_0b6e00f0_mock.sql`, `…120000_rag_emb_0b6e0001_bge_m3.sql`, `…130000_rag_emb_0b6e0002_qwen3.sql`. Each file holds:
  - its index row, with a fixed id;
  - an audit event;
  - its `emb_*` table, grants and RLS;
  - its `rag_vector_search_*` function;
  - a grant self-check.
  The files are copied from `docs/plans/rag/B9-S4-A-schema-spec.sql`; only the header comments were changed (R5.4 item 10).
- `supabase/seed.sql`, `-- B9 RAG.` block:
  - the three tables are added to the `anon` and `authenticated` revokes;
  - a new `revoke update … from service_role` statement (R5.4 item 11).
- `tests/rls/rag_stage4.rls.test.ts` (new): grants, search, resolver, close, trace v2.
- `tests/rls/rag_audited_table_writes.rls.test.ts`: one seed-mirror `it` per `emb_*` table.

## Gates
| Gate | Result |
|---|---|
| Spec proof inside `BEGIN … ROLLBACK` | all smoke checks as expected; 0 objects left after rollback |
| `supabase migration up --local` | 4 applied |
| `has_table_privilege` | `service_role` update false and insert true on `emb_0b6e0001`; `anon` select false |
| `pnpm exec tsc --noEmit` | 0 |
| `eslint` on the two test files | clean |
| `pnpm test:rls`, run 1 (default workers) | 795 of 800. 3 failures in my new seed check: its regex was anchored and a comment line precedes the statement; fixed. 2 audit-chain timeouts (`57014`, 5 s), the known flake in `docs/DEFERRED.md` row 9. `verify_audit_chain` run alone: 226,507 rows, 0 invalid |
| `pnpm test:rls --maxWorkers=4`, run 2 | **66 of 66 files, 800 of 800 tests passed** |

Both runs were under `scratch-demo/locks/test-rls.lock`, and each run adds permanent local ledger rows (accepted residue).

## State left
- Local only: 3 index rows. Mock `active` (the test helper walked it there; R5.4 item 5 says it stays). bge-m3 and Qwen `draft`.
- 0 assignments; 0 `emb_0b6e00f0` rows.

## Not done here
- Seoul: the four migrations wait for Ivan's go.
- Commit and push: done, `d2b35f53` (Ivan, 2026-12-10).
