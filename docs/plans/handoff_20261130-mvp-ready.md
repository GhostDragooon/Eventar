# Handoff 2026-11-30, updated 2026-12-01: MVP readiness (plan `pick-up-from-handoff-mellow-wind`), rounds 1 to 14

Earlier handoff the same day: `handoff_20261130-b9-s2a-f1a.md` (other session, B9). Session task: "pick up from handoff and draft a plan to get the MVP ready", then run it. Records: `mvp/GATES-mvp-ready.md`, `mvp/MVP-READY-handback.md`, `mvp/REVIEW-FINAL-summary-r5.md`, `mvp/REVIEW-BATCH-{dev-round13,dev-server,dev-ui,user-round13}.md`, `stage8-launch-runbook.md`, `security/evidence/2026-11-30-production-mode-checks.md`.

## §0 Ivan's action list

**STATUS:** the work is built and tested, **not committed, not pushed**. Seoul was not touched. **The MVP is not declared done:** the acceptance walk was not rerun in full, and Round 14 had no user-lens walk. The old log-in lock-out MAJOR is fixed (pick 1A). Card C1 (email) is blocked on your rulings. Branch `main`, HEAD `ee2dd51`, 2 commits ahead of `origin/main`.

**NOT RUN (never report any of these as passed)**
1. A full acceptance walk after Rounds 13 and 14 (only touched rows were rechecked).
2. Round 14: user-lens walk; developer re-review of the review fixes; phone-width checks and frames (out of scope on your word); a second clean `vitest` and `test:rls` run.
3. Camera scan, speaker tick, guest claim flow, expired or reused magic link, invite accept, other organiser timezone, multi-day events.
4. The edited GitHub workflows, including CI job `ledger-tests` (they run on the next push).
5. Developer review of `walk-window.sh`, `check-ui-sizes.mjs`, `dependabot.yml` and most test files.
6. Touch devices, Safari and Firefox.

**Decide (recommendation first)**
1. **Commit** the MVP-ready files (not the B9 session’s). Recommend: yes, by named path, with a fresh gate run on the commit.
2. **Email switch (C1):** five rulings in `mvp/EMAIL-SWITCH-HANDOVER.md` §0. Recommend: land both commits with the three-state email mode. Without it a production build sends no working confirmation email.
3. **Runbook rulings R1 to R6** (`stage8-launch-runbook.md` §0), including enforcing CSP after the pilot (R4) and Turnstile before open registration (R3).
4. **Archived skill (D4):** `eventar-phone-nav-bottom-bar` is untracked in the tree although `b9d3d90` archived it. Recommend: restore it in git, because `CLAUDE.md` cites it.
5. **Carried:** auditor edits their own account (recommend yes); walk-in actor stays audit-only (recommend keep); F1 bulk tick boxes for read-only roles; F2 unequal halves at 320px; F5 meaning of `created_by`.
6. **Read-only Seoul count of legacy check-in codes** (B2). Recommend: skip if Singapore starts empty.

**Execute (only you), in order**
1. Send the consent wording, Terms and Privacy to the solicitor (`docs/legal/`).
2. Set the real sales address (`NEXT_PUBLIC_SALES_EMAIL`) and a `security@` mailbox.
3. Push on your go. Seoul then needs R8 and the four `20261125*` migrations, also on your go.

**Queued for Claude**
1. Commit on your yes: named paths only.
2. Rerun the full walk if you want gate G6 closed as written.
3. Delete the `ZZ-R5` fixtures after the last re-walk (`event_occurrences` before `events`; `audit_events` rows stay).
4. Fix the stale header comment in `tests/cpd/confirm_credit_entry.rls.test.ts` line 11 (it says to run flagged vitest).

**Other sessions**
- [RAG execution plan] owns `services/`, `lib/rag*`, `docs/plans/rag/`, the RAG plan files, `20261126*` migrations and RAG tests. It added older-version refusal and revision links (its own handoff and `PROJECT_STATE` B9 lines); idle on 2026-12-01, test lock free. Do not stage its paths, `supabase/migrations/.claude/`, `services/rag_api/.claude/`, `.claude/skills/`, `graphify-out/` or root `GATES.md`. `supabase/seed.sql` and `tests/rls/rag_read_scope.rls.test.ts` hold hunks from more than one session.
- My servers on `:3100` are stopped and my lock is released. `scratch-demo/locks/dev-3100.lock` belongs to an older session; leave it.

---

## What happened

1. **Plan cards A to C** (see the hand-back): flaky tests, desk update, refused check-in, walk window script, door rate limit, client IP header, avatar limits and upload, grants, low security findings, CI hardening, audit record, production-mode checks, runbook.
2. **Rounds 2 to 12:** your picks on sizing (44px controls, five text sizes, sentence case, three content widths), phone navigation, row heights and records, and review fixes.
3. **Walk r5** on a production build found 0 blocker and 5 MAJOR. **Round 13** applied all six picks: past-tense pass delivery, second desk updates live, wizard keeps step 4, invalid invite refused at once, plain partner-link error, not-found for a bad event address on staff pages.

## Round 14 (2026-12-01): your seven picks, 1A to 7A
1. Log-in waits belong to one email from one network; 20 tries an hour per email across networks.
2. Partner links: a long-link message, a nameless link is refused, focus goes to the bad field, the message clears on edit.
3. A finished event with no check-ins says so on the details tiles, exports and survey control.
4. The refused invite card has “Browse events”.
5. “Add a licence” lands on Licences.
6. A cut photo upload shows a message on the page.
7. No role buttons when the role read failed.

**Changed beyond the artifact (say so if any must go):** from the developer review: an IPv6 /64 counts as one network and the email-and-network key is hashed; the survey tile of a finished event with no check-ins shows 0 at once; the photo type check cannot crash the page. Mine: “View full analytics” is 44px and level with its row. The invalid-invite header “Log in” now goes to the attendee log-in (two-paths rule). The last three review fixes have tests and no new frames.

**Behaviour to know:** the hourly cap can quote up to 60 minutes, and a try it refuses still lengthens that network’s wait. Leftover recorded in `docs/DEFERRED.md`: the registrations subtitle still says you can edit roles when the role read failed.

## Verification, rounds 1 to 13 (earlier snapshot; Round 14 results are in the gates file)

**Round 14 tree (current, local stack):** tsc 0; eslint 0 errors, 11 warnings; ui-sizes and ui-colours pass; ui-primitives and ui-units fail on older code; vitest 2467 passed, 765 skipped, exit 0 (the run before had 1 load flake); `test:rls` 722 of 722 (an earlier loaded run had 4 timeouts); build exit 0 (29 pages). IPv4 and IPv6 limit backtests pass.

| Check | Result |
|---|---|
| Unflagged `vitest run`, twice | 2447 passed, 737 skipped, exit 0 both |
| `pnpm test:rls` | rounds 1 and 2 under load failed (11 tests, then 1, timeouts); rounds 3 and 4: 694 of 694, exit 0 both |
| `tsc` / `eslint` / `next build` | 0 / 0 errors, 11 warnings / 29 pages |
| `check:ui-sizes`, `check:ui-colours` | pass |
| `check:ui-primitives`, `check:ui-units` | fail on older code (4 raw buttons; `SiteNav.tsx`), same counts as HEAD |
| Reviews, Round 13 | developer 0 blocker 0 major; user 0 blocker 0 major 11 minor 4 nit; backtest pass |
| Production build | 6 of 6 bad staff addresses show not-found; no `22P02` |

Exit gates on the Round 14 tree: G2 to G5, G7, G8 met. G1 (needs a second clean run), G6 and G9 not met. G10: one edit without a pick (above).

## Applied without a pick (say so if any must go)

`wss://*.supabase.co` in the CSP; log-in IP limit raised to 120 a minute; the roster ignores a repeated Realtime insert; Round 6 phone finishing. In Round 13: row hints lost their instruction line on ended and cancelled events; the partner remove button aligns to the top; the analytics page also got the bad-address guard.

**Readings of your rules:** each wait buys one try and resets after a quiet hour; an IP refusal shows the same message; 6MB is 6,291,456 bytes; a rejected photo clears the earlier one; a direct Storage call skips the byte check; failed log-ins count as tries; `check:ui-sizes` is not wired to a hook or CI.

**Not built:** staff `shouldCreateUser: false` (would lock out new staff); a per-code failure limit; retiring legacy codes.

## Open screen items, none picked

Minor items from walk r5 and the Round 13 reviews are in `docs/DEFERRED.md`. Not all of these older ones are: focus outline contrast 2.05:1; failed Save drops focus; “Fix” link focus and name; invite copy label; no photo preview; missing fields on `/events/new` not marked; time picker sheet has no title or close; spacing and radius system (needs its own page); calendar days 24 to 32px from 640px; landing and pricing heading sizes; Edit window status, Cancel, scrim, autofocus and announcements; no code on the phone desk and registration rows; cut public titles; faint dark chips; 28px breadcrumbs; 16px profile checkbox; spinner under reduced motion.

## Source conflicts

- The plan names `scripts/walk-window.sh`; the file is `.claude/skills/eventar-mvp-acceptance-walk/scripts/walk-window.sh`.
- Runbook step 3.3 names only `20261122*` and `20261125*`; the B9 `20261126*` migrations exist too.
- The door limit’s refusal names the wait (your pick); the plan asked for one uniform reply.
- The plan expected `CARD-A*` to `CARD-C*` files; none exist. The hand-back covers the cards.

## Local test data

`ZZ-R5` set (org slug `zz-r5-org`; `zz-r5-*@example.test`), kept for a re-walk. Capacity of event `fb025705` raised from 2 to 10, with rows Feed A, B and C. Older `ZZ-RT`, `ZZ-UL` and `zz-ux` sets, RLS fixtures and permanent ledger rows remain.

Next: Ivan answers Decide 1 (commit).

## Graphs and vault

- Repo graph: bare `graphify update .` at `ee2dd51a`, 11997 nodes, 12021 edges, INFERRED 115. Changed docs got no semantic extraction.
- Vault: “Update 2026-12-01” added to the MVP readiness note.
- Vault graph: `cluster-only` for the changed note. 925 nodes, 1598 edges, INFERRED 144, all unchanged. It renamed 3 communities; backup in the vault’s `graphify-out/2026-12-01/`.

Closing: repo graph done (2026-12-01) · vault note done (20 — Roadmap/MVP Readiness — Rounds 1 to 13 (2026-11-30).md) · vault graph done (2026-12-01)
