# MVP acceptance walk, run 5 (2026-11-30): summary

**Update, same day:** Ivan applied all six picks (M1 to M5 and the staff non-UUID page). Real-app checks, a production recheck, a user lens on the touched rows (0 blocker, 0 major) and two clean `test:rls` rounds followed. The walk was not rerun in full. One older MAJOR from the server developer lens (log-in lock-out) is open, so the MVP is still not declared done. The text below is the state before the fixes.

**Verdict: no BLOCKER. Five MAJOR findings are open, each waiting for Ivan's pick. The MVP is not done by the walk's rule (gate G6 unmet).**

Tree: **uncommitted** on `654ffb8` (this session's MVP-ready rounds plus another session's B9 files). Every PASS carries that caveat. Server: production build (`next build`, `next start -p 3100`) from the gated snapshot, review mode off, local stack only. Seoul untouched. Lenses ran as real headless Chrome clicks (Playwright), one cookie file per persona, some in parallel on separate events (a change from the skill's one-at-a-time browser pane).

Lens files: `REVIEW-FINAL-{organiser-build,organiser-door,attendee-signup,attendee-state,roles}-r5.md`. Tags: [X] executed, [R] read in code.

## Gates on the walked tree

| Gate | Result |
|---|---|
| `vitest run` (unflagged), twice | exit 0 both: 2431 passed, 737 skipped [X] |
| `pnpm test:rls`, twice | exit 0 both: 63 files, 694 passed [X] |
| `tsc`, `eslint` | 0; 0 errors, 11 warnings [X] |
| `next build` | exit 0, 29 pages [X] |
| `check:ui-colours`, `check:ui-sizes` | pass [X] |
| `check:ui-primitives` | FAIL, 4 hits present at HEAD (`ProfileClient.tsx:510`, `OrgOnboardingClient.tsx:120`, `:142`, `MultiBodyAccreditationWizard.tsx:243`) [X] |
| `check:ui-units` | FAIL, `SiteNav.tsx` 5 px against baseline 2; HEAD also has 5 [X] |
| Production-mode checks | see `docs/security/evidence/2026-11-30-production-mode-checks.md` [X] |

## Checklist

| Row | Status | Note |
|---|---|---|
| O1 to O5, S5, S6 | PASS [X] | minors: venue search unlabelled; identical "Remove" buttons |
| O6, O7, O8, S7, S8, O9 | PASS [X] with findings | second desk stale (M2); finished-event copy (M1) |
| A1 to A4, capacity race | PASS [X] with findings | wizard reload (M3) |
| A5 to A7, check-in before/inside/after, stale confirm | PASS [X] with minors | |
| Roles: non-creator publish, member, body admin, auditor, REST 42501 | PASS [X] | member and body admin `mark_attended` answer `not_open_yet` (door right by design, UX-R8) |
| Settings and Team per role | PARTIAL [X] | no invite revoke exists |
| Phone staff bar at 375 | PASS [X] | |

## Open MAJOR (all reproduced by the orchestrator [X])

| # | Finding | New in r5? |
|---|---|---|
| M1 | Finished event, Pass delivery: "They can still be checked in by name on the Check-in page." Check-in is closed. `components/details/PassDeliveryPanel.tsx` | New |
| M2 | A second check-in desk never updates. Cause: the live channel in `RosterClient.tsx` joins without the staff token. Same subscription from node: 0 events without `setAuth`, 1 with it | Seen before; cause new |
| M3 | Reload of `/account/complete` at step 4 lands on Registrations; the photo step exists nowhere else | Older |
| M4 | `/invite/garbage` shows "Accept invite"; refusal only after the press | Older |
| M5 | Partner link error: `hosted_by.0.url: ...` twice; field not marked | Older |

Picks page (before and after, with options): https://claude.ai/artifact/24qJbahWw7ZXBREubxVKnr. Card 6 on it is the MINOR staff non-UUID crash.

## Open MINOR and NIT (not fixed; go to `docs/DEFERRED.md` unless Ivan names one)

- After registering: event page still shows Register; after check-in it says to see staff; pass page has no way back; "show this screen to staff" shows no code.
- States: "Live" / "Event in progress" up to 60 minutes before start; a refused check-in toast leaves in about 2 s while the desk says open; finished event Edit page says "Live and accepting registrations".
- Forms: phone "abc" saved; first name saved untrimmed; sign-up door clears a bad email; venue search unlabelled; six "Remove" buttons; stale photo error; missing required field on `/events/new` not marked.
- Invites and team: no revoke; each press creates another live link; signed-out invite names no organisation or role; non-admin Team page lists only self; raw role names; two date formats.
- Records: registrant CSV mixes +08:00 and unlabelled UTC; capacity refusal gives no next step.
- Chrome: staff-on-public phone bar has two "Events" items (attendee-state F7); some phone links under 44px; lowercase code rejected on `/checkin/confirm`; closed pass still shows a QR.
- Consent step still records `terms_of_service` while terms are not published (parked with legal, r4 M1).

## Not run

Camera scan; speaker tick (no speakers on the desk event); licence declaration; guest claim flow; expired or reused magic link; invite accept; walk-in as body admin; mid and desktop widths for the attendee; organiser in another timezone; multi-day events.

## Still pending for "done"

Picks, their fixes and a re-walk of the touched rows; developer review over the whole batch (G9); fixture teardown (`ZZ-R5 org`, `zz-r5-*` users, kept for the re-walk).
