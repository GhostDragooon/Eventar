# Production-mode checks, 2026-11-25 (card C2)

Build: `next build` then `next start -p 3100` from an isolated copy of the working tree at `a3efc83` plus the uncommitted MVP-ready changes. Local Supabase only. No `.env.local`. Source marks: every line below was executed.

## Signed out

```
## listener
node 52848
## dev-preview gate
/dev-preview-uiport 404
/dev-preview-uiport/login 404
/dev-preview-uiport/dashboard 404
/dev-preview-uiport/events 404
/dev-preview-uiport/ux-01 404
## headers
-- /
HTTP/1.1 200 OK
Strict-Transport-Security: max-age=63072000; includeSubDomains; preload
X-Content-Type-Options: nosniff
X-Frame-Options: DENY
Referrer-Policy: strict-origin-when-cross-origin
Permissions-Policy: camera=(self), microphone=(), geolocation=()
Content-Security-Policy-Report-Only: default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline' https://fonts.g
Cache-Control: private, no-cache, no-store, max-age=0, must-revalidate
-- /login
HTTP/1.1 200 OK
Strict-Transport-Security: max-age=63072000; includeSubDomains; preload
X-Content-Type-Options: nosniff
X-Frame-Options: DENY
Referrer-Policy: strict-origin-when-cross-origin
Permissions-Policy: camera=(self), microphone=(), geolocation=()
Content-Security-Policy-Report-Only: default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline' https://fonts.g
Cache-Control: s-maxage=31536000
-- /events
HTTP/1.1 200 OK
Strict-Transport-Security: max-age=63072000; includeSubDomains; preload
X-Content-Type-Options: nosniff
X-Frame-Options: DENY
Referrer-Policy: strict-origin-when-cross-origin
Permissions-Policy: camera=(self), microphone=(), geolocation=()
Content-Security-Policy-Report-Only: default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline' https://fonts.g
Cache-Control: private, no-cache, no-store, max-age=0, must-revalidate
## staff routes signed out
/dashboard 307 http://localhost:3100/login?next=%2Fdashboard
/participants 307 http://localhost:3100/login?next=%2Fparticipants
/settings 307 http://localhost:3100/login?next=%2Fsettings
/settings/team 307 http://localhost:3100/login?next=%2Fsettings%2Fteam
/events/new 307 http://localhost:3100/login?next=%2Fevents%2Fnew
## source maps
map files under .next/static: 0
scripts checked: 18, maps served: 0
## absolute paths in HTML
/ matches: 0
/login matches: 0
/events matches: 0
/does-not-exist matches: 0
/events/not-a-uuid matches: 0
## error pages
/does-not-exist 404 stack-lines: 0 pg-codes: 
/events/not-a-uuid 200 stack-lines: 0 pg-codes: 
/events/not-a-uuid/calendar.ics 404 stack-lines: 0 pg-codes: 
/checkin/confirm?code=zzz 200 stack-lines: 0 pg-codes: 
/events/00000000-0000-0000-0000-000000000000 200 stack-lines: 0 pg-codes: 
## review mode must be off
/dashboard 307
## cron without secret
401
## csp report
wrong type 204
```

## Signed in as a temporary local organiser admin

```
## staff routes signed in
/dashboard 200 Cache-Control: private, no-cache, no-store, max-age=0, must-revalidate
/participants 200 Cache-Control: private, no-cache, no-store, max-age=0, must-revalidate
/settings 200 Cache-Control: private, no-cache, no-store, max-age=0, must-revalidate
/settings/team 200 Cache-Control: private, no-cache, no-store, max-age=0, must-revalidate
/events/new 200 Cache-Control: private, no-cache, no-store, max-age=0, must-revalidate
/events/<id>/checkin 200 Cache-Control: private, no-cache, no-store, max-age=0, must-revalidate
/events/<id>/details 200 Cache-Control: private, no-cache, no-store, max-age=0, must-revalidate
```

## Reading

| Check | Result |
|---|---|
| dev-preview routes in production | Pass: 404 |
| Security headers | Pass: HSTS, nosniff, X-Frame-Options DENY, Referrer-Policy, Permissions-Policy, CSP Report-Only. No X-Powered-By |
| Signed-in staff pages cache headers | Pass: `private, no-cache, no-store` on 7 of 7 |
| Signed-out staff routes | Pass: 307 to `/login` with `next` |
| Source maps | Pass: 0 map files, 0 of 18 scripts serve one |
| Absolute paths in HTML | Pass: none on 5 pages |
| Error pages | Pass: no stack lines, no Postgres codes |
| Cron without secret | Pass: 401 |
| `/events/<non-uuid>` | Open: renders the crash page with status 200. Frontend item 4 awaits approval |
| `/login` | Static page, `s-maxage=31536000`. It holds no user data. A deploy replaces it |

## Found during these checks

`connect-src` listed `https://*.supabase.co` only. In Chrome an `https:` source does not cover a `wss:` socket (proved with an enforced policy on a dummy host: the socket was blocked). The policy is Report-Only, so nothing was blocked yet; enforcing it would have stopped live updates on the check-in desk. Fixed in `next.config.ts` with `next.config.test.ts` (failed first, then passed). The header in this run predates the fix; the final gate build carries it.
