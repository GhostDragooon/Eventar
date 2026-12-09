---
name: eventar-timezone-correctness
description: Use when editing Eventar date, timezone, or "today" logic.
category: verification
---

# Eventar timezone: "today" follows the organiser, never HKT or the server

Eventar is not Hong Kong only. Day boundaries, "today" counts and day headings use the organiser's location (Ivan, 2026-10-16). Never hard-code HKT. Never use server-local time: Vercel runs UTC.

- Zone source is the `eventar-tz` cookie. Validate it with `Intl.DateTimeFormat`, fall back to UTC on an invalid value. A cold request renders in UTC, then the client refreshes once.
- Pass an explicit `timeZone` to every `Intl` or `toLocale*` call. On the server, `getDate()`, `setHours()` or `new Date(y, m, d)` for day boundaries is a bug on a UTC host.
- Group agenda rows by each event's own local date (`dayKey`). Sort by `dayKey`, then start time, in both Upcoming and Past. Sorting by absolute start time alone puts a later day above an earlier one when events sit in different zones.
- When rows mix zones, the caption must say times are each event's local time.
- Tests set the zone inside the test with `vi.stubEnv('TZ', ...)`; vitest's forks pool honours it. Prove the test fails on the old logic first (see `test-authoring`).
- A test whose fixture uses the real "today" at a fixed hour flips once the suite runs past that hour. Example: a 09:00 start turns a check-in sentence from "opens at" to "is open now" after 08:00. Pin only the Date: `vi.useFakeTimers({ toFake: ['Date'], now: new Date(y, m, d, 6) })` in `beforeEach`, `vi.useRealTimers()` in `afterEach`. Leave timers real so `waitFor` still works. Keep the exact regex. Do not loosen it to accept both branches.
- SQL dates are not organiser dates. `current_date` and `now()` use the database session zone, which is UTC on the local stack (executed 2026-11-30). A guard such as `effective_from <= current_date` refuses a version that takes effect today in Hong Kong until 08:00 HKT (inferred, not yet reproduced). Pass the organiser's local date in from the caller, or compare with `(now() at time zone '<zone>')::date`.
- Live checks: follow `eventar-live-verify-worktree` for the TZ=UTC server and the Playwright zone context.
- Edit-mode time pickers prefilled from a stored instant can hydrate differently: the UTC server renders the draft's zone, the browser renders its own. A Hong Kong dev machine hides this. Reviewers flagged it on 2026-11-02 without reproducing it. Reproduce on the TZ=UTC server with a non-HK browser zone before calling the picker correct.
- `fetchDecoratedEvents(supabase, nowMs, staff, tz)` takes the organiser zone as its 4th argument. `app/dashboard/page.tsx` and `app/dashboard/manage/page.tsx` pass it (`organiserTz(eventar-tz cookie)`). Batch tests in `app/dashboard/data.test.ts` must pass it too. Find every caller with `git grep -n "fetchDecoratedEvents(" -- app components lib tests`, not `rtk rg`. A ported commit that adds this arg is incomplete until all callers and tests pass it.
- Verify a zone fix on a TZ=UTC server, one organiser zone per browser run (CDP `Emulation.setTimezoneOverride`, reset to `''` after). Seed check-ins at several hours of one local day, for example 02:00, 10:00 and 15:00 HKT, and write each organiser's expected count down before you look. A count that is identical across zones means the boundary is still server-anchored: main showed 2 for both Hong Kong and New York because it counted from 00:00 UTC, which is 08:00 HKT.
- Show one zone statement per typed time. Two zone lines on the same event form (a "Times are in your local timezone" caption plus a separate venue-zone line) left a first-time organiser unable to tell which zone the typed time was in. Keep the single venue-time line that names both zones with the result, and drop the generic caption. Raised in the 2026-11-02 organiser walk; check the live form before calling it fixed.
- Exporter zone order (Ivan, 2026-11-21: "timezone should dependent on the user's IP not fixed"): the registrants CSV zone comes from the request IP first (`x-vercel-ip-timezone` on Vercel, absent locally), then the venue zone. Commit `3b59597` put the browser zone first without asking Ivan. Reorder to IP first, or get his ruling before committing another order. Open and unruled: whether the HKCP prior-approval deadline (`PriorApprovalAdvisory.tsx`) follows the viewer zone.
- An export or CSV timestamp names the zone its value is in. A lens reported the registrants CSV writing UTC values under an Asia/Hong_Kong label: `Start 04:26+00:00 "(Asia/Hong_Kong)"`, where the real HKT time was 12:26. Format export times in the organiser zone and label that zone, or label `UTC` and keep the offset. Reproduce on the TZ=UTC server before fixing; the finding came from a lens and is not yet checked.
- A copy change (header label, caption) goes in its own commit on top of the root-cause fix, so Ivan can drop or rewrite the copy without touching the fix.
- A control that sets the zone from a pick (venue search, geocoder result) shows the resolved zone name beside the pick. Clear or disable the previous results while a new search loads. Stale results stayed clickable and one click on a Xizang result silently set Asia/Shanghai (Ivan's H ruling, 2026-11-02).
- Vault reference: `10 — Architecture/Timezone Handling.md`.
