# MVP acceptance walk, run 6 (2026-12-01): summary

**Verdict: the MVP is not done. No BLOCKER. Both MAJOR findings are fixed (`571d0fb`) and re-walked on `fd0f72f`. Still open: `check:ui-primitives` (4 raw buttons) and `check:ui-units` (`SiteNav.tsx`, 5 px) are red on older hits, R14-7 is NOT RUN, and the other rows were walked on the uncommitted tree, not on the final commit.**

The sections below record the state **before** approval. What happened after: `GATES-walk-r6.md` (A1, S1 to S5) and the “After approval” section at the end.

Tree: **uncommitted** on `ee2dd51`. Every PASS carries that caveat. Server: production build (`next build`, `next start -p 3100`) from a snapshot of that tree, local Supabase only, review mode off. Desktop 1280x800 only (phone work stopped, Ivan 2026-12-01).

Lens files: `REVIEW-FINAL-{organiser-build,organiser-door,attendee-signup,attendee-state,roles,gaps}-r6.md`. Tags: [X] executed, [R] read in code, [I] inferred.

## Gates on the walked tree

| Gate | Result |
|---|---|
| `vitest run` (unflagged), twice | exit 0 both: 2467 passed, 772 skipped [X] |
| `pnpm test:rls`, twice | exit 0 both: 729 of 729 [X] |
| `tsc`, `eslint` | 0; 0 errors, 11 warnings [X] |
| `next build` | exit 0 [X] |
| `check:ui-colours`, `check:ui-sizes` | pass [X] |
| `check:ui-primitives` | FAIL, 4 raw buttons, same per-file counts at HEAD (`ProfileClient` 3, `OrgOnboardingClient` 2, `MultiBodyAccreditationWizard` 3) [X] |
| `check:ui-units` | FAIL, `SiteNav.tsx` 5 px, 5 at HEAD [X] |
| Replay from zero, throwaway stack | 191 migrations to `20261126150000`; "REPLAY + TAMPER GATE: PASS" [X] |
| Production smoke | signed-out `/events/new` 307 to `/login`; dev-preview 404; security headers; 0 source maps [X] |

## Checklist

| Rows | Status | Note |
|---|---|---|
| O1 to O5, S5, S6, R14-2 | PASS [X] | minor: raw validator text |
| O6, O8, O9, S7, S8, R14-3, O7 before/inside/after | PASS [X] with minors | |
| O7 two desks | **FAIL (M1)** [X] | stale desk clears a speaker tick |
| A1, A3, A4, capacity race, R14-5, R14-6 | PASS [X] with known items | |
| A2 sign-up and wizard | PASS [X] steps; **FAIL (M2)** on a cut save | "Try again" does nothing |
| A5 to A7, R14-1 | PASS [X] with known items | |
| R1 to R5 (roles) | PASS [X] | forbidden writes 403 `42501`, rows unchanged |
| R14-7 | NOT RUN | a failed role read cannot be forced; code read only [R] |
| G1 to G4 (log-in links, claim, invites, speaker window) | PASS [X] with minors | expired link simulated |
| G5 (other timezone, two days) | PASS and FAIL minor [X] | two-day display, lowered to minor |

## MAJOR findings (open)

**M1. A second desk with an old screen silently clears a speaker check-in.** Reproduced by the orchestrator [X]: desk 1 ticks, desk 2 (old screen) presses "Check in", the stored time becomes NULL, no message, desk 1 still shows "Checked in". Cause [R]: `speakerActions.ts` flips the stored state; the caller never says what it wants. Fix, prototype only: send the wanted state; already in that state means no write and the stored time comes back.

**M2. "Try again" on the error screen does nothing.** Reproduced by the orchestrator [X]: page error `u is not a function`, screen unchanged. Cause [R]: `app/error.tsx` calls `unstable_retry`; Next 16.4.5 passes `retry`. The upgrade is commit `73361e3`, on `origin/main`. The unit test passes because it supplies the old prop itself. Fix, prototype only: rename the prop.

**Prototype evidence** (throwaway copy of the walked tree; nothing applied to the repo): the 3 new assertions failed on the old code, then 204 tests passed across the touched folders; `tsc` 0, `eslint` 0 on the five files; `next build` 0; on that build the stale desk kept the tick, untick and re-tick still worked, and "Try again" returned to the wizard with no page error [X]. The patch passes `git apply --check`.

**Lowered:** gaps F8 (two-day event shows only the first date), MAJOR to MINOR. The event form has one Date field, so the product cannot create such an event; the fixture was made by SQL. The multi-day model is outside the MVP.

## Minor findings

Rows added to `docs/DEFERRED.md` under "2026-12-01, walk r6" and "2026-12-01, dev review". Per-network log-in limit and unsalted email hash already have rows.

## Reviews

| Review | Result |
|---|---|
| Developer (`REVIEW-SHIP-dev.md`) | 0 BLOCKER, 1 MAJOR (CLI pin repairs CI only), 8 MINOR, 9 NIT. Test review partial: 4 of 20 files. |
| Public-repo exposure (`REVIEW-SHIP-exposure.md`) | No secret found. Open: the push publishes written weaknesses; `docs/crm/` is business planning. |
| Migrations (`REVIEW-SHIP-migrations.md`) | No blocker. `db push` applies all 12 pending files. |
| Seoul pre-flight, read-only | Head `20261121100000`, 179 applied; Q1 to Q8 safe. |
| B9 files (owner session) | File list stated and consistent. `20261126150000` also read by the orchestrator. |

## Not run

- Phone widths, touch, Safari, Firefox.
- Camera scan; admin-role invite; 7-day invite expiry; real email sends (stubbed).
- R14-7.
- CI jobs `replay-verify` (edited) and `ledger-tests`; the unedited `replay-and-verify.sh` (a copy with the reset line removed and the container renamed ran).
- Full developer review of 16 changed test files and several Server Actions.

## State left

Local fixtures `ZZ-R6` and older `ZZ-R5` remain. `:3100` servers stopped. No product file changed in this walk. Nothing committed, pushed or migrated. PROJECT_STATE, vault and graph rows: NOT RUN until Ivan rules.

## After approval (2026-12-01)

| Item | Result |
|---|---|
| M1, M2 | Fixed in `571d0fb`; both flows pass on a production build of `fd0f72f` [X] |
| Unflagged vitest on `fd0f72f` | 2468 passed, 772 skipped, clean twice; one round with 3 load failures [X] |
| `pnpm test:rls` on `fd0f72f` | 729 of 729 clean in 2 of 6 rounds; the other 4 rounds failed 1 or 2 timing or fixture tests, rows in `docs/DEFERRED.md` [X] |
| Seoul | 12 migrations applied; 191 listed, 0 mismatched; post-apply checks match local [X] |
| Push and CI | `a3efc83..fd0f72f`; `replay-verify` (`replay`, `ledger-tests`) and `rag-api` green; no new Vercel deployment [X] |
| Fix review | No BLOCKER or MAJOR [R] |
| Fixtures | `ZZ-R5` and `ZZ-R6` kept: their check-in evidence sits inside the shared local evidence chain |

