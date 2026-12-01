# MVP-ready hand-back: cards A1-A5, B1-B7, C1-C4

Written 2026-11-30; **read the update at the end first**, it supersedes the shared gates and some card findings. Plan: `~/.claude/plans/pick-up-from-handoff-mellow-wind-of-2c326231-19e4-4354-ad6c-3b98398195ed.md`. Nothing is committed. This hand-back ran no tests, builds or database commands.

Tags: [X] the command or check and its result are on record in the named source. [I] inferred, or read from source only. "T L<n>" is line n of the session transcript. "Greps" means the change was found in the tree while writing this file.

**Shared gates** (latest record, `GATES-mvp-ready.md` Round 11, 2026-11-30, run on a copy that also held peer files) [X]: tsc 0; eslint 0 errors, 11 warnings; unflagged vitest 2431 passed, 723 skipped (second full run; the first had 1 timeout under load); `pnpm test:rls` 680 passed; build 0, 29 pages; `check:ui-primitives` and `check:ui-units` fail on older hits. Exit criterion 1 (two clean rounds) is not met.

**Reviews** [X]: batch developer review (T L3267) and separate user review (T L3356); second pair for the approved fixes (agents at T L4906 and L4907; reports at T L5196 and L5565). No separate backtest agent for these cards was found. Where a live or real-database check exists, the card names it.

**Status rule:** a card without a developer review, a separate user review and a backtest on record is PARTIAL. For test, CI and document cards a user review may not be meaningful; the rule is applied anyway and Ivan can waive it. No `CARD-A*`, `CARD-B*` or `CARD-C*` files exist (A2 has `CARD-UX-R9.md`).

## A1 FLAKES
- STATUS: PARTIAL
- Changed:
  - `components/ui/toast.tsx:47` clears pending timers on unmount.
  - `app/events/[id]/edit/PublishDraftButton.test.tsx:41` waits for the pending state to clear.
  - `components/auth/SignOutAction.test.tsx` (and sibling shell tests, per `DEFERRED.md`): await the idle label.
  - `vitest.config.ts:33`: serial project for lock-holding files.
  - `docs/DEFERRED.md`: flake rows closed.
- Tests added or changed: `toast.test.tsx` "leaves no timer behind when it unmounts" asserts no timer survives unmount. Publish and sign-out tests assert after the pending state clears.
- Live check: not applicable (test stability).
- Evidence tags: publish test 9 of 48 failed before, 0 of 48 after [X] (T L661). Change present (Greps).
- Findings: new load flakes are recorded in `DEFERRED.md` (2026-11-29 and 11-30 rows).
- Deviations: `EventsHome.test.tsx` is unchanged; the toast leak was fixed in the component, after approval (F9). `DEFERRED.md` gives the publish cause as a pending-state race, not the hard-coded date the plan named.
- Missing: user review; backtest.
- Open questions for Ivan: none specific.

## A2 UX-R9 desk update
- STATUS: PARTIAL
- Changed:
  - `app/events/[id]/checkin/RosterClient.tsx:108` takes fresh server rows; `:164` ignores a repeated Realtime insert.
  - `app/events/[id]/checkin/actions.ts:216` and `:407` revalidate the desk path.
  - `next.config.ts` allows `wss://*.supabase.co` (found during C2).
  - Walk-in button size: handled in Round 5 (`GATES-mvp-ready.md`, G3) [X].
- Tests added or changed: `RosterClient.test.tsx:279` block "shows them without Realtime"; `:288` "does not add or revert a row when its Realtime insert arrives after the server rows".
- Live check: no record found of the card's backtest (check in by code, read the row back, watch the counter).
- Evidence tags: change present (Greps). "Local Realtime works with authenticated claims; `subscription_errors` was only a counter name" is a session summary (T L3403) [I].
- Findings: developer review found a walk-in could show twice (MAJOR); fixed (T L5242, L5324). Narrow ordering race recorded (`DEFERRED.md:142`). User review 2: a second desk still showed old totals after 10 s (MAJOR, T L5565). It was listed as pending (T L8252). No fix or `DEFERRED.md` row found.
- Deviations: the desk refreshes from server rows, not from the action result. The comment at `RosterClient.tsx:225` still says Realtime updates the roster.
- Missing: backtest; disposition of the second-desk finding.
- Open questions for Ivan: fix or defer the stale second desk?

## A3 F4 refused check-in
- STATUS: PARTIAL
- Changed: `app/(public)/checkin/confirm/ConfirmButton.tsx:47` and `:72` remove the button after a final refusal (before: disabled); the arrival hint stays hidden. The same diff holds later sizing classes.
- Tests added or changed: `ConfirmButton.test.tsx` "after a final refusal, removes the button and drops the arrival hint": an existing test, renamed and changed from "button disabled" to "button absent".
- Live check: user review 2 reported the stale Confirm click "handled well" (T L5565) [X].
- Evidence tags: change present (Greps). A recorded fail-first run for this test: no record found.
- Findings: a closed pass still shows the QR text and "Pass ready" next to "closed" (MINOR, user review 2). Disposition: no record found.
- Deviations: none found.
- Missing: backtest.
- Open questions for Ivan: change the closed-pass wording?

## A4 walk-window
- STATUS: PARTIAL
- Changed: `.claude/skills/eventar-mvp-acceptance-walk/scripts/walk-window.sh` moves agenda blocks with the event.
- Tests added or changed: none.
- Live check: before, inside, after and before moves on a throwaway fixture, then deleted [X] (`DEFERRED.md:121`, T L742). This is a real-database backtest.
- Evidence tags: change present (Greps and diff).
- Findings: none.
- Deviations: the plan names `scripts/walk-window.sh`; that path does not exist.
- Missing: user review; developer review (the part of the batch developer report searched does not mention the script [I]).
- Open questions for Ivan: none.

## A5 test:rls
- STATUS: PARTIAL
- Changed: `package.json` `test:rls` script simplified; serial files moved to `vitest.config.ts`.
- Tests added or changed: none of its own.
- Live check: local stack runs, 650 passed (Round 9) and 680 passed (Round 11) [X] (`GATES-mvp-ready.md`).
- Evidence tags: first gate chain had one `test:rls` failure (T L3865), then that case passed 3 of 3 alone (T L3932) [X].
- Findings: audit-chain timeouts at default workers (`DEFERRED.md`, 2026-11-30). Four ledger-writing files are outside `test:rls`; a CI job was added for them in `replay-verify.yml`, not yet run [I].
- Deviations: none for the run itself.
- Missing: user review (not meaningful); two consecutive clean rounds at the final tip.
- Open questions for Ivan: waive the review rule for a gate-only card?

## B1 DOORS
- STATUS: PARTIAL
- Changed:
  - `lib/doorRateLimit.ts:22` and `:25`: per-IP limit, then per-email backoff.
  - `app/login/actions.ts:16` and `app/account/sign-in/actions.ts:29` call it.
  - `supabase/migrations/20261125130000_magic_link_backoff.sql`.
- Tests added or changed: `lib/doorRateLimit.test.ts:22,30,35,41,47` (both keys and no email in a key; venue room; stable email bucket; flooding address; wait wording). `rate_limit_backoff.rls.test.ts:34,44,59,67,73` (waits; refused tries do not extend; hourly reset; 5 of 12 concurrent; 42501 for anon and signed-in).
- Live check: user review 2 on :3100: 5 sends, 6th "wait 1 minute", then 5 minutes, shared by both doors [X] (T L5565). 15-minute step not checked live.
- Evidence tags: change present (Greps). Dev review raised IP limit 30 to 120 per minute; test failed first (T L3331) [X].
- Findings: targeted lock-out is open and not accepted (`DEFERRED.md:141`). Unsalted email hash in limiter keys (`DEFERRED.md:143`).
- Deviations: staff `/login` keeps the `shouldCreateUser` default; setting false would lock out new staff (`DEFERRED.md:130`). Replies name the wait (approved F13) instead of the old single message.
- Missing: separate backtest record (the live check came from the user review).
- Open questions for Ivan: accept the lock-out risk, or bring Turnstile or an email-plus-IP key forward?

## B2 CODES
- STATUS: PARTIAL
- Changed: `lib/rateLimit.ts:45` reads `cf-connecting-ip` only when `TRUSTED_PROXY=cloudflare`; `.env.example` documents it.
- Tests added or changed: `lib/rateLimit.test.ts:26` reads the header when trusted; `:32` ignores it when not.
- Live check: no record found.
- Evidence tags: change present (Greps). Legacy codes are still accepted (`lib/registrationCode.ts:22`) (Greps).
- Findings: the header is safe only after origin lock (runbook 8.2, 8.3).
- Deviations: legacy codes not retired (the Seoul count was refused by the permission classifier, `DEFERRED.md` M5 row). Survey messages unchanged (Ivan kept both). No per-code limit (each wrong guess is a new code; `DEFERRED.md` M5 row). No migration.
- Missing: code retirement; live check; backtest. Both reviews covered the batch.
- Open questions for Ivan: run the Seoul legacy count, or drop it because Singapore starts empty?

## B3 AVATARS
- STATUS: PARTIAL
- Changed:
  - `supabase/migrations/20261125100000_avatar_bucket_limits.sql`: 6 MB, three image types, own-folder read policy.
  - `lib/imageSignature.ts:2` shared limit and signature check.
  - `app/account/actions.ts:867` checks the stored file.
  - `app/account/complete/CompleteClient.tsx:276` and `:286`: size check, direct upload.
  - `next.config.ts`: 5 MB action body override removed.
- Tests added or changed: `imageSignature.test.ts:11,13,17`; `avatar_storage.rls.test.ts:26,33,37,42,49` (owner write; type refusal; 6 MB boundary; no anon listing; own listing).
- Live check: user review 2: exactly 6 MB accepted, 6 MB plus 1 rejected, GIF and fake JPEG rejected [X] (T L5565).
- Evidence tags: 7 new tests failed first (T L817) [X]. Change present (Greps).
- Findings: first user review: large photo crashed the page; fixed (`DEFERRED.md:140`). Header-only check, direct Storage calls skip it (`DEFERRED.md:149`). No preview; old error stays (user review 2, MINOR; disposition not found).
- Deviations: 6 MB direct upload and a new read policy, beyond the card (approved F7).
- Missing: separate backtest record with a database or object read-back.
- Open questions for Ivan: none beyond the deferred rows.

## B4 LOWS-DB
- STATUS: PARTIAL
- Changed: `20261125110000_revoke_open_function_execute.sql`; `20261125120000_users_disputes_column_grants.sql`.
- Tests added or changed: `function_execute_grants.rls.test.ts:18,28,37` (42501; holders; no trigger function open). `self_write_columns.rls.test.ts:16,26,32,46` (forbidden columns 42501; needed columns work).
- Live check: developer review executed the grant checks on :54322: 27 trigger functions, none executable by anon or authenticated [X] (T L3267).
- Evidence tags: self-write tests 8 failed before, 10 passed after [X] (audit status table).
- Findings: new functions still get PUBLIC EXECUTE by default; anon-readable columns need a ruling (`DEFERRED.md:136`). No `users` row in the grant posture guard.
- Deviations: users and disputes column grants added in a second migration.
- Missing: user review of this surface; separate backtest record beyond the developer check and RLS tests.
- Open questions for Ivan: which anon-readable columns to revoke?

## B5 LOWS-APP
- STATUS: PARTIAL
- Changed:
  - `app/(public)/events/[id]/page.tsx:55` non-UUID is 404; `calendar.ics/route.ts` likewise.
  - `app/events/new/schema.ts:41` partner link http or https only.
  - `lib/calendarLinks.ts:46` escapes bare `\r`.
  - `components/analytics/ExportAnalyticsCsv.tsx:5`, `components/dashboard/EventsHome.tsx:14` use `lib/csv.ts`.
  - `app/api/security/csp-report/route.ts:15,18,22` type check, limiter, size cap.
  - `app/events/[id]/checkin/actions.ts:289` walk-in limiter keys on the auth user id.
  - `next.config.ts:21` `poweredByHeader: false`.
  - `app/settings/team/actions.ts` and event details export actions: plain error text.
- Tests added or changed: `calendar.ics/route.test.ts:14` (404, no query); `events/[id]/page.test.tsx` "is the 404 page"; `schema.test.ts` scheme cases; `calendarLinks.test.ts` line breaks; `csp-report/route.test.ts` type, size, limit; `settings/team/actions.test.ts:18,26`; `ExportAnalyticsCsv.test.tsx:13` formula cells.
- Live check: C2 run: `.ics` bad id 404, wrong CSP type 204 [X]. No later live check of the page 404 found.
- Evidence tags: changes present (Greps). "All 7 raw-text sites replaced" [I]: only a narrow pattern search, zero hits in four files.
- Findings: hero image URL has no server scheme check (`DEFERRED.md:139`). Chunked CSP body read before cap (`DEFERRED.md:144`). Plain-text `.ics` 404 (`DEFERRED.md:148`). User review 2: partner link errors read as developer text (MAJOR; disposition not found).
- Deviations: UI parts waited for artifact approval, then applied. Hero URL left out.
- Missing: separate backtest record; disposition of the partner-error finding.
- Open questions for Ivan: fix the partner-link error wording?

## B6 CI
- STATUS: PARTIAL
- Changed: `cron-dispatch.yml` (`permissions: {}`, `curl -fsS`); `replay-verify.yml` (read permission, `setup-cli` SHA, CLI 2.109.1); `package.json` (`packageManager`, `engines`); `.github/dependabot.yml`.
- Tests added or changed: none.
- Live check: none. The workflows run only on the next push [X] (audit status table).
- Evidence tags: changes present (diff). Developer review verified the SHA pin (T L3403) [I, session summary].
- Findings: the `replay` job still uses `actions/checkout@v4` by tag.
- Deviations: a `ledger-tests` job was added on 2026-11-30 under the test-flag rule; it is outside this card.
- Missing: user review; backtest (a green GitHub run).
- Open questions for Ivan: push go, so the workflows can be proven.

## B7 RECORD
- STATUS: PARTIAL
- Changed: `docs/DEFERRED.md` new rows; `security-audit-20261104.md` "Status 2026-11-25"; `docs/security/BASELINE.md` control table.
- Tests added or changed: none.
- Live check: not applicable.
- Evidence tags: changes present (diff). CSP row exists (`DEFERRED.md:16`) (Greps).
- Findings: developer review caught M5 and M7 overclaims; wording corrected. The status table is now stale: `security-audit-20261104.md:172`, `:186`, `:189` and the non-UUID row say "wait", but the tree and `DEFERRED.md` show them fixed. Gate G3 is not met while they disagree.
- Deviations: none found.
- Missing: user review; backtest (neither meaningful); table refresh.
- Open questions for Ivan: none.

## C1 EMAIL
- STATUS: BLOCKED (not done)
- Changed: nothing. `04fdc9c` is not an ancestor of HEAD [X] (`git merge-base`, exit 1). Hard Rule 7 is unchanged.
- Tests added or changed: none.
- Live check: none.
- Evidence tags: five rulings still listed as owed on 2026-11-30 (T L15686) [X]. No ruling found.
- Findings: without it a production build has no working confirmation email (plan) [I].
- Deviations: none; the card waits as written.
- Missing: rulings, merge, gates, reviews, backtest.
- Open questions for Ivan: the five decisions in `EMAIL-SWITCH-HANDOVER.md` section 0 (runbook R1).

## C2 PROD-MODE
- STATUS: PARTIAL
- Changed: `docs/security/evidence/2026-11-25-production-mode-checks.md`; `next.config.ts` and `next.config.test.ts` (wss source).
- Tests added or changed: `next.config.test.ts:5` Realtime socket allowed.
- Live check: `next start` on :3100, signed out and signed in [X]. This is the backtest.
- Evidence tags: dev-preview 404, headers, staff cache headers, no source maps or paths or stacks [X] (evidence file).
- Findings: the run showed `/events/<non-uuid>` as a 200 crash page; fixed later in code. The header run predates the wss fix. No rerun on record.
- Deviations: run from an isolated copy at `a3efc83` plus uncommitted changes.
- Missing: user review; rerun at the final tip.
- Open questions for Ivan: none.

## C3 RUNBOOK
- STATUS: PARTIAL
- Changed: `docs/plans/stage8-launch-runbook.md`.
- Tests added or changed: none.
- Live check: none; nothing in it has been run (file header).
- Evidence tags: developer review checked the edge order and asked for the shared-IP note (T L3267) [X]. Vendor lines are web-sourced, marked in the file.
- Findings: step 3.3 names `20261122*` and `20261125*`; the tree now also holds uncommitted peer `20261126*` migrations that a push would include once present [I]. Tags include `[Ivan]` besides the two in gate G7.
- Deviations: none found.
- Missing: user review; backtest (not possible before Stage 8).
- Open questions for Ivan: runbook rulings R1-R6.

## C4 DOCS
- STATUS: PARTIAL
- Changed: `CLAUDE.md` Hard Rule 1 now says emailed magic link (diff).
- Tests added or changed: none.
- Live check: not applicable.
- Evidence tags: change present (diff).
- Findings: `.claude/skills/eventar-phone-nav-bottom-bar/` exists, untracked, while commit `b9d3d90` archived that skill. No D4 ruling and no record of who restored it found.
- Deviations: D4 half not closed by an edit or a ruling.
- Missing: D4; user review; backtest.
- Open questions for Ivan: keep the restored skill, or edit the `CLAUDE.md` citation?

## Summary

| Card | Status | What is missing |
|---|---|---|
| A1 | PARTIAL | user review, backtest |
| A2 | PARTIAL | backtest; second-desk finding has no disposition |
| A3 | PARTIAL | backtest |
| A4 | PARTIAL | developer review of the script, user review |
| A5 | PARTIAL | user review; two clean rounds |
| B1 | PARTIAL | separate backtest; lock-out ruling |
| B2 | PARTIAL | code retirement, per-code limit (deferred), live check, backtest |
| B3 | PARTIAL | separate backtest |
| B4 | PARTIAL | user review, separate backtest |
| B5 | PARTIAL | separate backtest; partner-error disposition |
| B6 | PARTIAL | user review, a green CI run |
| B7 | PARTIAL | stale audit rows; user review, backtest |
| C1 | BLOCKED | Ivan's email rulings; nothing landed |
| C2 | PARTIAL | user review; rerun at final tip |
| C3 | PARTIAL | user review, backtest; rulings R1-R6 |
| C4 | PARTIAL | D4 ruling; user review, backtest |

## Update 2026-11-30, after Round 13 (supersedes the lines above where they differ)

**Shared gates** [X], snapshot of the uncommitted tree on `654ffb8`: unflagged vitest 2447 passed, 737 skipped, twice; `pnpm test:rls` 694 of 694 twice in a row; tsc 0; eslint 0 errors, 11 warnings; build 0, 29 pages; ui-sizes and ui-colours pass; ui-primitives and ui-units fail on older code. **Exit criterion 1 is met.** Only docs changed after the snapshot.

**Reviews** [X]: three developer lenses (`REVIEW-BATCH-dev-{round13,server,ui}.md`), a user lens on the six fixes (`REVIEW-BATCH-user-round13.md`), a Round 13 backtest on the production build (invite link, partner link save and read-back, desk insert, licence step). Developer lenses did not reach the walk-window script, `check-ui-sizes.mjs`, `dependabot.yml` or most test files.

| Card | Change since the text above |
|---|---|
| A1 | none |
| A2 | The stale second desk is **fixed** (Round 13, fix 2): checked on two real desks, and by the user lens. Roster overwrite race stays deferred |
| A3 | Closed-pass wording is recorded in `DEFERRED.md` |
| A5 | Two clean rounds met |
| B1 | Developer lens: lock-out MAJOR still open (pick pending); a failed send uses a try; direct Supabase Auth calls skip the limit (row corrected) |
| B3 | Developer lens: unlimited objects per user, and the rate-limit-before-check order (both deferred). A thrown error at save shows the crash page (pick pending) |
| B5 | Partner-link wording **fixed** (fix 5) and staff non-UUID pages **fixed** (fix 6). Follow-on faults in the link errors wait for a pick |
| B7 | The audit status table is current; gate G3 is met |
| C2 | Production checks rerun on 2026-11-30, with a later update for fix 6 |

Card statuses stay as in the summary table: the per-card rule (developer lens, user lens and backtest for that card) is still not met for the cards marked PARTIAL, and C1 stays BLOCKED. Ivan may waive the rule for test, CI and document cards.
