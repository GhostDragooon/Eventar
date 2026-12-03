# B9 rulings 2, 3 and 5 (forms command line, approval order, review_status guard, rejected cases)

STATUS: DONE locally (2026-12-03). Reviewed by two separate agents, fixes applied. Committed `69f0d54` and pushed to `origin/main` 2026-12-04. Migration applied to Seoul 2026-12-04 on Ivan's go (`supabase db push --linked`).

Authority: Ivan, 2026-12-03, "Yes, as recommended", answering the `docs/plans/handoff_20261130-b9-s2a-f1a.md` §0 "Decide" rulings 2, 3 and 5.

## What changed

Ruling 2 (forms command line and approval order)
- `cite`: adds a staff citation to a field (`rag_add_form_field_citation`, kind `staff`). A blank quote, or one over 240 characters, exits 1.
- `withdraw-document`: records a `withdrawn` approval for a document version (`rag_record_document_approval`). A blank `--reason` exits 1. If the map is still approved it says so and names `retire` as the next step.
- `show`: prints the document's file, version, `effective_from`/`effective_to`, approved template ids, links (`replaces` / `replaced_by`, with the other form's approved templates), and `document_review_status` (`withdrawn` when the latest approval row is a withdrawal).
- `register --effective-from YYYY-MM-DD`: sets the date on a new version. On an existing version a set date that differs exits 1 (a set date is never changed); a missing date is filled in by one conditional PATCH (`effective_from is null`).
- Approval order (migration `20261203100000_rag_forms_withdrawn_order_review_guard.sql`):
  - A version whose latest approval row is `withdrawn` no longer blocks an older version (`rag_version_withdrawn`, invoker, closed to all API roles).
  - `rag_approve_form_map` refuses when two versions of one document cannot be ordered (either date missing, or equal dates). The message names the blocking version.
  - `rag_record_document_approval` now takes the `rag_form_revisions` advisory lock, so a withdraw cannot race an approve.

Ruling 3 (`document_versions.review_status`)
- Insert and update revoked from `service_role` at table level, then re-granted on every column except `review_status`. Only the definer function moves it. Same block in `supabase/seed.sql`. `scripts/ci/replay-and-verify.sh` check 8 asserts the grants. Matrix row in `tests/rls/rag_audited_table_writes.rls.test.ts` with 42501 negative tests.

Ruling 5 (evaluation runner)
- Cases with `review_status: "rejected"` are validated but not scored. The report has the new required field `rejected_case_count`; stderr prints "<n> rejected case(s) not scored". A rejected case needs no trace. If every case is rejected the runner exits 1.

## Gates

- pytest (local stack env): 416 passed, 0 skipped.
- tsc: 0. eslint on the changed TypeScript: clean.
- `test:rls` (local stack env exported, under `scratch-demo/locks/test-rls.lock`): run 3 had 3 failures and run 4 had 1, all `57014` statement timeouts in audit-chain tests of other files under load (peer session busy); run 5: 64 of 64 files, 756 of 756 tests, exit 0. The RAG matrix file passed in every run. A first attempt ran 0 tests because `.env.local` points at Seoul and the guard in `tests/helpers/clients.ts` refused it; nothing was written.
- Mutants:
  - Python: each guard in `forms.py` (blank reason, quote length, date equality, PATCH condition, lost-race exit, withdrawn latest-row rule) killed by a test.
  - SQL, run against the local function with `tests/test_forms_integration.py`: `n.id <> o.id` removed (survived once, then killed by a new same-version second-map case); `>` to `>=` (equivalent: equal dates are refused by the earlier check); withdrawn filter removed (killed); tie rule removed (killed).
  - Gap: the null-date clauses (`n.effective_from is null`, `o.effective_from is null`) were not mutated one at a time. They are covered only by the RLS tests.
- Not run: the unflagged `vitest run` and `next build`. No app code changed.

## Veto-able choices

1. `register` fills a missing `effective_from` with an unaudited PATCH (conditional, so it cannot overwrite). Needed because an undated version could never be given a date. Marked `ponytail:` in the code. Alternative: an audited `set-effective-from` definer function (not built).
2. `rag_record_document_approval` gained the advisory lock. This changes a function the Stage 1 migration owned.
3. Only a withdrawn LATEST approval row counts. A rejected latest row still blocks.
4. `cite` limits the quote to 240 characters in the CLI as well as the database.
5. The approval refusal names the oldest blocking version (`order by created_at, id`), not every blocker.

## Gaps and open questions for Ivan

- No concurrency test for withdraw versus approve. The lock is there; it is proven by reading, not by a race.
- Refusals still name no field or citation (not in these rulings).
- Should there be an audited `set-effective-from` command (see veto-able choice 1)?
- The other open Decide items in the F1-A handoff are untouched.

## Deploy

Applied to Seoul 2026-12-04 (list shows it on both sides; read-only checks: `review_status` has no INSERT or UPDATE for anon, authenticated or service_role; `service_role` keeps `effective_from` UPDATE and `declared_version` INSERT; `rag_version_withdrawn` has no EXECUTE for any API role; the lock and the `cannot be ordered` refusal are in the deployed functions). The future Singapore project gets it at Stage 8. Rollback is in the migration header.

Executor: Claude Sonnet 5.5, Claude Code
Fixtures created: none left (`b9f2a-` organisations count 0 after the last run).
Suggested commit message: `feat(forms): B9 rulings 2, 3, 5 (cite, withdraw-document, show, approval order, review_status guard, rejected cases)`

Closing: repo graph done (2026-12-03) · vault note done (/Users/ivan/Desktop/Eventar/20 — Roadmap/B9 Rulings 2, 3, 5 — Forms CLI, Approval Order, Review Guard (2026-12-03).md) · vault graph done (2026-12-03)
