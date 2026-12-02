# GATES: two red UI checks, picks 1a 2a 3a 4a (2026-12-02)

Request (Ivan, 2026-12-02): "1a 2a 3a 4a" on https://claude.ai/artifact/RZdiKA8uEc5r5NoxCpBMxQ.
Apply only those four. No commit, no push. Local stack only. Desktop only. Base commit: `f839247`.

- G1 picks recorded. CHECK: `grep -c "UI checks" docs/plans/mvp/PICKS.md` EXPECT: 4
- G2 heading-click regression tests fail on the old code. CHECK: vitest on the two new test files before the edit EXPECT: exit 1, failures name the heading click or the chip name
- G3 the four picks applied and nothing else. CHECK: `git diff --stat` on app, components, scripts EXPECT: 3 product files, 2 script files, 2 test files
- G4 the same tests pass on the new code. CHECK: same command EXPECT: exit 0
- G5 four UI checks green. CHECK: `pnpm check:ui-primitives|ui-units|ui-sizes|ui-colours` EXPECT: exit 0 each; a px value in code still fails ui-units
- G6 real saves on :3100. CHECK: click chips, save both forms, read the rows back EXPECT: the clicked codes are stored; a heading click changes nothing; chip clicks do not submit
- G7 before and after frames of the three screens sent. CHECK: SendUserFile EXPECT: 6 full-page frames
- G8 developer review and user review by separate agents. EXPECT: 0 BLOCKER, 0 MAJOR open
- G9 static gates on a copy of the final tree. CHECK: tsc, eslint ., unflagged vitest, next build EXPECT: exit 0
- G10 clean up. CHECK: lsof, row counts, git status EXPECT: no server, test fixtures gone, only gate G3 files plus PICKS and this file changed by this session

## Results
- G1 MET: 4 lines in `PICKS.md`.
- G2 MET: new tests on the old code: 6 failed, 18 passed (24); failures were the heading click and the chip name.
- G3 MET: 3 product files (`ProfileClient.tsx`, `OrgOnboardingClient.tsx`, `MultiBodyAccreditationWizard.tsx`), 2 script files, 2 test files (one new). Base commit `f839247`; HEAD is now `f224f48`, another session's docs-only commit.
- G4 MET: same two test files, 24 of 24 pass.
- G5 MET: `check:ui-sizes`, `-colours`, `-primitives`, `-units` all exit 0 (units: 55 px, baseline 55, was 156 px in 41 files). Probes on a temporary file, removed afterwards: a px in a comment passes; a px in code fails, also after `accept="image/*"`, after a URL, and under `// see /* x` (the last was a hole the developer review found; fixed in one pass).
- G6 MET (local :3100, rows read back): profile `MBBS,MBChB` to `MBBS,MD,PhD` after Save changes; organisation row `nursing,pharmacy` and `general_medicine` after Save. Heading clicks changed no chip; chip clicks sent 0 server-action POSTs (the 5 POSTs at page load are CSP reports). Space on a focused chip toggles.
- G7 MET: 6 full-page frames sent (profile, settings, wizard; before and after; 1280 px, light). Section heights unchanged (384, 756, 721 px); chips 16 px wider each; same row counts; 0 overflow; all chips 44 px.
- G8 MET: developer review 0 BLOCKER, 0 MAJOR, 1 MINOR (fixed), 4 NIT (not acted on). User review 0 BLOCKER, 1 MAJOR, 2 MINOR, 4 NIT; the MAJOR (greyed organisation Save never explained) and MINOR 2 (no confirmation after organisation save) are older than this change and outside the four picks; MINOR 3 (focused unselected chip has the selected border colour, measured: same border in light and dark) comes from the shared `Button` focus style. All three are recorded in `docs/DEFERRED.md` for Ivan's pick. Both reviews by separate agents; first dispatch died on a usage limit with no findings, redone fresh.
- G9 MET (2026-12-02 08:22, `git archive` of `b66ce2f` plus the 7 changed files, sha-checked; empty `.env.local` in the copy only; local stack env; `RLS_TESTS` unset): tsc 0; eslint 0 errors, 11 warnings (same count as before); unflagged vitest 251 files and 2474 tests passed, 780 skipped (the unflagged signature, so not an RLS-inclusive gate); `next build` 0; ui-sizes, ui-colours, ui-primitives, ui-units all exit 0. `pnpm test:rls` not run: UI only, no database, grant or action change.
- G10 MET: app sign-out for both test users, then rows deleted (orgs 0, events 0, staff 0, auth users 0, profiles 0, licences 0, consents 0); session files removed; gate copy and probe file deleted. Audit rows written by the two sign-ins stay (permanent by design). A server now listens on :3100: it belongs to another session (lock `6b00b9`, started after mine ended); I did not touch it. Changed by this session: the 7 gate files, `PICKS.md`, `DEFERRED.md` (3 rows), this file.
- Tally (10 gates): 10 MET, 0 unmet, 0 abandoned. Nothing committed or pushed.

