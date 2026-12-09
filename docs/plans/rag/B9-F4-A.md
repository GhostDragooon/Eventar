# B9-F4-A staff find and cite rule passages for form fields

STATUS: DONE (2026-12-09). Built, reviewed by two separate agents, backtested on the local stack. Committed locally, NOT pushed. Card: `rag/B9-F4-A-card.md`.

Changed (all in `services/rag_api/`): `src/rag_api/worker/forms.py` (new `suggest`; `cite --retrieval-query-id`), `tests/test_forms_cli.py` (+42 test cases), new `tests/test_forms_suggest_integration.py`, `README.md` (section "Forms"). No migration, no TypeScript, no new SQL function.

## Behaviour
- `suggest --field-id <id> [--query "<words>"]`: reads the field's label through the same client the sibling commands use, posts `/retrieve` (`rule_lookup`, `body_rule_source`, production mode) to `RAG_API_URL` (default `http://127.0.0.1:8100`) with the staff token, prints the search id then up to 5 candidates (chunk id, title, version, page, section, a quote line ready to paste after `--quote`). A failed gate prints `no passage: <codes>`, exit 0. Stderr: "search results, not answers".
- `cite --retrieval-query-id <uuid>`: passed as `p_retrieval_query_id`; absent keeps the old call. A foreign-key failure on it says to copy the first line of `suggest`.
- Exit codes: 1 bad input; 2 token missing, invalid, expired or not allowed (HTTP 401, 403 from the API); 3 API unreachable, other API errors, malformed answer; 4 auth service unavailable.

## Gates (2026-12-09)
| Gate | Result |
|---|---|
| `uv run pytest -q`, local stack | 647 passed |
| CI command, `-m "not integration"` | 635 passed, 5 skipped (the new integration file is the fifth skip) |
| New integration test | `suggest` through the real app, `cite`, stored `retrieval_query_id` equals the trace id; without the flag the column is null; 0 rows left |
| Mutants | 17 of 17 killed (query default, 240 cut, exit codes, trace pass-through, best-line choice, stop words, status check, note, use case, 500 limit, http guard, 401 exit, escaping, control characters) |
| Real run, API on port 8100, Stage 3 baseline corpus | below |
| Teardown | 0 template rows, 0 traces; 4 corpus documents and `credit_ledger` 1,892 unchanged |

## Backtest: 4 fields of an HKCP draft map (label as the search words)
| Field label | Right passage in the 5 shown? |
|---|---|
| CME points required in a cycle | Yes, #1 (HKCP operational "minimum requirement is 90 Points in each 3-year cycle") |
| Category of CME activity | No (other body's point allocation and activity lists) |
| Maximum points for journal reading | Partly (#2 self-assessment cap, #5 publications; no passage on journal reading as such) |
| Exemption from CME requirements | Partly (HKAM exemptions #3, a different body; HKCP overseas recognition #1) |

1 of 4 clear, 2 partial, 1 none. Four fields prove nothing about the rate; S3-E measured 0.75 recall at 5. The point: the label alone is a weak query, and staff must read. `cite` with the HKCP passage and `--retrieval-query-id` stored the id (the row's trace exists, status `pass`); the MCHK passage was refused (`chunk is not an eligible source for this template`); an unknown search id was refused by the foreign key (now with a clear message). No field needed `--chunk-id` from the heading case in this sample; the README names it.

## Reviews (two separate agents)
- Dev lens: SHIP. Fixed: the quote line was raw and unescaped (now single-quoted, ready for the shell, control characters replaced); word matching was a substring test (now whole words, best line, stop words, and a plain label when nothing matches); one-letter words; blank label message; `RAG_API_URL` validated (scheme, plain http only to localhost, password never printed); `chunk_id` checked as a uuid; token never printed (tests on every failure path); docstring exit codes; the integration test patches only the CLI's `httpx`.
- User lens: SHIP after fixes. Fixed: the quote line could be the wrong line (same fix); wrong-body candidates (README: compare the title with `--body`); terms (search id = `query_id`, chunk id, candidate); bad search id message; token expiry mid-search (exit 2 with "sign in again"); `no passage` reason codes and dead ends; the Order bullet now names `suggest`; ports. Left: `suggest` cannot filter by the form's body (the API has no such field), so the title check stays manual.

## Findings and veto-able choices
1. **The card said the field is read "through the user's client"; the code uses the privileged client, as every sibling command does.** Siblings win (Rule 7 of the card contract). Nothing org-scopes the read today either way.
2. **Auth errors from the API map to exit 2 and 4**, not 3 as the card's short text said, so the documented exit codes stay true.
3. **A candidate from another body is shown.** `suggest` cannot know the form's body without a join the API does not offer; `cite` refuses it. A `body` filter on `/retrieve` is a Stage 4 candidate.
4. **Label-as-query is weak** (backtest above). A stronger default (label plus the body's own words) needs a ruling and measurement; not built.
5. Heading-only requirements stay unreachable (S3-E finding); the README tells staff to ask Ivan for the chunk id.
