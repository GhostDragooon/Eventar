# B9-S3-E corpus ingestion, live evaluation, case loader

STATUS: DONE (2026-12-09). Built, reviewed by two separate agents, backtested on the local stack. Committed locally, NOT pushed.

Changed (all in `services/rag_api/`): new `evaluation/tools/ingest_corpus.py`, `evaluation/tools/load_cases.py`, `tests/test_live_pipeline.py`; edited `evaluation/pipelines.py` (`LivePipeline`, `private_versions`), `evaluation/runner.py` (`--pipeline live`, `run_live`, `per_stratum`, `gate_reason_codes`), `evaluation/schema.py` (two defaulted fields), `tests/test_runner.py` (expected keys), `tests/test_retrieve_integration.py` (OR assertion made corpus-independent; pre-check proof), `README.md` (new section). No migration, no TypeScript.

## First numbers (development partition, 24 cases: 20 answerable, 4 unanswerable; OR search; gate `gate-v0-uncalibrated`)

Run: `PYTHONPATH=src uv run python -m evaluation.runner --partition development --pipeline live`, exit 0. `pipeline_versions`: `pipeline live`, `parser_policy pdf-pypdf-v1`, `chunker hier-v1+hk-regulator-v1`, `retriever fts-v1`, `gate gate-v0-uncalibrated`.

| Metric | k=5 | k=10 | k=20 |
|---|---|---|---|
| `document_recall_at_k` | 0.950 | 0.950 | 0.950 |
| `passage_recall_at_k` | 0.750 | 0.775 | 0.900 |
| `passage_precision_at_k` | 0.170 | 0.090 | 0.0525 |
| `reciprocal_rank` | 0.564 | 0.569 | 0.575 |

Other metrics: `source_location_present` 1.0 and `citation_exact_match` 1.0 (blocking, met: 24 passes, every result had a page and a matching hash). `abstention_specificity` 1.0. `abstention_sensitivity` 0.0. `false_pass_rate` 0.208 (5 of 24).
`per_stratum` (passage recall at k=5): `narrative` 0.833 (12 cases), `table_lookup` 0.75 (4), `multi_section` 0.5 (4), `unanswerable` null (4).
Gate failures: none. Every one of 24 queries passed the gate, so no `gate_reason_codes` were recorded.
Cases with passage recall at k=10 below 1: dev-0001 0.0, dev-0012 0.0, dev-0014 0.0, dev-0017 0.5, dev-0019 0.5, dev-0020 0.5. dev-0001 and dev-0014 have the passage at rank 11 to 20 (recall at 20 is 0.9). `unresolved` lines: `dev-0012` (its source is the DOCX, not ingested until Stage 5; the card expects this case to fail, and it does: recall 0, and the gate passed it, a false pass) and `dev-0017` (one of two quotes, see finding 2).
Count the card asks for: answerable cases whose expected chunk the lexical query does not match: **0 of 20** with OR (all 22 resolvable expected passages sit inside the 100 candidates; the median candidate list is 100, so OR matches almost everything and recall is a ranking problem). Two passages have no child chunk at all (finding 2).

Comparison, same cases, throwaway prototype (the S3-D AND search on port 8101, since removed, not committed):

| | OR (now) | AND (S3-D) |
|---|---|---|
| passage recall at 5 / 10 / 20 | 0.75 / 0.775 / 0.90 | 0.05 / 0.05 / 0.05 |
| document recall at 10 | 0.95 | 0.10 |
| abstention sensitivity / specificity | 0.0 / 1.0 | 1.0 / 0.15 |
| false pass rate | 0.208 | 0.083 |
| answerable cases with no expected chunk among the candidates | 0 of 20 | 17 of 20 |
| gate failures (all `NO_ELIGIBLE_SOURCE`) | 0 | 21 of 24 |

## Findings for Ivan (measured; none changed here)

1. **With OR the gate never abstains.** All 4 unanswerable cases pass (`abstention_sensitivity` 0.0), and dev-0012 passes with unrelated passages. The gate fails only for `rank = 0` (LOW_CONFIDENCE) and OR gives almost every query a rank above 0. The thresholds are uncalibrated by design (Stage 6); this is the number that calibration has to move. Do not read a `pass` as an answer.
2. **Heading text is not searchable.** The chunker puts a section's heading element in the parent chunk only; the lexical search reads child chunks only. In the HKCP guidelines "6.1 The minimum CME/CPD requirement is 90 Points in each three-year" is parsed as a heading, so its child chunk starts at "Cycle. 6.2 ...". Measured: 50 of 54 parents in the 4 indexed PDFs have children that start after the parent starts (1,735 characters in all are in no child). dev-0017's quote 1 is the example. A chunker or search change (index parents too, or put heading text in the first child) is a Stage 4 / S3-B follow-up for your ruling.
3. **Ranking, not matching, limits recall.** `ts_rank_cd` puts the answer in the top 10 for 0.775 of passages and the top 20 for 0.90. Stage 4 (hybrid) has a measured baseline to beat.
4. **"unversioned" defeats gate step 7.** The card sends `unversioned` for a file with no version (MCHK). Step 7 fails only on a blank label, and the documents route refuses a blank one, so step 7 can never fail. Rule: treat `unversioned` as unmet in step 7, or accept and record it. Not changed.
5. **The 9 `B9S1A Org x/y/z` organisations in the local database are old S1-A leftovers** (2026-11-21 and 2026-12-07). Not mine, not touched. They hold no documents, so the pre-check passes.

## Veto-able choices

1. `ingest_corpus` also checks each file's SHA-256 against the manifest and exits 1 on a mismatch, a missing file or an unapproved manifest row (the card lists only job failures).
2. It is safe to run twice: a version already approved is not approved again (the second run made no new documents, versions, approvals or jobs: 4, 4, 4, 4 before and after) and a finished job is read, not rerun.
3. `load_cases` reads versions that pass the eligibility test, matches quotes only in child chunks, and sends `limit 10000` for chunks. Cases whose source is not indexed stay `chunk_ids: []`.
4. `run_live` stops at the first failed call (HTTP error or API down) and writes no report, instead of scoring a partial run.
5. `per_stratum` and `gate_reason_codes` are also filled for the stub pipeline (same builder).
6. The integration test for OR now asks `wombatquill qzxvbnmkl?` (a made-up second word). The first draft used common words; the real corpus now in the database also matches common words, so it failed. The AND-versus-OR mutant is still killed.
7. The pre-check treats any indexed `organisation_private` `body_rule_source` version as blocking, whatever its review status, because gate step 5 (`CROSS_ORG_CANDIDATE`) does the same.

## Gates [X]

| Gate | Result |
|---|---|
| `uv run pytest -q`, local stack | 604 passed |
| `uv run pytest -q -m "not integration"`, no database env | 593 passed, 4 skipped |
| New tests | `tests/test_live_pipeline.py` 30 (mocked HTTP: mapping, mismatched stored text, fail response, versions filter, HTTP, network and malformed-answer errors, no token, `--traces` with live, private document at the start and mid-run, report fields, per-stratum k, loader rows and the 1000-row cap, corpus tool lines, worker failure, wait between rounds) plus one integration assertion for `private_versions` |
| Mutants | 24 of 24 killed (the scope-filter mutant only by the integration run) over request mode, stored-match mapping, `None` filter, first-run versions, status check, pre-check, token check, mid-run private hit, `--traces` guard, malformed answer, reason codes, stratum k, report versions, quote match, version list, approval skip, sha check, failure exit, worker exit code, row cap (two places), last-round wait |
| Real run, twice (before and after the review fixes) | `ingest_corpus` 4 indexed (55, 30, 29, 7 child chunks) and the DOCX skipped, exit 0; `load_cases` 24 loaded, 2 unresolved; runner exit 0; the second report equals the first (metrics, strata, versions). Wrong turns tried: bogus token and API on a dead port each give one clear line |
| Fixture teardown | `B9S3E` organisation, staff row, auth user and 24+24 traces deleted; 0 left; `credit_ledger` 1,892 unchanged |
| `tsc`, `eslint`, `vitest`, `next build` | not run: no TypeScript changed |

## Reviews (two separate agents)

- Dev lens: SHIP, no blocker. Fixed: a private document appearing mid-run now invalidates the run (CROSS_ORG_CANDIDATE) instead of scoring as ordinary failures; the 1000-row PostgREST cap is refused, not trusted (it would have cut chunk counts and quote matches silently); one source with two eligible versions keeps both ids; no 70 s wait after the last round; a worker that cannot reach the database stops the file; a malformed API answer names the case; `--traces` with `--pipeline live` is refused; the docstring names the Supabase variables. Not fixed: if another worker holds a job's lease, each `--once` call finds no job and the file ends `processing` (visible, exit 1); the `httpx` client of `LivePipeline` is not closed (process ends).
- User lens: found the README had no evaluation section (the README section now exists), the pre-check hid its reason, `ingest_corpus` ignored `--help` and showed raw tracebacks on the common wrong turns, the API-down message did not name the URL (port 8000 versus 8100), `unresolved` gave no reason, and the plan's report-key list was stale. All fixed. Not fixed: `--validate-only` prints a bare count (documented in the README), and the report prints only its path.

## Left in the local database

- The 4 corpus documents (the Stage 3 baseline): `HKAM_CME_CPD_Guidelines_2026-28.pdf` (HKAM, `2026-28`, 55 child chunks), `HKCP_CME_Operational_guidelines_2026-2028.pdf` (HKCP, `2026-2028`, 30), `HKCP_Guidelines_on_CME_CPD_2026-2028.pdf` (HKCP, `2026-2028`, 29), `MCHK_Guidelines_on_Credit_Point_System.pdf` (MCHK, `unversioned`, 7). Each has one approval row, one job and an audit event. Files are in `scratch-demo/rag-store/`.
- 24 rows in `evaluation_cases` (`dataset_version` 2026-12-v1).
- The DOCX form is not ingested.

Executor: Claude Sonnet 5.5, Claude Code
