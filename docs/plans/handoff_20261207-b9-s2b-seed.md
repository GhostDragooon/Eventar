# Handoff 2026-12-07: B9 Stage 1 re-verified, card B9-S2-B (corpus and 24 seed cases)

Prior handoffs: `handoff_20261206-b9-real-form-test-overflow-fix.md`, `rag/B9-rulings-2-3-5.md`. Session task: a pasted "RAG foundation" prompt. Discovery showed Stage 1 already built, committed and on Seoul, so the approved plan was: re-verify Stage 1, fix two stale status lines, and do the one missing piece, card B9-S2-B, with Ivan's ruling "You download them". Hand-back: `rag/B9-S2-B.md`. Seed table: `rag-evaluation-cases-seed.md`.

## §0 Ivan's action list

**Decide (recommendation first)**
1. **Review the 24 cases.** Recommend: follow "How to review one case" at the top of `rag-evaluation-cases-seed.md`: open each `services/rag_api/evaluation/cases/development/dev-NNNN.json`; check the quote against the source page; set `"review_status": "approved"` (or `"rejected"`) and `"reviewer": "<your name>"`. Rejected cases are not scored. Nothing is approved now.
2. **DOCX family.** The only DOCX is the HKCP CME application form, not a rule document. Recommend: keep it as `body_rule_source` (the nearer of the two allowed families) and keep it in the corpus, because Stage 3 parses DOCX first.
3. **MCHK `declared_version`.** Proposed null (footer "2001", amendments "December 2018"). Recommend: null.
4. **`verify_audit_chain` times out locally.** 221,325 local `audit_events` rows; 4 of 756 RLS tests failed on statement timeout `57014` in run 2. Recommend: a separate card to raise the timeout for the verifier test or trim local fixture audit rows; not part of B9.
5. **Alternative gold passages** (dev-0002, dev-0005, dev-0012, dev-0015 have the answer in a second, unlisted source). Recommend: an "any of" rule in the metrics as its own ruling; cases unchanged meanwhile. Detail: `rag/B9-S2-B.md`, open question 2.
6. Still open from earlier: Stage 3 go, R3.9 defaults, "delete them" (267 test bodies), S2-D templates.

**Execute (only you), in order**
1. Confirm provenance: the five source URLs and hashes are in `rag/B9-S2-B.md`. The files sit in gitignored `scratch-demo/rag-corpus/`.
2. Push needs your go (commit is local only).

**Queued for Claude**
- After your case review: rerun `uv run python -m evaluation.runner --partition development --validate-only` and `check_quotes`.
- Stage 3 (ingestion, lexical index, `/retrieve`) on your go.

**Other sessions**
- A peer committed Round 3 UI (`52d425c`) during this session. The peer line "B9 real-form test" in `PROJECT_STATE.md` is still uncommitted and was left alone.

## What was done
1. **Stage 1 re-verified on the local stack.** 16 of 16 RAG migrations applied (`20261117*`, `20261126*`, `20261203*`); pytest 414 passed, 2 skipped; `tests/test_two_org_isolation.py` 1 passed; `has_table_privilege('service_role', t, 'insert')` = f on all 7 audited tables. `pnpm test:rls` twice: run 1 had 45 failures, nearly all statement or test timeouts under load (load average about 7); run 2 had 752 passed, 4 failed (`verify_audit_chain` statement timeout `57014` in `tests/audit/chain.test.ts` x2, `tests/audit/chain_timezone.test.ts`, `tests/rls/publish_event.rls.test.ts`). Both RAG RLS files passed in run 2. A first attempt without local env exports was refused by the suite's own guard (64 files, no rows written). `credit_ledger` 1883 to 1889, accepted residue, not deleted.
2. **Stale status lines fixed.** `docs/architecture/BLOCK-ARCHITECTURE.md` B9 row now says what is built and applied. Vault `02 — Decisions Log.md` Q53 gained a dated "Status update (2026-12-07)" line; the decision text is unchanged.
3. **B9-S2-B done** (hand-back `rag/B9-S2-B.md`):
   - Five official files downloaded on Ivan's ruling into gitignored `scratch-demo/rag-corpus/`: HKCP guidelines and operational guidelines (PDF), HKCP application form (DOCX), MCHK credit point guidelines (PDF), HKAM 2026-28 guidelines (PDF).
   - P6: every file 0.0 Chinese share, so 0 `zh_hant` cases and no D5.
   - Tools `evaluation/tools/build_manifest.py` and `check_quotes.py`; `corpus_manifest.json`; `corpus` dependency group (`pypdf`, `python-docx`).
   - 24 cases `dev-0001` to `dev-0024`, `dataset_version` `2026-12-v1`, all pending: 12 narrative, 4 table_lookup, 4 multi_section, 4 unanswerable.
   - Gates: `runner --validate-only` prints 24, exit 0; `check_quotes` 0 failures, exit 0; probes prove both failure paths exit 1; pages recomputed 23 of 23.
4. **Reviews.** Dev lens: 0 BLOCKER, 1 MAJOR, 3 MINOR, 4 NIT. User lens: 0 BLOCKER, 4 MAJOR, 7 MINOR. All fixed except the alternative-passage ruling and section numbers (listed above). Backtest: both tools rerun cold after the fixes, exit 0; manifest rerun byte-identical; pytest 414 passed.

## What was not done
- No Stage 3 work, no embedding, no UI, no change to any migration or to `src/rag_api/`.
- No Next.js consumer, no generation, nothing on the credit path, no embedding index created.
- Not pushed.
- `accrediting_bodies` local drift (607 rows, 582 fixture-prefixed) reported, not cleaned.

## Files
- Committed by this session: `docs/architecture/BLOCK-ARCHITECTURE.md`; `services/rag_api/pyproject.toml`, `uv.lock`; `services/rag_api/evaluation/tools/{__init__,build_manifest,check_quotes}.py`; `services/rag_api/evaluation/corpus_manifest.json`; `services/rag_api/evaluation/cases/development/dev-00{01..24}.json`; `docs/plans/rag-evaluation-cases-seed.md`; `docs/plans/rag/B9-S2-B.md`; this file; one new line in `docs/plans/PROJECT_STATE.md`.
- Not committed: harness folders `services/rag_api/evaluation/cases/development/.claude/` and `services/rag_api/.claude/`; peers' files.
- Case generator (scratch, not in the repo): `/private/tmp/claude-501/s/241662214393/scratchpad/gen/make_cases.py`.

Graph notes: repo graph rebuilt by `graphify update .` at `382c821` (12641 to 12686 nodes, 13768 to 13849 edges, INFERRED 225 to 244; `Built from commit` matches). Vault graph: new note merged with `merge-vault-note.py` (targets `02___decisions_log`, `20_roadmap_b9_real_form_test_2026_12_06`), then `graphify cluster-only .`: 929 to 930 nodes, 1609 to 1611 edges, INFERRED 144 unchanged, 72 communities; curated graph backed up to `graphify-out/2026-12-07/` in the vault. `graphify-out/` in the repo is not committed (peer-managed).

Closing: repo graph done (2026-12-07) · vault note done (/Users/ivan/Desktop/Eventar/20 — Roadmap/B9 S2-B — Corpus and Seed Cases (2026-12-07).md) · vault graph done (2026-12-07)
