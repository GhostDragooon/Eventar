# B9-F4-B staff command-line sign-in

STATUS: DONE (2026-12-09). Built, reviewed by two separate agents, backtested on the local stack. Pushed (`b11b9882`, 2026-12-09). Follows Ivan's "I agree with option 1, subject to the conditions" on how staff get a token for F4.

**What this is, and is not.** A bridge for developers and technical staff. It needs a terminal. It does NOT show that non-technical staff can use F4: for them the answer is a web screen (Ivan's option 3), not built. Nobody has answered whether the staff who need F4 use a terminal.

Changed (all in `services/rag_api/`): new `src/rag_api/auth/staff_session.py`, new `src/rag_api/worker/login.py`, `src/rag_api/worker/forms.py` (`session()` and `suggest` take the token from `staff_session.token()`), `tests/conftest.py` (autouse: tests never touch a real session file), new `tests/test_staff_session.py`, `tests/test_forms_cli.py` (+7 cases), `README.md` (Forms, "Sign in").

## Behaviour (Ivan's six conditions)
1. **No email template change.** Probed on the local stack: the default sign-in email carries only a link; the CLI exchanges the link's one-time hash (`/auth/v1/verify`, `type=magiclink`), so the web login is untouched.
2. **Hosted settings: NOT verified.** Code length, email rate limit and email text on the hosted project cannot be read from here. README note for Stage 8: the email must still carry `verify?token=<hash>&type=magiclink`.
3. **Role gate, not address gate, and no account creation.** `create_user: false` on every request. After redeeming, `login` calls the same `verify_token` and `resolve_staff` the forms commands use and requires role `eventar_staff`. Anyone else: exit 2, nothing saved, the server session ended.
4. **Refresh.** The file holds access and refresh token. `token()` renews when under 60 s remain, under a file lock so two commands do not both spend one refresh token. A dead refresh token deletes the file and says to sign in again; an outage keeps it.
5. **No token in the terminal or shell history.** The pasted link is read with `getpass` (not echoed). Nothing prints a token or the link. File `~/.config/eventar/staff-session.json` (or `EVENTAR_STAFF_SESSION_FILE`), folder 0700, file 0600, written through `mkstemp` (never through a planted file or link); a file readable by others is refused. `logout` renews an expired token first so the server session really ends, then deletes the file, and says so when the service could not be told.
6. **Automation route kept.** `RAG_STAFF_JWT` wins over the file. `evaluation.runner`, `ingest_corpus` and `scripts/rag/query.sh` still read only the variable.
Exit codes as the siblings: 0 ok, 1 invalid input or cannot save, 2 not authorised or link refused, 3 too many requests, 4 sign-in service unavailable.

## Gates (2026-12-09)
| Gate | Result |
|---|---|
| `uv run pytest -q`, local stack | 714 passed |
| CI command, `-m "not integration"` | 702 passed, 5 skipped |
| Mutants | 24 of 24 killed (create_user, margin, file mode, folder mode, link type, mode check, clear on dead token, env precedence, logout renewal, server end, lock re-read, save, refused link, 429, 401 as ended, role gate, end on refuse, end on save failure, hidden paste, Ctrl-C, EOF, forms exit code, forms token header) |
| Real run, local auth and Mailpit | not signed in exit 2; login with a pasted real link, file 0600, no secret printed; forms command used the saved session; expired token renewed and refresh token rotated; same link twice refused; non-staff and `body_admin` refused with nothing saved; unknown address refused; logout; after logout exit 2 |
| Teardown | 3 auth users, 2 staff rows, 1 org, all mails removed (0 left) |

## Reviews (two separate agents)
- Dev lens (security): FIX, no blocker; 4 medium. Fixed: temp file followed a planted link (now `mkstemp`); renewal race could delete a fresh session (lock, re-read, no clear if another command renewed); `logout` sent an expired token and still said "Signed out" (now renews first and reports); README listed the wrong variables (all three are needed). Low: save and clear errors are plain exit-1 messages; Ctrl-C clean; a world-readable file is refused.
- User lens: FIX, no blocker; 3 major. Fixed: pasted link echoed (now hidden); README did not say how to get the link address, what it looks like, or what to do when no email comes; "not authorised" could not tell wrong role from wrong address; plus wording (stack, session, Ctrl-C, forms "not signed in" now names the command).

## Findings and veto-able choices
1. **The terminal question is open.** If staff do not use one, this helps developers only and a web screen (option 3) is still needed.
2. **An unknown address looks like success** (the service sends nothing and says nothing; that is how no account is created). The prompt and README say what to do when no email arrives.
3. **Unix only** (`fcntl` lock). Staff run macOS or Linux.
4. **`SUPABASE_SERVICE_ROLE_KEY` is loaded though login does not use it:** `settings` requires all three variables at import. Decoupling is out of scope; README says set all three.
5. **Hosted settings unverified** (item 2): an Ivan or Stage 8 check.
