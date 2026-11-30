# B9-F1-A forms schema and grant tests

STATUS: DONE (2026-11-30, committed on `main` 2026-11-30, not pushed; local database only). The three approval holes are closed by `20261126120000` (Ivan, 2026-11-30: "Yes, close them").

Changed: `supabase/migrations/20261126100000_rag_forms_schema.sql`, `20261126110000_rag_forms_definer_functions.sql` (spec text, byte-compared); **`20261126120000_rag_forms_approval_guards.sql`** (replaces `rag_approve_form_map` and `rag_add_form_field_citation`); `supabase/seed.sql` (final `-- B9 forms.` block only); `scripts/ci/replay-and-verify.sh` (check 7); `tests/rls/rag_audited_table_writes.rls.test.ts`; `tests/rls/rag_read_scope.rls.test.ts` (its `mustDelete` hunk is older work); `docs/db/SCHEMA_SUMMARY.md` (generated; also lists another session's four `20261125*` migrations); this file.

What approval now refuses:
1. An older draft after a newer map version of the same template version was approved, also when that newer map is now superseded.
2. A draft on a template version that is superseded, withdrawn, archived or outside its effective dates.
3. A map whose cited chunk text changed after the citation was added. A citation now stores the SHA-256 of the quoted chunk text; `chunks.content_sha256` plays no part.

Applied: `supabase migration up --local`. `20261126120000` was then edited (review fix) and re-applied with `psql --single-transaction`; local migration history holds its first text; database functions match the file [X]. Seoul not touched. Execute on both functions: `service_role` only [X]. `service_role` insert on the three form tables: `f` [X].

`pnpm test:rls` runs: 7, all under the lock.

| Run | Purpose | Result [X] |
|---|---|---|
| 1 | fail first, cards | 21 failed, 628 passed, 31 skipped (expected RAG failures, 4 audit-chain timeouts) |
| 2 | grant injected | 1 failed (the injected grant), 679 passed; revoked |
| 3 | card final | 680 of 680 |
| 4 | fail first, three holes | 9 failed (the 9 new refusals), 681 passed |
| 5 | after the migration | 690 of 690 |
| 6 | fail first, citation hash | new case failed as expected; also 1 test timeout (5 s) and 1 hook timeout (10 s) under load, 24 skipped |
| 7 | final | 694 of 694 |

Mutants, rolled back [X]: 12 of 12 guard clauses killed.
Two sessions [X]: while an approval is open, withdrawing the template version and approving the older map both block; rewriting the cited chunk goes through (see Not covered). Run before the citation-hash edit; the lock statements did not change.
Backtest, rolled back [X]: every earlier refusal still fires; supersede and audit payload correct; chain 0 broken.

Gates, final tree: tsc 0 · eslint 0 errors, 11 warnings · vitest 248 files passed, 67 skipped; 2431 passed, 737 skipped · build 0 [X]
Python gates: pytest 146 passed / 0 failed / 1 skipped (S2-A tree, unchanged since)

Reviews of `20261126120000`: dev lens and user lens, separate agents, no blocker. Fixed: a stored chunk hash that disagreed with its text could block every approval, or let a rewrite through; two missing test cases.

Not covered:
- A chunk or cited rule version changed during or after approval: not locked. The map hash pins the cited text hash.
- Advance approval: a template version that starts tomorrow is refused. Dates are UTC `current_date`, so a version effective today in Hong Kong is refused until 08:00.
- Refusals name no field or citation. A staff member cannot find the stale citation from the message.
- An older **document** version's map can supersede a newer one (not checked; ruling open).
- `service_role` can set `document_versions.review_status` directly, skipping the audited approval (`has_column_privilege` true).
- Older minors: blank quote `' '` accepted; duplicate `pdf_field_name`, condition cycles and a wrong registry version accepted; raw constraint names on duplicate or malformed citations.
- No RLS test for cross-organisation citation or approval-time source ineligibility (backtest covers both).

Deviations: gates ran on an rsync copy; `--maxWorkers=4` and `--reporter=verbose`; two test timeouts raised (20 s describe, 30 s hook).
Needs from other cards: B9-F2-A has no command that adds a citation. The ingestion card must define `chunks.content_sha256` (forms no longer depend on it).
Executor: Claude Sonnet 5.5, Claude Code
Committed: 2026-11-30 on `main`, not pushed.
Fixtures created: none left in tables. **One permanent local audit row** (`body_rule_content_changed`, body `BTF2-BODY`, since deleted): the two-session probe committed a body insert, which a trigger audits. 6 `b9s1a-r-*` organisations and 2 staff rows dated 2026-11-21 predate this card.
Suggested commit message: `feat(rag): B9-F1-A form template schema, definer functions, approval guards and tests`
