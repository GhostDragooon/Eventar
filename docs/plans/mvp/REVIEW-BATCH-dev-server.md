# Review batch: developer reviewer, server / security / database (uncommitted diff vs HEAD, 2026-11-30)

Read-only review. Nothing applied. Findings appended as found.

## Progress notes
- Read: four 20261125* migrations, seed.sql diff, lib/rateLimit.ts, lib/doorRateLimit.ts, both door actions, saveAvatar, imageSignature, csp-report, next.config.ts, workflows diff, invite diff, settings diff, lib/csv, calendarLinks, utils.

## Findings

Counts: BLOCKER 0, MAJOR 1, MINOR 3, NIT 3. Nothing applied. Nothing executed: no tests, database or server.

### 1. MAJOR: one caller can keep a chosen email locked out of both log-in doors
- Where: `lib/doorRateLimit.ts:25` (email-only backoff key), called at `app/login/actions.ts:16` and `app/account/sign-in/actions.ts:29`.
- Scenario: an outsider submits an organiser's address and repeats as each slot opens. On event day the signed-out organiser always gets "Too many tries". The triggered link opens only in the caller's browser. Existing sessions are not affected.
- How verified: read from source. Already recorded as OPEN and not accepted (`docs/DEFERRED.md:141`); repeated because it is a lock-out of legitimate users and needs Ivan's ruling before push.
- Proposed fix: key the backoff on email plus IP, with a looser email-only ceiling, or add Turnstile.

### 2. MINOR: a failed send still uses a try, and the refusal then points to a link that does not exist
- Where: `lib/doorRateLimit.ts:25` spends the slot before `signInWithOtp` (`app/login/actions.ts:34`, `app/account/sign-in/actions.ts:51`); copy at `lib/doorRateLimit.ts:7`.
- Scenario: Supabase mail is down or over its own email limit. The user sees "Could not send link right now" five times, then "Use the newest link in your inbox, or wait 1 minute", then 5 and 15 minutes. No link was sent, and the wait can outlast the outage.
- How verified: read from source. Which Supabase errors occur on the hosted project is inference.
- Proposed fix: smallest is wording that does not assume a link arrived (needs artifact approval). Otherwise give the slot back when the send errors.

### 3. MINOR: the new door limit does not bound mail abuse through Supabase directly
- Where: `app/login/actions.ts:16` (limit exists only in the app); claim at `docs/DEFERRED.md:130` ("covers mail abuse").
- Scenario: a script takes the public anon key and posts to `<project>/auth/v1/otp`. Neither `magicLink.ip` nor `magicLink.wait` runs. Separately, 120 per minute per IP (`lib/doorRateLimit.ts:22`) lets one caller try many addresses and use up a project-wide email quota, blocking real log-ins.
- How verified: inference from source plus how Supabase Auth works. Hosted auth limits not checked. A search of `docs/DEFERRED.md` and `docs/security` for the direct endpoint found no row.
- Proposed fix: Stage 8 row: set Supabase Auth rate limits and CAPTCHA on the Singapore project; correct the DEFERRED:130 wording.

### 4. MINOR: avatar bucket still allows unlimited objects per signed-in user
- Where: `supabase/migrations/20260916010000_avatar_storage.sql:19-33` (insert and update check only the first folder); `20261125100000_avatar_bucket_limits.sql:11-14` adds size and declared type only.
- Scenario: a signed-in user calls the Storage API and writes any number of `<uid>/<random>` objects, 6 MB each, any bytes labelled `image/png`, served from the public bucket. Storage cost and free file hosting. `DEFERRED.md` covers the header check, not the object count.
- How verified: read from source.
- Proposed fix: new migration: insert and update `with check` requires `name = (select auth.uid())::text || '/avatar'`.

### 5. NIT: first CI job still uses a tag, not a commit pin
- Where: `.github/workflows/replay-verify.yml:9` `actions/checkout@v4`; line 24 pins the same action by SHA.
- How verified: read from source. Disclosed in the hand-back (B6).
- Proposed fix: use the line 24 pin.

### 6. NIT: session files sit untracked inside the migrations folder
- Where: `supabase/migrations/.claude/autoharness/session-d3c55896-...` (file and `.lock`); `git check-ignore` returns 1.
- Scenario: `git add supabase/migrations` commits them.
- How verified: git status and check-ignore.
- Proposed fix: stage only named SQL files; ignore `**/.claude/autoharness/`.

### 7. NIT: migration comment overstates the guard test
- Where: `supabase/migrations/20261125110000_revoke_open_function_execute.sql:8-9` says the guard fails when a new function appears. `tests/rls/function_execute_grants.rls.test.ts:18-42` checks only `compute_accreditation_credit` and trigger functions.
- Scenario: a new non-trigger SECURITY DEFINER function keeps PUBLIC EXECUTE and the suite stays green. `docs/DEFERRED.md:135` states the true limit.
- Proposed fix: say "when a new trigger function appears".

## Checked, no finding
- Grant migrations against app writers: `accountUpdateSchema` keys plus `full_name` and `avatar_url` are all in the `users` column grant; `seed.sql` restates the same list; no authenticated `credit_disputes` insert found in app code; the `update public.users` functions inspected are SECURITY DEFINER.
- `rate_limit_backoff`: row lock, clock read after lock, EXECUTE service_role only.
- `getClientIp` Cloudflare header gated by env, ordering documented in the runbook. `saveAvatar` own-path read, cleanup and error handling. csp-report caps. Invite token format matches the generator. Team invite error text generic. CSV and ICS escaping. Workflow permissions. `bodySizeLimit` removal: no server action taking a file found. CI ledger job env names read correctly by `tests/helpers/env.ts`.
- Hand-back B1-B4 and B6 claims, and the in-scope B5 claims: matching code found. Test results were not re-run.

## Skipped (other session) and not reached
- Skipped: `services/`, `20261126*` migrations, `lib/rag*`, `.github/workflows/rag-api.yml`.
- Not reached: UI-only diffs in `app/account/*Client.tsx`, banners and page wrappers, `app/settings/*Client.tsx`; `scripts/check-ui-sizes.mjs`; most test diffs; `.github/dependabot.yml`; whether the pinned SHAs match their tags (no network). `proxy.ts` has no diff.
- Outside this scope, so not checked: B5 items under `app/(public)`, `app/events`, `components/` (page 404, `.ics` 404, partner link rule, which the hand-back states as http or https, not https only; walk-in limiter key).
