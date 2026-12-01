# Stage 8 launch runbook

_Written 2026-11-25. Nothing in this file has been run. Deploy stays PAUSED until Ivan says go._

Tags: **[Ivan]** only Ivan can do it. **[Ivan go]** Claude runs it after Ivan says yes to that step. **[Claude]** local work, no go needed.
Source marks: **(repo)** read in this tree. **(vendor)** found by web search on 2026-11-25, confirm in the dashboard. **(inference)** not checked.

## 0. Rulings needed before step 1

| # | Question | Recommendation | Tag |
|---|---|---|---|
| R1 | Email switch: the five calls in `docs/plans/mvp/EMAIL-SWITCH-HANDOVER.md` §0 | Land both commits; three-state email mode | [Ivan] |
| R2 | Vercel advises against a proxy in front of it; its Bot Protection does not work behind one (vendor). The Cloudflare ruling stands | Keep Cloudflare; use Cloudflare for bot controls | [Ivan] |
| R3 | Turnstile is not wired in code (repo). Launch without it, or add it first | Add it before open public registration | [Ivan] |
| R4 | Enforcing CSP with nonces: before launch or after the pilot | After the pilot | [Ivan] |
| R5 | anon-readable columns (`docs/DEFERRED.md`) | Revoke `events.created_by` after listing public reads | [Ivan] |
| R6 | Solicitor sign-off on consent copy, Terms and Privacy (`docs/legal/`) | Required before real attendees | [Ivan] |

## 1. Code that must land first

| # | Step | Tag |
|---|---|---|
| 1.1 | Commit the MVP readiness batch, then push | [Ivan go] |
| 1.2 | Confirm `replay-verify` is green on GitHub (first run with the pinned CLI) | [Claude] |
| 1.3 | Land the email switch (`04fdc9c`, `fb49ac1`) after R1; rewrite `CLAUDE.md` Hard Rule 7 in the same change | [Claude] |
| 1.4 | ~~Fix the avatar size limit.~~ Done 2026-11-25: the photo goes straight to Storage (6 MB), so the 4.5 MB Function body limit no longer applies. Apply migration `20261125100000` with the others | [Claude] |
| 1.5 | Set the real sales address (`NEXT_PUBLIC_SALES_EMAIL`; the code default is a dummy) (repo) | [Ivan] |

## 2. Accounts and cost

| # | Step | Tag |
|---|---|---|
| 2.1 | Domain, Vercel team, Cloudflare zone, Resend account, Supabase organisation | [Ivan] |
| 2.2 | Check plan limits: commercial use on Vercel; Cloudflare rate-limit rule quota (reported Free 1, Pro 2, Business 5, older sources, vendor); whether the `matches` regex in `rl-events-register` needs a higher plan (not confirmed) | [Ivan] |

`docs/security/EDGE_RULES_READY.md` lists seven rate-limit rules. On a plan with fewer, keep `rl-checkin-confirm` first, then the two log-in paths.

## 3. Database (Singapore, `ap-southeast-1`)

| # | Step | Tag |
|---|---|---|
| 3.1 | Create the project; keep the database password in the dashboard and a password manager only | [Ivan] |
| 3.2 | `supabase link` to the new project | [Ivan] |
| 3.3 | `supabase db push --linked` (all migrations, including `20261122*` door rights and `20261125*` hardening). Never `db reset`. Never run `supabase/seed.sql` on a hosted project | [Ivan go] |
| 3.4 | Read-only checks: the grant gates in `scripts/ci/replay-and-verify.sh`, the three chain verifiers, bucket limits for `avatars`, accrediting bodies present | [Ivan go] |
| 3.5 | Create the first organisation and the first `eventar_staff` row (SQL prepared by Claude, shown to Ivan before it runs) | [Ivan go] |
| 3.6 | Decide Seoul: freeze, keep as test, or delete. If Seoul stays in use, count legacy registration codes there (query in `docs/DEFERRED.md` M5 row) | [Ivan] |

## 4. Auth (Supabase dashboard)

| # | Step | Tag |
|---|---|---|
| 4.1 | **Custom SMTP (Resend).** The default mailer delivers only to project team members (vendor). Without this, nobody outside the team can log in | [Ivan] |
| 4.2 | Raise the auth email rate limit: the custom-SMTP default is reported as 30 per hour (vendor). Size it for the largest expected sign-up burst | [Ivan] |
| 4.3 | "Confirm email" ON (staff identity depends on it, Q52) (repo) | [Ivan] |
| 4.4 | Password sign-up closed; magic-link sign-up for new attendees still works. Test both after setting (inference: which dashboard switches give this) | [Ivan] |
| 4.5 | Site URL = production origin. Redirect URLs = production `/auth/callback` only; no `192.168.*` wildcard, no localhost | [Ivan] |
| 4.6 | Secure password change ON; minimum password length 8 or more; leave MFA settings until the staff MFA work | [Ivan] |

## 5. Email (Resend)

| # | Step | Tag |
|---|---|---|
| 5.1 | Verify the sending domain (SPF, DKIM, DMARC) | [Ivan] |
| 5.2 | Create two keys: one for the app, one for Supabase SMTP | [Ivan] |

## 6. Vercel

| # | Step | Tag |
|---|---|---|
| 6.1 | Create the project from the repository. Node 24, pnpm 10.17.1 (`package.json`). Function region Singapore (`sin1`) | [Ivan] |
| 6.2 | Turn on Deployment Protection for preview URLs. Preview must not point at the production database | [Ivan] |
| 6.3 | Set the environment matrix below, secrets marked Sensitive | [Ivan] |

| Variable | Production | Preview | Note |
|---|---|---|---|
| `NEXT_PUBLIC_SUPABASE_URL` | Singapore | separate project or none | build-time |
| `NEXT_PUBLIC_SUPABASE_ANON_KEY` | Singapore | same rule | build-time |
| `SUPABASE_SERVICE_ROLE_KEY` | Sensitive | never the production key | server only |
| `NEXT_PUBLIC_SITE_URL` | `https://<domain>` | preview origin | required; production throws without it |
| `NEXT_PUBLIC_SALES_EMAIL` | real address | any | dummy if unset |
| `RESEND_API_KEY` | Sensitive | set too, or sends fail after step 1.3 | |
| `RESEND_FROM_EMAIL` | verified sender | sandbox sender | |
| `CRON_SECRET` | Sensitive, `openssl rand -base64 32` | unset | unset = 503 |
| `TRUSTED_PROXY` | leave unset until step 8.3 passes | unset | then `cloudflare` |
| `CPD_ISSUANCE_ENABLED` | unset = issuance ON; set `false` to hold credit | | Ivan decides at launch |
| `EVENTAR_REVIEW_MODE` | **never set** | never set | |

## 7. Scheduler

| # | Step | Tag |
|---|---|---|
| 7.1 | GitHub repository secrets `SITE_URL` and `CRON_SECRET` for `.github/workflows/cron-dispatch.yml` (every 5 minutes; GitHub may delay scheduled runs) | [Ivan] |
| 7.2 | Run it once by hand (`workflow_dispatch`) and read the JSON: `ok: true`, nothing under `needsAttention` | [Ivan go] |

## 8. Edge (Cloudflare)

Order matters. Forged `cf-connecting-ip` headers are trusted once `TRUSTED_PROXY` is set, so the origin is locked first. Between 8.1 and 8.3 the app sees Cloudflare's addresses, so every per-IP limit (log-in, sign-up, check-in, calendar) is shared by many people (inference). Do 8.1 to 8.3 in one sitting, before real traffic.

| # | Step | Tag |
|---|---|---|
| 8.1 | Add DNS as **DNS-only**. Wait until Vercel verifies the domain and issues the certificate. Then turn the proxy on, SSL mode **Full (strict)** (Flexible loops, vendor). No "cache everything" rule. Do not block or redirect `/.well-known/acme-challenge/*` (inference: certificate renewal) | [Ivan] |
| 8.2 | **Lock the origin.** Cloudflare Transform Rule adds a secret request header; a Vercel Firewall custom rule denies requests without it, on every domain including `*.vercel.app` (inference: check what the plan allows; Vercel Verified Proxy is the vendor feature to read first) | [Ivan] |
| 8.3 | Prove it: a direct request to the `*.vercel.app` URL, with a forged `cf-connecting-ip`, is refused. Only then set `TRUSTED_PROXY=cloudflare` and redeploy | [Ivan go] |
| 8.4 | Skip rule so WAF and challenges do not stop `POST /api/cron/dispatch` | [Ivan] |
| 8.5 | Apply WP-1 to WP-3 from `docs/security/EDGE_RULES_READY.md`; run its curls; save results in `docs/security/evidence/` | [Ivan] rules, [Ivan go] curls |

## 9. People and mailboxes

| # | Step | Tag |
|---|---|---|
| 9.1 | A monitored `security@` mailbox | [Ivan] |
| 9.2 | Fill the contacts checklist in `docs/security/INCIDENT_RESPONSE_PLAYBOOK.md` | [Ivan] |

## 10. Proof on the live site

Use an event with **no CPD accreditation** first: a CPD check-in writes permanent `credit_ledger` rows.

| # | Check | Pass | Tag |
|---|---|---|---|
| 10.1 | Headers on `/` and `/login` | HSTS, `X-Frame-Options: DENY`, no `x-powered-by` | [Ivan go] |
| 10.2 | Staff magic link to a mailbox outside the Supabase team | Arrives, lands on `/dashboard` | [Ivan] |
| 10.3 | Create and publish an event, register from a phone | Confirmation email arrives; `email_log.status = sent` | [Ivan] |
| 10.4 | Staff check-in and self check-in | Row `attended`, desk counter correct | [Ivan] |
| 10.5 | Scheduler | Reminder and survey emails arrive once each | [Ivan] |
| 10.6 | Rate limits | `rate_limits` keys show visitor addresses, not Cloudflare addresses | [Ivan go] |
| 10.7 | Avatar upload at the new limit | Succeeds | [Ivan] |

## 11. Rollback

- App: Vercel instant rollback to the last good deployment. [Ivan]
- Database: forward only. Each `20261125*` migration states its reverse in its header or is a grant that can be re-granted. [Ivan go]
- Edge: turn the proxy off (DNS-only) **and** remove `TRUSTED_PROXY` and the origin rule together. [Ivan]

## Sources (vendor, read 2026-11-25)

- https://vercel.com/kb/guide/cloudflare-with-vercel
- https://vercel.com/docs/security/reverse-proxy
- https://vercel.com/docs/errors/function_payload_too_large
- https://developers.cloudflare.com/waf/rate-limiting-rules/
- https://supabase.com/docs/guides/auth/auth-smtp
- https://supabase.com/docs/guides/platform/going-into-prod
