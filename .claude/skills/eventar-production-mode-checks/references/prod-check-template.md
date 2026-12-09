# Production-mode checks, <date> (<card or purpose>)

Build: <commit and uncommitted changes>, `next build` then `next start -p 3100`. Local Supabase only. Every line below was executed.

## Reading

| Check | Result |
|---|---|
| dev-preview routes in production | Pass or fail: status codes |
| Security headers | Pass or fail: list present headers, note any X-Powered-By |
| `connect-src` websocket origin | Pass or fail: `wss://` present |
| Signed-out staff routes | Pass or fail: 307 to `/login` with `next` |
| Signed-in staff cache headers | Pass or fail: `private, no-cache, no-store` |
| Source maps | Pass or fail: count served |
| Absolute paths in HTML | Pass or fail: count |
| Malformed id on staff routes | Pass or open: digest read per route |
| CSP report endpoint | Pass or fail: codes for wrong and right type |
| Cron without secret | Pass or fail: 401 |

## Found during these checks

One paragraph per finding: cause, evidence, fix status.

## Raw output

```
<paste prod-smoke.sh output>
```
