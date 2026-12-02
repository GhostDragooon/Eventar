# Handoff 2026-11-30: B9 cards S2-A and F1-A built, reviewed, committed locally

Prior handoff: `handoff_20261130-b9-r3-forms-test-flag-ci.md`. Session task: "review the handoff, and continue with the RAG execution plan". Card hand-backs: `rag/B9-S2-A.md`, `rag/B9-F1-A.md`.

## §0 Ivan's action list

**STATUS (2026-12-02):** `20261126160000` is on Seoul. The line below is the 2026-12-01 state apart from its Seoul wording.

**STATUS (2026-12-01, late):** both cards, the approval holes, version order, link and unlink are committed (`ee2dd51`, `c196d6e`), pushed, and on Seoul through `20261126150000` (push and migration by session [MVP readiness walk]). **Retire is built, reviewed, committed (`d553d10`) and pushed 2026-12-01** (`20261126160000`). CI `replay` and `ledger-tests` passed on `f839247` (run 46680179909). Applied to Seoul 2026-12-02 (your go: "Apply to Seoul").

**NOT RUN (never report any of these as passed)**
1. ~~CI job `ledger-tests`~~ passed on `fd0f72f` (run 46672860597).
2. ~~`scripts/ci/replay-and-verify.sh` with check 7~~ passed in the same run (job `replay`).
3. Re-probe of the last R3 card edits.
4. Dev lens, user lens and backtest for the CI job (previous session).
5. ~~A replay from zero including `20261126160000`~~ passed in CI on `f839247` (run 46680179909). (Session [MVP readiness walk] reported a local replay PASS through `20261126150000` on 2026-12-01, with an edited copy of the script: reset line removed, container renamed.)
6. Re-probe of the card text written for retire.

**Decide (recommendation first)**
1. **Commit the two cards.** Done 2026-11-30.
2. **Older document version after a newer one.** Refused as of 2026-11-30 (your go; `20261126130000`), inside one document only. Three questions follow from its reviews (detail `rag/B9-F1-A.md`):
   - a. **Publisher revision.** Done 2026-12-01 (your go: "Yes, link them"; `20261126140000`). Card F2-A has `register --supersedes <template-id>`. Your veto-able choices are listed in `rag/B9-F1-A.md`.
   - a2. **Unlink.** Done 2026-12-01 (your go: "Yes, add unlink"; `20261126150000`).
   - a3. **Retire a withdrawn revision's map.** Done 2026-12-01 (your go: "Yes, after commit"; `20261126160000`; on Seoul since 2026-12-02). Committed 2026-12-01 (your go: "Commit the working tree changes with a sensible message"), pushed (your go: "Push f839247").
   - a5. **A withdrawn PDF can still be approved again.** Recommend: add a `withdraw-document` command to card F2-A (existing function, no migration; running `approve-document` again reopens it). Alternative: a function change that blocks it for good.
   - a6. **Staff cannot find the approved map or the links.** Recommend: `show` prints the document's approved template id, its links and effective dates, added to card F2-A. Alternative: a `list` command.
   - a4. **Restoring a cited map is impossible** (no citation command, no map export). Recommend: add `cite` to card F2-A before it runs.
   - b. **Withdrawn newer version** blocks the older one with no recovery. Recommend: a withdrawn version stops blocking.
   - c. **Undated versions** can invert the order. Recommend: refuse approval when two versions cannot be ordered by `effective_from`, and `register` takes `--effective-from`.
3. **Direct write to `review_status`.** `service_role` can `UPDATE document_versions.review_status`, which skips the audited approval (Stage 1; Seoul privilege not read). A grep of `services/rag_api/src`, `app`, `lib` and `scripts` found no caller. Recommend: revoke (table revoke, then re-grant the other columns) with a matrix row.
4. **Advance approval and dates (veto-able).** Approval refuses a template version that starts tomorrow, and dates are UTC, so "today" in Hong Kong starts at 08:00. Recommend: keep the refusal; decide the date rule from the organiser-timezone rule before staff use it.
5. **Rejected evaluation cases** are still scored (S2-A). Recommend: exclude them and report the count.
6. **Still open from the earlier handoff:** reply "delete them" for 267 unreferenced test bodies (`A2-CUM` 53, `A2-MAN` 53, `A2-MISS` 53, `MB-AMBIG` 54, `MB-ORPHAN` 54); accept the R3.9 defaults (recommend all) and packages (recommend approve); give the Stage 3 go (recommend yes, after Stage 2 cards).

**Execute (only you), in order**
1. ~~Push~~ done 2026-12-01 (`origin/main` = `f839247`). ~~Seoul~~ done 2026-12-02 (`20261126160000`).
2. Put HKCP, MCHK and Allied Health rule files in `scratch-demo/rag-corpus/`.
3. Put at least three form templates in `scratch-demo/rag-forms/` (fillable PDF, flat PDF, DOCX with a PDF copy of the same base name).
4. Answer the `PTB` / other Allied Health boards question (R3.9 item 2) and supply or allow Noto Sans HK Regular (item 6).

**Queued for Claude**
1. Work for Decide 2, 3 and 5, after your answers.
2. **B9-S2-C** (S2-A is done) and **B9-F3-A** (F1-A is done). Start on your go.
3. Add to card **B9-F2-A** before it runs: a command that adds a citation; refusals that name the field and citation; `show` lists what blocks approval.
4. Add to the ingestion card: define `chunks.content_sha256` (SHA-256 of the UTF-8 text is implied, never stated).
5. Re-probe the five R3 cards; read the first `ledger-tests` CI run after a push.

**Other sessions**
- [MVP readiness walk] finished 2026-12-01: pushed to `629a382`, Seoul through `20261126150000`, tree and `docs/` released.
- [MVP readiness plan] reported on 2026-11-30: its `:3100` server is stopped and it runs no further tests or database work.
- `tests/rls/rag_read_scope.rls.test.ts` and `supabase/seed.sql` also hold other sessions' hunks.

---

## What happened

1. **B9-S2-A:** new Python evaluation scaffold in `services/rag_api/evaluation/` (case schema, nine metrics, stub pipeline, runner) with three test files. Review findings in the runner were fixed test-first.
2. **B9-F1-A:** two migrations copied from the spec (`form_templates`, `form_fields`, `form_field_citations`; five functions), seed revoke block, CI check 7, RLS tests, regenerated schema summary.
3. **Reviews:** separate dev-lens and user-lens agents; no blocker. Findings in the spec SQL are listed in `rag/B9-F1-A.md`.
4. **Approval holes closed** (`20261126120000_rag_forms_approval_guards.sql`): older draft after a newer map, unusable template version, rewritten cited chunk. A second review found that a stored chunk hash disagreeing with its text could block every approval or let a rewrite through; the citation now stores the hash of the quoted text. The unapplied proposal file was deleted.

## Verification

| Check | Result |
|---|---|
| `uv run pytest -q` | 146 passed, 1 skipped |
| Mutations on S2-A guards | 16 killed; 1 survivor was redundant code, removed |
| `pnpm test:rls` run 1 (before the code) | 21 failed, 628 passed, 31 skipped (expected RAG failures plus 4 audit-chain timeouts) |
| Run 2 (grant injected) | exactly 1 failure, the injected one; 679 passed; grant revoked |
| Run 3 (final) | 63 files, 680 of 680 |
| `service_role` insert on the three form tables | `f`, `f`, `f` |
| `tsc` / `eslint` | 0 / 0 errors, 11 warnings |
| `vitest run`, unflagged | 248 files passed, 67 skipped; 2431 passed, 723 skipped |
| `next build` | exit 0 |
| Backtest of the form functions, rolled back | refusals fired; supersede and audit payload correct; chain 0 broken; 0 rows left |
| **After the approval fix:** `pnpm test:rls` fail-first runs 4 and 6 | the new cases failed as expected (run 6 also had 2 load timeouts) |
| `pnpm test:rls` run 7 (final) | 694 of 694 |
| Guard clause mutants, rolled back | 12 of 12 killed |
| Two-session lock probe | version withdraw and older approval block; cited chunk rewrite does not (not locked) |
| `tsc`, `eslint`, `vitest run`, `next build` on the final tree | 0; 0 errors, 11 warnings; 2431 passed, 737 skipped; 0 |

Static gates ran on a copy of the whole uncommitted tree, so they include the previous session's test edits. That closes its NOT RUN item 3.

## Paths in the commit

- New: `services/rag_api/evaluation/`, `services/rag_api/tests/test_case_schema.py`, `test_metrics.py`, `test_runner.py`, `supabase/migrations/20261126100000_rag_forms_schema.sql`, `20261126110000_rag_forms_definer_functions.sql`, `supabase/migrations/20261126120000_rag_forms_approval_guards.sql`, `docs/plans/rag/B9-S2-A.md`, `B9-F1-A.md`, this file. Also `docs/plans/rag/B9-F1-A-schema-spec.sql` (written by the earlier B9 session; F1-A copies from it).
- Modified: `supabase/seed.sql` (final `-- B9 forms.` block only), `scripts/ci/replay-and-verify.sh` (check 7), `tests/rls/rag_audited_table_writes.rls.test.ts`, `tests/rls/rag_read_scope.rls.test.ts`, `docs/db/SCHEMA_SUMMARY.md`, `docs/DEFERRED.md` (one row only; other sessions' rows stay uncommitted), `docs/plans/PROJECT_STATE.md` (B9 lines).
- Do not stage: `services/rag_api/.claude/`, `supabase/migrations/.claude/` (hook marker files).

## State at write time

- Local database: newest migration `20261126120000` (edited and re-applied by `psql`; history holds its first text, functions match the file); `credit_ledger` 1775 rows (this session ran `test:rls` 7 times); `form_templates` 0.
- One permanent local audit row from the lock probe (`body_rule_content_changed`, `BTF2-BODY`); chain 0 broken.
- `scratch-demo/locks/test-rls.lock` free. `dev-3100.lock` is stale (2026-11-21).

## Gotchas

- Editing an applied migration file leaves the local database behind. Add a new migration.
- `lsof` shows another session's server on `:3100`: run `next build` on a copy.
- A `cd` into a subfolder makes the autoharness hook write marker files there. Use absolute paths.

Addendum 2026-11-30 (Decide 2): graphs and the vault note are not refreshed for it.

Addendum 2026-12-01 (revision links and unlink): `test:rls` 729 of 729; gates and reviews in `rag/B9-F1-A.md`; everything uncommitted. Vault note updated 2026-12-01. Repo graph and vault graph are **not** refreshed for it: session [MVP readiness walk] is snapshotting and committing the tree; refresh them after its commit.

Addendum 2026-12-01 (retire): `20261126160000`, RLS tests, card B9-F2-A. `test:rls` 737 of 737; 14 of 14 mutants; dev and user reviews in `rag/B9-F1-A.md`.
Committed paths: `supabase/migrations/20261126160000_rag_forms_map_retire.sql`, `tests/rls/rag_audited_table_writes.rls.test.ts`, `docs/plans/2026-08-29-rag-execution-plan.md`, `docs/plans/rag/B9-F1-A.md`, this file, `docs/plans/PROJECT_STATE.md`, `docs/architecture/B9-admission-2026-08-29.md`, `docs/db/SCHEMA_SUMMARY.md`; the repo graph in a second commit. Left uncommitted, owned elsewhere: `.claude/skills/` changes and `docs/crm/`.

Pushed 2026-12-01: `629a382..f839247`.

Addendum 2026-12-02: `20261126160000` applied to Seoul with `supabase db push --linked`. The dry run listed that one file. After: 192 listed, 0 mismatched; function body hash, definer flag, search path and execute grants equal local; 0 retire audit rows on Seoul (nothing was retired).

Next: Ivan answers Decide a6, a5 and a4.

Closing: repo graph done (2026-12-01) · vault note done (/Users/ivan/Desktop/Eventar/20 — Roadmap/B9 R3 — Official-Form Fill (2026-11-29).md) · vault graph done (2026-12-02)
