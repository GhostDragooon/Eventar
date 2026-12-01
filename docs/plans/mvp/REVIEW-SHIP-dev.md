# REVIEW-SHIP — developer lens (2026-12-01)

Scope: Round 14 post-review fixes + never-reviewed tooling. Read-only review; no tests/builds run.

## Step 1a — log-in limit (IPv6 /64, hashed keys)

Read: `supabase/migrations/20261125130000_magic_link_backoff.sql`, `lib/doorRateLimit.ts`, `lib/doorRateLimit.test.ts`, `lib/rateLimit.ts` diff, both callers (`app/login/actions.ts`, `app/account/sign-in/actions.ts`).

Verdict: the /64 fix is correct for the cases I traced (`::` expansion, trailing `::`, leading `::1`, upper case, leading zeros, IPv4-mapped kept whole). Callers trim and lower-case the email before hashing. SQL locks the row before reading the clock; grants revoked and self-checked.

- MINOR — `lib/doorRateLimit.ts:30` per-IP key still uses the full IPv6 address. One /64 rotates addresses and gets a fresh 120/min each time, so it can send links to unlimited different emails (each email gets 5 free tries per network). Effect: mail-volume abuse / provider quota burn, not account lock-out. Fix: `magicLink.ip:${networkOf(ip)}`. (Inference from source; the 120 value itself is known and intended — this is about the key, not the number.)
- MINOR — `lib/doorRateLimit.ts:32,34` unsalted SHA-256 of an email is a pseudonym, not anonymisation: anyone with the table and a candidate list confirms who tried to log in. Rule 10 is about logs, so not a rule break, but "no readable address" overstates it. Fix: HMAC with a server secret (`createHmac('sha256', process.env.RATE_LIMIT_PEPPER)`), or record the limit as accepted. (Read from source.)
- NIT — `supabase/migrations/20261125130000_magic_link_backoff.sql:1-3` header still says the wait is "for one email"; the key is now email + network (doorRateLimit.ts). Migration is untracked/unapplied on Seoul, so the comment can still be fixed before commit. (Read from source.)
- NIT — `lib/doorRateLimit.ts:15` `parseInt(g,16)` on a non-hex group (spoofed `x-forwarded-for` when not behind Vercel/Cloudflare) yields `NaN`; all garbage shares one bucket. Harmless; a spoofer already bypasses every IP limit. (Inference.)
- Tests: `doorRateLimit.test.ts` covers /64 equivalence and IPv4-mapped. The /64 test would fail with the fix removed (keys differ). Good.

## Step 1b — survey tile, finished event with no check-ins

Read: `app/events/[id]/details/page.tsx:265-360`, `app/events/[id]/details/page.test.ts:205-240`, `tests/helpers/staffPageFakes.ts:88-112`.

- MINOR (test gap; the handoff says the fix "has tests") — `app/events/[id]/details/page.tsx:288` the `attended === 0 ||` branch is the fix ("0 at once"), but no test proves it. `page.test.ts:216` uses the `ended` fixture, which ended 46 hours before NOW (`staffPageFakes.ts:112`), so `now >= end + 10 min` is already true. Remove `attended === 0 ||` and every test still passes. Fix: add a case `treeFor({ start_time: at(-120), end_time: at(-2) }, ['registered'])` expecting `{ value: '0', note: 'no responses' }`. (Read from source.)
- MINOR — `page.tsx:285,288,352-357` a **cancelled** published event is `over`, usually has 0 attended, so the tile reads `0 · no responses`. No survey was ever sent, so "no responses" implies a send that did not happen. Fix: a `lifecycle === 'cancelled'` branch with `value: '—', note: 'event cancelled'` (copy is Ivan's call). (Read from source; copy judgement is inference.)

## Step 1c — photo type check cannot crash the page

Read: `app/account/complete/CompleteClient.tsx:265-306`, `lib/imageSignature.ts` (new), `saveAvatar` in `app/account/actions.ts:845-890`, test names in `CompleteClient.test.tsx:312-321`.

- No finding. `isPicture` and the whole upload sit inside `try/catch`; status is cleared before each try, so no stale error survives a retry. The test at `CompleteClient.test.tsx:321` throws `NotReadableError` from the file read, so it fails if the `try` is removed. Server re-checks size and signature after the upload and clears `avatar_url` on refusal.

## Step 2 — never-reviewed tooling

Read in full: `walk-window.sh`, `scripts/check-ui-sizes.mjs`, `.github/dependabot.yml`, `replay-verify.yml` (diff + head), `cron-dispatch.yml`, `next.config.ts`, `next.config.test.ts`, `package.json` diff, `scripts/ci/replay-and-verify.sh` diff, `supabase/config.toml:95-101`, `vitest.config` project split (grep).

### supabase/config.toml and the CLI pin
- MAJOR (inference; I did not run any CLI) — pinning `version: 2.109.1` in both `replay-verify.yml` jobs is enough **for CI only**. `supabase/config.toml:95` `[inbucket]` still breaks any newer CLI that parses the file: a developer's brew-upgraded CLI (`supabase start`, `migration up --local`) and the Stage 8 route `supabase db push --linked` (CLAUDE.md names it). Nothing in the repo pins the local CLI, and Dependabot (github-actions) will bump the `setup-cli` SHA but never the `version:` input, so the pin silently ages. Failure: on Stage 8 day, `db push` fails on config parse with a newer CLI. Fix, smallest first: (a) one line in `docs/plans/stage8-launch-runbook.md` + `docs/DEFERRED.md`: "CLI pinned to 2.109.1 because config.toml uses `[inbucket]`; rename to the new section before upgrading"; or (b) rename the section to what the current CLI expects and drop the pin, after checking 2.109.1 also accepts the new name. Not a blocker for this commit.

### replay-verify.yml
- MINOR — `replay-verify.yml` `replay` job still uses `actions/checkout@v4` (floating tag) while the new `ledger-tests` job pins `actions/checkout@3d3c42e…` by SHA. Same file, two supply-chain policies. Fix: pin the `replay` checkout to the same SHA. (Read from source.)
- NIT — the pinned action versions (`checkout v7.0.1`, `setup-node v7.1.0`, `pnpm/action-setup v6.1.1`) are newer than my knowledge; I cannot confirm the SHAs match the tags. Verify with `gh api repos/actions/checkout/git/ref/tags/v7.0.1`. (Inference.)
- No finding: `ledger-tests` asserts `API_URL` is `http://127.0.0.1:*` before writing ledger rows, fails on a renamed file (`ls`), runs files serially, no secrets used, `permissions: contents: read`. `on: [push, pull_request]` means Dependabot PRs run it too, which is wanted and needs no secrets.

### package.json
- No finding on the `test:rls` simplification: the five lock-holding files moved to the `serial` vitest project (`vitest.config` LOCK_HOLDING, `fileParallelism: false`, `groupOrder: 1`), so dropping the second command does not make them parallel. `engines.node 24.x` and `packageManager pnpm@10.17.1` match the workflow.
- NIT — `engines.node: "24.x"` without `engine-strict` only warns; fine, just know it does not block a Node 22 install.

### next.config.ts
- No finding on the `serverActions.bodySizeLimit` removal: no Server Action takes a `File` any more (grep `instanceof File` in app/lib/components: none outside tests; avatar and hero go straight to Storage). The removed comment named `uploadAvatar`, which no longer exists.
- NIT (for the enforcement cutover, not now) — the CSP has no `object-src 'none'` and no `form-action 'self'`. Add them when the policy turns enforcing. HSTS carries `preload`; only submit to the preload list once every subdomain is HTTPS. (Read from source.)
- NIT — `next.config.test.ts` checks only the `wss:` entry. Fine for the fix it guards.

### dependabot.yml
- No finding. Grouping minor+patch keeps PR noise low; majors arrive one by one.

### cron-dispatch.yml
- No finding. `permissions: {}` and `curl -fsS` (now prints the HTTP error) are both improvements.

### walk-window.sh (local fixture tool)
- MINOR — `walk-window.sh:14` the ZZ- guard passes silently for an unknown id: `(select title …)` is NULL, `NULL not like 'ZZ-%'` is NULL, the `if` is false, three UPDATEs touch 0 rows, exit 0, and the final select prints nothing. A typo in the event id looks like success. Fix: `if coalesce((select title from events where id='$EV'),'') not like 'ZZ-%' then raise …`. (Read from source; Rule 12.)
- NIT — `$EV` is pasted into SQL unquoted-checked. Local-only tool, so low risk; a `case $EV in *[!0-9a-f-]*) exit 2;; esac` guard costs one line.
- NIT (inference) — clamping several blocks that start past the new end puts them all at `E-1min..E`. If `agenda_blocks` has a no-overlap constraint the commit fails; the error is visible, so harmless.

### check-ui-sizes.mjs
- NIT — the quote tracker in `openTags` (line 52-59) does not understand `${…}` inside template literals or apostrophes in JSX comments inside a tag; a nested backtick can end a tag scan early and miss a height. Low impact for a lint script. (Read from source.)
- No other finding; `h-11`/`min-h-11` allowed, bracket heights flagged, `components/ui/` exempt by design.

## Step 3 — tests/ and app/**/actions.ts (partial, sampled)

Read diffs: `tests/helpers/clients.ts`, `tests/cpd/attendance_issuance.rls.test.ts`, `tests/cpd/confirm_credit_entry.rls.test.ts`, `tests/rls/audited_table_writes.rls.test.ts`, `app/invite/[token]/actions.ts`, `app/settings/team/actions.ts`, `app/login/actions.ts`, `app/account/sign-in/actions.ts`; grep of `app/settings/team/TeamClient.tsx`.

- MINOR (inference) — `tests/cpd/attendance_issuance.rls.test.ts` `cleanupA2` now deletes the licence, body and user with `mustDelete`. If an assertion fails after credit was posted (the path the test exists to catch), the body delete hits the ledger's NO ACTION FK and `mustDelete` throws in cleanup, which can bury the real assertion error under a fixture error. Only runs in CI (`ledger-tests`). Fix: none needed if cleanup runs in `afterEach`/`finally` and vitest reports both; otherwise wrap cleanup so it logs and does not throw.
- No finding: `fixtureCode()` (UUID tail) removes the timestamp-collision class against permanent rows. `createInviteLink` no longer returns a raw Postgres message and logs only `code` (Rule 10). Both magic-link doors call the shared limiter after trimming and lower-casing.
- Not checked for lack of budget: the other 16 changed test files and `app/account/actions.ts`, `app/events/[id]/**/actions.ts`, `app/events/[id]/details/export*Actions.ts` diffs.

## Other observations
- MINOR — untracked `supabase/migrations/.claude/autoharness` (also `.claude/skills/.claude/`, `.claude/skills/eventar-mvp-acceptance-walk/.claude/`). A stray directory inside `supabase/migrations/` is swept by `git add -A` into the commit Ivan approves. The CLI ignores subfolders, but it is noise in the migration history folder and may hold session state. Fix: delete it, or add `**/.claude/autoharness` to `.gitignore`, before the commit. (Read from `git status`; contents not opened.)

## Totals
BLOCKER 0 · MAJOR 1 · MINOR 8 · NIT 9

MAJOR: CLI pin to 2.109.1 fixes CI only; `config.toml [inbucket]` still breaks any newer local CLI and the Stage 8 `db push --linked` route, and Dependabot will not move the pin. Record it in the runbook or rename the section.

## Coverage
Read in full: `supabase/migrations/20261125130000_magic_link_backoff.sql`, `lib/doorRateLimit.ts`, `lib/doorRateLimit.test.ts`, `lib/imageSignature.ts`, `.claude/skills/eventar-mvp-acceptance-walk/scripts/walk-window.sh`, `scripts/check-ui-sizes.mjs`, `.github/dependabot.yml`, `.github/workflows/cron-dispatch.yml`, `next.config.ts`, `next.config.test.ts`.
Read in part: `lib/rateLimit.ts` (1-80 + diff), `app/events/[id]/details/page.tsx` (255-370), `details/page.test.ts` (205-240), `tests/helpers/staffPageFakes.ts` (88-112), `app/account/complete/CompleteClient.tsx` (270-306), `app/account/actions.ts` (`saveAvatar`), `replay-verify.yml` (diff + head), `package.json` diff, `supabase/config.toml` (95-101), `vitest.config` (grep), `scripts/ci/replay-and-verify.sh` diff, step 3 diffs listed above.
Skipped: B9/RAG files (other session); remaining test diffs and action diffs (budget); all UI components (phone work stopped, not in scope); `.env.local` (never read). Nothing was run.
