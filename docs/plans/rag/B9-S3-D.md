# B9-S3-D `POST /retrieve`, retriever and gate

STATUS: DONE (2026-12-09), session "Hanfoff RAG building". Not pushed.

Changed (all under `services/rag_api/` unless named):
- New: `src/rag_api/routers/retrieve.py`, `src/rag_api/retrievers/{__init__,fts}.py`, `src/rag_api/gate.py`, `src/rag_api/redact.py`, `tests/test_gate.py`, `tests/test_redact.py`, `tests/test_retrieve_api.py`, `tests/test_retrieve_integration.py`, repo-root `scripts/rag/query.sh`, this file.
- Edited: `main.py` (includes the router); `README.md` (section "Retrieval (Stage 3)", fixture prefix); `tests/test_ingest_integration.py` (`make_pdf(extra=None)` adds one line on page 2, so each fixture file has its own sha).
- No database, migration or TypeScript file.

Choices the card left open (veto-able):
1. `retrieve.py` and `fts.py` import `rag_api.postgrest` (not in the card's allowed list) for the shared R4.2 SQLSTATE reading. It imports only `httpx`, so the boundary holds.
2. A chunk that the second read (step 6) no longer returns fails step 9.1 as `UNAPPROVED_SOURCE`: the version stopped being visible between the two reads.
3. A database error before the gate decides (the index check, the search or the chunk read) gives 503 `DB_UNAVAILABLE`, 500 `DATABASE_ERROR`, or 403 `NOT_AUTHORISED` for `42501`, and writes no trace: there is no gate outcome to record.
4. The use-case refusal and the evaluation-mode refusal (403) run before any database call and write no trace, like the other HTTP errors.
5. `latency_by_stage`: `retrieve_ms` is the time spent in the three database reads; `gate_ms` is the rest, up to the trace call.
6. The verbatim check also fails when `character_start` or `character_end` is null.
7. `query.sh` exits 0 on an HTTP error and prints the `{"error":…}` body; it exits 1 only when `RAG_STAFF_JWT` or the query is missing.

Gates (2026-12-09):
- `uv run pytest -q` with the local-stack env: 570 passed (integration included). Without env, `-m "not integration"` (the CI command): 559 passed, 4 skipped.
- `test_retrieve_integration.py`: 4 of 4 (pass with a `pass` trace; organisation B passes on its private term and organisation A gets `CROSS_ORG_CANDIDATE`; a `body_admin` of organisation C gets `NO_ACTIVE_INDEX`; an unapproved ingested version gives `NO_ELIGIBLE_SOURCE`; each fail writes a trace and returns no results; `body_admin` refused evaluation mode). Teardown left 0 `B9S3D-` organisations, bodies, documents, staff, users and traces.
- Mutants on the unit tests: 11 of 11 killed (chunk outside the active set, cross-org check, superseded-only on zero candidates, offset check, approval in eligibility, lost row on the second read, trace failure swallowed, evaluation allowed for `body_admin`, 0-based ranks, unredacted trace query, confidence check).
- `pnpm exec tsc --noEmit` 0; `pnpm exec eslint .` 0 errors; unflagged `pnpm exec vitest run` exit 0, 2657 passed, 825 skipped. `next build` not run: no TypeScript changed.
- `credit_ledger` 1892 before and after.
- Backtest over real HTTP (uvicorn on :8100, local stack): register, approve, queue, worker, then `scripts/rag/query.sh "pelicandrum"` gave `pass` with the expected passage, page 2, hex sha; the trace row read back as `pass`, redacted query, one candidate. A bad use case gave 400 `INVALID_REQUEST`; a bad token 401 `AUTH_FAILED`. Teardown clean.

**Ruled 2026-12-09 (Ivan: "Yes, OR words"): the retriever now joins the words with ` or `.** `retrievers/fts.py` `or_query` keeps only word characters (quotes, minus and a literal `or` are dropped) and sends `a or b or c` to `rag_lexical_search`; `ts_rank_cd` ranks passages with more of the words higher. No migration. The trace keeps the query as typed. Tests: `tests/test_fts.py` (4), the mocked API test, and an integration assertion ("How many points for wombatquill?" passes). Gates after the change: pytest 574 passed (local stack), 563 passed and 4 skipped (CI command). Side effect for Ivan: more words match, so a staff user of any organisation is more likely to get `CROSS_ORG_CANDIDATE` when another organisation holds a private document with the same common words (the card's rule fails the whole query on any such candidate). S3-E should report how often this happens; if it is high, the rule needs a ruling. `ts_rank_cd` does not weight rare words above common ones, so a passage with one rare word can rank below a passage with two common words.

Original finding (from the backtest, now handled):
- **The lexical search ANDed every word.** `rag_lexical_search` (S3-A) uses `websearch_to_tsquery`, so a passage must hold every non-stop word. `"pelicandrum journal"` found nothing although each word is indexed, because no single passage holds both. A natural question ("How many points for journal reading?") will usually return zero candidates, which the card reports as `NO_ELIGIBLE_SOURCE`. S3-E's first numbers will show this as low recall. Options: (a) keep it and let S3-E measure it; (b) in `fts.py`, join the words with ` or ` (websearch syntax) so any word matches and `ts_rank_cd` orders them, no migration; (c) a migration that changes `rag_lexical_search`. Recommend (b) as a measured S3-E variant, decided on its numbers.

Reviews (separate agents, 2026-12-09; both ran, then the fixes below):
- User lens: 4 MAJOR, 6 MINOR. Fixed: the README now says to ask with keywords (with a failing and a passing example), that a misspelling gives the same `fail`, that `pass` is not an answer, how to get a token, that `query.sh` exits 1 on a connection error and 0 on an HTTP error, and the port 8000 versus 8100 difference; `query.sh` now prints "API not reachable … set RAG_API_URL" and exits 1. Not changed (existing S3-C handler behaviour, veto-able): `INVALID_REQUEST` does not name the field, and `GET /retrieve` returns FastAPI's `{"detail":…}` 405. Not changed (the finding above): natural-language questions fail because of the AND search.
- Dev lens: "ship", all low. Fixed: a NUL in the query is now 400 `INVALID_REQUEST` (it would have been a 500); the second read now also fails `UNAPPROVED_SOURCE` when a chunk is outside its version's active chunk set (a re-ingest between search and read); tests for a post-search gate fail writing a trace, and for a database error on the chunk read. Left as the card says (veto-able): the HKID pattern is case-sensitive and spaced phone numbers are not redacted, so a trace can keep such digits; one other organisation's private hit fails the whole query for any `eventar_staff` user, and `lexical_ranks` in evaluation mode lists that organisation's chunk ids.
