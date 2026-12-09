---
name: eventar-production-mode-checks
description: Use when running Eventar production-mode security checks.
category: verification
---

# Eventar production-mode checks: build, start, probe, then write evidence

Run the checks against `next build` and `next start -p 3100`, never `next dev`. Dev-only branches hide production faults.

1. Build the tree under test and start it under the lock. Local Supabase only; see `eventar-live-verify-worktree`.
2. Mint a staff cookie with `eventar-local-session-mint`. Delete that user after the run.
3. Run `scripts/prod-smoke.sh http://localhost:3100 <cookie-file>`. Every evidence line must come from a run.
4. Write `docs/security/evidence/<date>-production-mode-checks.md` from `references/prod-check-template.md`. Put the verdict per check in the table and paste the raw output below it.
5. Name each open item with its scope (public or staff-only). Open items wait for Ivan's pick.

Known cases:
- Staff routes on a malformed id crash (22P02) while the public route returns not-found. Fix with `uuid-route-param-guard`.
- Confirm a probe path before posting to it: `find app -path '*csp-report*'` gives `/api/security/csp-report`. A wrong path returns 404 and looks like a failure.
- `connect-src` needs `wss://*.supabase.co`; an `https:` source does not cover a websocket. See `csp-websocket-connect-src`.
- Probe streamed pages by digest, not status. See `nextjs-streamed-status-probe`.
- Cron routes: check by hand that a request without the secret returns 401.
