# Handoff 2026-11-30: B9 form-fill plan (R3), test flag rule, CI ledger job

Prior handoffs: `handoff_20261124-ux-r8-door-rights-header-fit.md` (latest on `main`), `handoff_20261116-b9-stage1.md` (B9 Stage 1). Session "Eventar RAG execution plan", 2026-11-29 to 2026-11-30 HKT. This repo's handoff rule (`CLAUDE.md`) overrides the global `handoff` skill's path and format.

## §0 Ivan's action list

**STATUS 2026-11-30:** this handoff and `PROJECT_STATE.md` are committed, not pushed. Everything else from this session is **uncommitted**, including the files linked below. Base commit: `a3efc83`. The hosted database (Seoul) was not touched.

**NOT RUN (never report any of these as passed)**
1. CI job `ledger-tests`. It needs a commit and push of the job.
2. Re-probe of the last R3 card edits.
3. `tsc`, unflagged `vitest run` and `next build` for this session's test edits.
4. Phase checks for the CI job: dev lens, user lens, backtest.

**Decide (recommendation first)**
1. **Delete the leftover local test bodies.** `A2-CUM` 53, `A2-MAN` 53, `A2-MISS` 53, `MB-AMBIG` 54, `MB-ORPHAN` 54 (267 rows) have no `credit_ledger` reference. Recommend: delete, after a rolled-back counted dry run. Reply "delete them". `A2-SHIP`, `MB-ANAES`, `MB-PATH`, `MB-PSYCH`, `MB-ROLETAX` (270 rows) are pinned by ledger rows and stay.
2. **R3.9 defaults** (`2026-08-29-rag-execution-plan.md`, R3.9). Recommend: accept all, veto by number. Veto-able: 3, 5 (service-role lookup of event facts), 11, 12, 13. The ones that change filled output or gates: fillable templates are cleared before filling (11); full name stays blank if first or last name is blank (12); other `.env.local` values load during gates (13).
3. **New packages.** Each needs your go in the card's dispatch message. Recommend: approve. npm `@cantoo/pdf-lib` (a fork, chosen because upstream `pdf-lib` has had no release since 2021), `html-entities`, `pdfjs-dist`. Python `pypdf`, `python-docx`, `reportlab`, `pypdfium2`, `pillow`.
4. **Stage 3 (lexical retrieval) go.** Field citations need it. Recommend: yes, after the Stage 2 cards.

**Execute (only you), in order**
1. Put HKCP, MCHK and Allied Health rule files in `scratch-demo/rag-corpus/`. The folder does not exist yet.
2. Put at least three form templates in `scratch-demo/rag-forms/`: one fillable PDF, one flat PDF, one DOCX with a PDF copy of the same base name. The flat PDF must be a different file from that copy. The folder does not exist yet.
3. Say whether Allied Health boards other than `PTB` get an `accrediting_bodies` row (R3.9 item 2).
4. Supply Noto Sans HK Regular (about 5.7 MB OTF), or allow its download (R3.9 item 6). Chinese values wait for it.
5. Commit the rest and push, on your go. The CI job below runs only after the job is pushed. Stage by path: the tree holds other sessions' work.

**Queued for Claude**
1. Cards that need no files: **B9-S2-A** and **B9-F1-A**. Start on your go. Until the R3 files are committed, run them in this checkout, not in a worktree.
2. Re-probe the five R3 cards. The test-run edits after the third probe were not re-read by an independent agent.
3. After the push: read the first `ledger-tests` CI run.
4. Run NOT RUN items 2, 3 and 4 (no push needed).

**Other sessions**
- [MVP readiness plan] held `scratch-demo/locks/test-rls.lock` from 03:05 HKT on 2026-11-30 (released by 03:12), "gating uncommitted tree at a3efc83". That tree includes this session's edits. I have not seen the result. Its gate file records that you accepted the new G1 and S7 wording on 2026-11-30 (I did not witness that).
- The same session confirmed the test flag rule, removed the flag from its scratch gate scripts and recorded the rule in `mvp/GATES-mvp-ready.md`. I changed one line of its plan (`2026-10-11-mvp-execution-plan.md` section 4, Never rule 3). It has untracked migrations `20261125*`, applied to the local database.
- [Registrants UX refinements] is idle.
- An automatic skill patch also edits `eventar-static-gates` (line 17 changed at 02:48 on 2026-11-30).

---

## What happened

### 1. B9 revision R3 (Decisions Log Q55)
- Ivan changed the v1 target: **official-form fill**. RAG runs offline per template, staff approve a field map, the form fills from Eventar records and attendee typing, the attendee approves. No live retrieval, so ADR-0003 section 5 holds. Back end first; the attendee screen waits for Ivan's go.
- Rulings: revise the plan plus a short v0.1 brief; "no hard-coded rule packs" means cited, not invented; E3 stays (no digest before gate calibration); corpus is HKCP, MCHK and Allied Health; offline field map; values from Eventar records only; template types fillable PDF, flat PDF, DOCX (no scans).
- Files: `2026-08-29-rag-execution-plan.md` → "Revision R3" (R3.1 to R3.9, cards from about line 930); new `2026-11-29-rag-execution-plan-v0.1-brief.md`; new `rag/B9-F1-A-schema-spec.sql`; `../architecture/B9-admission-2026-08-29.md` addendum; `BLOCK-ARCHITECTURE.md`; `DEFERRED.md`; skill reference `rag-state-of-art-2026-11.md`. Vault: Decisions Log Q55, Index callout.
- The schema spec was proven inside a rolled-back transaction: 44 checks passed, 0 failed, database clean after. The smoke scripts were scratch files and are not committed, so card B9-F1-A re-proves the file. **No migration exists.** Local `form_*` tables: 0.

| Card | Content | May start when | State |
|---|---|---|---|
| B9-S2-A | Retrieval evaluation scaffold | now | not started |
| B9-S2-B | Retrieval seed cases | B9-S2-A done and rule files supplied | not started |
| B9-S2-C | Field model and field metrics | B9-S2-A done | not started |
| B9-F1-A | Forms migration and grant tests | now | not started |
| B9-F2-A | Template extraction and staff command line | B9-F1-A and B9-S2-C done | not started |
| B9-F3-A | Value resolvers and fill engine | B9-F1-A done | not started |
| B9-S2-D | Gold field maps for three templates | B9-S2-C, B9-F2-A, files, package go | not started |

- Card probe rounds (blocker / major / minor): 4 / 36 / 48, then 2 / 8 / 22, then 0 / 2 / 11. All findings are written in. The last two edits (third-round fixes and the test-run rule) are **unprobed**, so the cards are not proven complete.

### 2. Local test fixture cleanup
- 2026-11-29: deleted 55 fixture bodies (53 `A2-AMB-*`, 2 `B9S1A-*`), 53 licences and 53 test users, after a rolled-back dry run. 0 ledger references; the `audit_events` count did not change.
- Leak sources fixed: `tests/cpd/attendance_issuance.rls.test.ts` teardown and `tests/rls/rag_read_scope.rls.test.ts` (`mustDelete`). Body counts for `A2-AMB` and `B9S1A` did not rise across one run of each. Today both counts are 0.
- My error: I proved the first fix with a filtered flagged run of `attendance_issuance`, which MVP plan section 4 forbids. It wrote no ledger row.

### 3. Test flag rule
- Ivan, 2026-11-30: **"Only pnpm test:rls"**. Only that script sets `RLS_TESTS`. Recorded in R3.7 item 5, cards B9-F1-A and B9-F3-A, and the `eventar-static-gates` skill.
- Cost: B9-F1-A runs `pnpm test:rls` at least three times (steps 3, 9, 12). Each run adds permanent local ledger rows.
- 28 permanent `credit_ledger` rows appeared at 23:21:55 to 23:22:33 HKT on 2026-11-29. A flagged full `vitest run` from the MVP readiness session's script ran then. That session confirmed it and says four earlier batches are also its runs (I did not check those four).

### 4. CI job for the four ledger test files
- `attendance_issuance`, `event_freeze_trigger`, `set_event_cpd_config` and `confirm_credit_entry` are not in `pnpm test:rls`, and no CI step ran `vitest`. Under the new rule they ran nowhere.
- Ivan: **"Yes, add to CI"**. New job `ledger-tests` in `.github/workflows/replay-verify.yml`: fresh local stack on the runner, `RLS_TESTS=1`, the four files, `--no-file-parallelism`. It fails if the address is not local or a file is missing. It pins `pnpm` 10.17.1 itself, so it does not depend on the uncommitted `packageManager` line.
- It is the one exception to the rule. Never copy its command to a local run. Recorded in R3.7, the skill and MVP plan section 4. The four test file headers now say CI only.

## Verification

| Check | Result |
|---|---|
| Schema spec smoke, rolled back | 44 pass, 0 fail (2026-11-29) |
| `rag_read_scope.rls.test.ts` after teardown fix | 18 passed |
| Plan sections, cards, relative links | present; links resolve |
| CI file parses; old `replay` job unchanged | pass |
| CI step, list-only dry run | picks exactly the four files; hosted address and renamed file fail |
| Committed lockfile against committed `package.json` | in sync |
| Ledger rows around the CI work | 1745 before, 1745 after |
| `eslint` on the four test files | exit 0 |
| First CI run of `ledger-tests` | **NOT RUN** (needs commit and push) |
| Independent re-probe after the last card edits | **NOT RUN** |
| `tsc`, unflagged `vitest run`, `next build` for this session's test edits | **NOT RUN** |
| Dev lens, user lens, backtest for the CI job | **NOT RUN** |

The four files passed inside the flagged full run of 2026-11-29 (3110 of 3110) on the shared local database. They have never run on a fresh one.

## Gotchas
- A flagged `vitest run` with no file paths loads `tests/cpd/` files that write permanent rows. Use `pnpm test:rls` only.
- A `cd` into a subfolder makes the autoharness hook write marker files there. Use absolute paths.
- Resuming a finished probe agent costs about 270k tokens. A usage limit killed one probe round mid-run.
- `graphify cluster-only` on the vault renamed 27 communities after their hub nodes today. The earlier graph files are in the vault folder `graphify-out/2026-11-30/`.
- `zsh` does not split an unquoted command variable. Use a shell function.
- Python cards (B9-S2-C, B9-S2-D) with the local stack down: run `uv run pytest -q -m "not integration"`, hand back `STATUS: PARTIAL` and name the `pnpm` gates not run.

## This session's uncommitted paths
- Docs: `docs/plans/2026-08-29-rag-execution-plan.md`, `docs/plans/2026-11-29-rag-execution-plan-v0.1-brief.md` (new), `docs/plans/rag/B9-F1-A-schema-spec.sql` (new), `docs/architecture/B9-admission-2026-08-29.md`, `docs/architecture/BLOCK-ARCHITECTURE.md`, `docs/DEFERRED.md` (**also other sessions' edits**), `docs/plans/2026-10-11-mvp-execution-plan.md` (one line).
- Tests: `tests/cpd/attendance_issuance.rls.test.ts`, `tests/cpd/confirm_credit_entry.rls.test.ts`, `tests/cpd/event_freeze_trigger.rls.test.ts`, `tests/cpd/set_event_cpd_config.rls.test.ts`, `tests/rls/rag_read_scope.rls.test.ts`.
- CI: `.github/workflows/replay-verify.yml` (**also holds earlier changes that are not mine**: permissions and the pinned Supabase action).
- Skills: `.claude/skills/rag-engine-planning/references/rag-state-of-art-2026-11.md`, `.claude/skills/eventar-static-gates/SKILL.md` (**also automatic patches**).

## State at write time
- Local database: newest applied migration `20261125130000` (not mine); `credit_ledger` 1745 rows; `A2-AMB` and `B9S1A` bodies 0.
- Locks at commit time: no `test-rls.lock`; `dev-3100.lock` is stale, from 2026-11-21.

Next: Ivan decides item 1 and item 2, then start B9-S2-A.

Closing: repo graph done (2026-11-30) · vault note done (/Users/ivan/Desktop/Eventar/20 — Roadmap/B9 R3 — Official-Form Fill (2026-11-29).md) · vault graph done (2026-11-30)
