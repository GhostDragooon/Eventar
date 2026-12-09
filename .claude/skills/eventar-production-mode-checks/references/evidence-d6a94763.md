| CSP report endpoint (`/api/security/csp-report`) | 204 for both a wrong and a right content type |
| `connect-src` websocket origin | Pass: `wss://*.supabase.co` now present (was missing on 2026-11-25) |
The raw run posted the report to a wrong path (404); the rerun on `/api/security/csp-report` gave 204 and 204.