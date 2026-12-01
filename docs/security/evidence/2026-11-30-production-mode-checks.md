# Production-mode checks, 2026-11-30 (card C2, rerun on the final tree)

Build: the gated snapshot (`654ffb8` plus the uncommitted MVP-ready and B9 changes, taken 19:52), `next build` then `next start -p 3100`. Local Supabase only. No `.env.local` values. Every line below was executed.

## Reading

| Check | Result |
|---|---|
| dev-preview routes in production | Pass: 404 on 5 |
| Security headers (`/`, `/login`, `/events`) | Pass: HSTS, nosniff, X-Frame-Options DENY, Referrer-Policy, Permissions-Policy, CSP Report-Only; no X-Powered-By |
| `connect-src` websocket origin | Pass: `wss://*.supabase.co` now present (was missing on 2026-11-25) |
| Signed-out staff routes | Pass: 307 to `/login` with `next` (8 of 8) |
| Signed-in staff pages cache headers | Pass: `private, no-cache, no-store` on all probed |
| Source maps | Pass: 0 map files; 0 of 21 scripts serve one |
| Absolute paths in HTML | Pass: none on 5 pages |
| Error pages | Pass: no stack lines, no Postgres codes in HTML |
| `/events/<non-uuid>` and unknown UUID (signed out) | Pass: not-found digest and `noindex`; HTTP 200 because the page streams. Closed since 2026-11-25 |
| `/events/<non-uuid>/calendar.ics` | Pass: 404 |
| Cron without secret | Pass: 401 |
| CSP report endpoint (`/api/security/csp-report`) | 204 for both a wrong and a right content type |
| Staff pages `/events/<non-uuid>/{edit,checkin,details,registrations,poster}` | **Open: server error** `22P02 invalid input syntax for type uuid` (digest 1918246051, seen in the server log only). Not-found is expected. Staff only; needs a mistyped address. Waits for Ivan's pick |
| `/login` | Static page, `s-maxage=31536000`. It holds no user data. A deploy replaces it |

## Raw output

```
## listener
node 1312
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
Content-Security-Policy-Report-Only: default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline' https
Cache-Control: private, no-cache, no-store, max-age=0, must-revalidate
-- /login
HTTP/1.1 200 OK
Strict-Transport-Security: max-age=63072000; includeSubDomains; preload
X-Content-Type-Options: nosniff
X-Frame-Options: DENY
Referrer-Policy: strict-origin-when-cross-origin
Permissions-Policy: camera=(self), microphone=(), geolocation=()
Content-Security-Policy-Report-Only: default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline' https
Cache-Control: s-maxage=31536000
-- /events
HTTP/1.1 200 OK
Strict-Transport-Security: max-age=63072000; includeSubDomains; preload
X-Content-Type-Options: nosniff
X-Frame-Options: DENY
Referrer-Policy: strict-origin-when-cross-origin
Permissions-Policy: camera=(self), microphone=(), geolocation=()
Content-Security-Policy-Report-Only: default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline' https
Cache-Control: private, no-cache, no-store, max-age=0, must-revalidate
wss in connect-src: wss://*.supabase.co 
## staff routes signed out
/dashboard 307 http://localhost:3100/login?next=%2Fdashboard
/participants 307 http://localhost:3100/login?next=%2Fparticipants
/settings 307 http://localhost:3100/login?next=%2Fsettings
/settings/team 307 http://localhost:3100/login?next=%2Fsettings%2Fteam
/events/new 307 http://localhost:3100/login?next=%2Fevents%2Fnew
/events/not-a-uuid/edit 307 http://localhost:3100/login?next=%2Fevents%2Fnot-a-uuid%2Fedit
/events/not-a-uuid/checkin 307 http://localhost:3100/login?next=%2Fevents%2Fnot-a-uuid%2Fcheckin
/events/not-a-uuid/details 307 http://localhost:3100/login?next=%2Fevents%2Fnot-a-uuid%2Fdetails
## source maps
map files under .next/static: 0
scripts checked: 21, maps served: 0
## absolute paths in HTML
/ matches: 0
/login matches: 0
/events matches: 0
/does-not-exist matches: 0
/events/not-a-uuid matches: 0
## error pages (status, stack lines, postgres codes)
/does-not-exist 404 stack=0 pg= noindex=1
/events/not-a-uuid 200 stack=0 pg= noindex=1
/events/not-a-uuid/calendar.ics 404 stack=0 pg= noindex=0
/checkin/confirm?code=zzz 200 stack=0 pg= noindex=1
/events/00000000-0000-0000-0000-000000000000 200 stack=0 pg= noindex=1
/invite/garbage 200 stack=0 pg= noindex=0
## cron without secret
401 
dispatch
## csp report wrong type
404 
## staff routes signed in
/dashboard 200 | private, no-cache, no-store, max-age=0, must-revalidate | crash=0 pg=
/participants 200 | private, no-cache, no-store, max-age=0, must-revalidate | crash=0 pg=
/settings 200 | private, no-cache, no-store, max-age=0, must-revalidate | crash=0 pg=
/settings/team 200 | private, no-cache, no-store, max-age=0, must-revalidate | crash=0 pg=
/events/new 200 | private, no-cache, no-store, max-age=0, must-revalidate | crash=0 pg=
/events/663bb6b0-0980-4b5b-adb3-6b246390529c/checkin 200 | private, no-cache, no-store, max-age=0, must-revalidate | crash=0 pg=
/events/663bb6b0-0980-4b5b-adb3-6b246390529c/details 200 | private, no-cache, no-store, max-age=0, must-revalidate | crash=0 pg=
/events/663bb6b0-0980-4b5b-adb3-6b246390529c/edit 200 | private, no-cache, no-store, max-age=0, must-revalidate | crash=0 pg=
/events/not-a-uuid/edit 200 | private, no-cache, no-store, max-age=0, must-revalidate | crash=0 pg=
/events/not-a-uuid/checkin 200 | private, no-cache, no-store, max-age=0, must-revalidate | crash=0 pg=
/events/not-a-uuid/details 200 | private, no-cache, no-store, max-age=0, must-revalidate | crash=0 pg=
/events/not-a-uuid/registrations 200 | private, no-cache, no-store, max-age=0, must-revalidate | crash=0 pg=
/events/not-a-uuid/poster 200 | private, no-cache, no-store, max-age=0, must-revalidate | crash=0 pg=
```

The raw run posted the report to a wrong path (404); the rerun on `/api/security/csp-report` gave 204 and 204.

## Update 2026-11-30, later (Round 13 build)

The staff non-UUID row above is fixed. New production build, local stack: `/events/not-a-uuid/{checkin,edit,details,registrations,analytics,poster}` signed in as staff give the not-found digest and page (6 of 6), a real id still loads, and the server log holds no `22P02`. HTTP status stays 200 because the pages stream.
