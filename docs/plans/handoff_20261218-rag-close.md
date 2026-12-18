# Handoff 2026-12-18: B9 RAG close (branch `rag-build`)

## §0 Ivan's action list

**Decide**
1. Merge `rag-build` into main? Nothing is merged. Recommendation: yes, after you read the migration list below (6 new migrations since the last push).
2. The parked UI (`ui-wip`, `59eda799`, local only): approve the frames or ask for changes. Recommendation: approve the wizard section and details panel; the edit screen after publish is a separate item (known limit 6).

**Execute**
1. Pilot: give Claude one single-day event and its dossier (see "What the pilot needs").
2. Word: open a filled DOCX in Word and look at the Hybrid box. Claude did not check Word.
3. Nothing from this handoff needs a production change. Migrations are applied to the local stack only.

**Queued for Claude**
- G4-1 to G4-14 (list below). Any fix to G4-1, G4-3, G4-4, G4-5 or G4-12 is a new configuration and needs a new holdout.
- Wizard path evidence rerun when `ui-wip` is approved and merged.

**Other sessions**
- `services/rag_api/src/rag_api/routers/documents.py` has an uncommitted import reformat that is not mine. It is not in any commit here.
- Local stack is stopped at the end of this handoff.

## Result

**Frozen configuration (Gate 2, commit `f3062963`, config hash `3b8b25d655278ebc6e529fb6d3802e8699371734468e1bb691c7f184448de70c`):** arctic dense + word search by RRF, MiniLM reranker over the fused top 20, scope check, query-key span check, reranker minimum 2.85. Chunker `hier-v2+hk-regulator-v1`, parser `pdf-pypdf-v3`, gate `gate-v1-scope-span`.

**Gate 2 holdout (60 cases, run once):** R@5 0.980, MRR@10 0.922. Unanswerable false passes **0/9**, which proves little: the upper bound is 0.283 (tune had 2/17, bound 0.326). Answerable coverage 40/51 = 0.784 against a 0.85 target, **missed**. The holdout is spent; any new configuration needs new holdout cases.

**Gate 3 configuration (hashes, not content):**
- Contract `hkcp_cme_application_v1.json` `9a7e8d2d…c55c57`; cellmap `548d4232…37bc9a`; manifest `a9cfd4a4…4362f`.
- Form (private, untracked) `f7ab8dc2…503200`, equal to the manifest's `form_sha256`.
- Rules `hkcp-2026-2028-v1` `dc8f7288…760d6`; `hkam-2026-28-v1` `9c42a6e8…ef0822`.
- Mapping `event_record_v1_to_hkcp_cme_application_v1` `7b81c509…847d83`.

**Gate 3 results (handoff 2026-12-17, tightened later):** `make e2e-hkcp` 10 checks true; 17 values right, 1 placement defect (G4-8), the rest to review. **Word was not checked.** The render check used LibreOffice 26.8.3.1 only, and the Hybrid glyph is unverified in Word.

**Event-to-form path (this phase):** event fields, audited writers, mapper with lineage, immutable organisation-scoped snapshots (service-role writer only), byte-identical regeneration, drift naming changed fields. Christmas event entered through the wizard and generated: 20 right, 0 wrong, verified, complete, DOCX byte-identical to the frozen-record DOCX. Holdout two-day event built through the RPCs: 25 right, 0 wrong, E01 blank, verified, incomplete. **The wizard evidence depends on the parked UI** (`ui-wip`): without it `rag-build` has no wizard inputs or details panel, so that path cannot be reproduced from this branch alone.

**The five integration tests:** `test_embed_integration` (3) and `test_hybrid_integration` (2) were **not pre-existing environmental failures**. They were hidden by the Gate 2 deselect list (Gate 2 reported "874 passed, 7 skipped, 5 deselected"). Cause: hier-v2 changed the chunk version and migration `20261217010000` moved only the two shortlisted indexes; the mock index stayed on hier-v1, so `embed build` counted 0 expected chunks and the hybrid override found no vector ranks. They pass on clean `main` (still hier-v1). Fixed in `97545b3a` (test-only: the fixtures set the mock to the current chunker and restore it; assertions unchanged). Each of the five fails against a mutant of the code it guards. The hybrid override then found vector ranks, so there is no product bug.

## Checks run
- Suite: `pytest tests`: **981 passed, 3 xfailed, 0 failed**, no deselects. Ruff clean on changed files.
- Skipped on purpose (Ivan, 2026-12-18): vitest and `test:rls` on the parked UI. Last full runs, with the UI present: vitest 2733 passed; `test:rls` 70 files 829 passed, plus 3 transient failures that passed on rerun and one test updated for the post-publish rule. `next build` passed in a normal checkout of `main` and of this branch with the UI.
- ponytail-review ran: net 0 lines possible on the test commit (one helper pair, both used by two files). Earlier commits this phase: net -1 line.
- Reviews this phase (separate dev and user agents): dev review found a forge path on the snapshot RPC (now service-role only), unverified forms stored, drift typing, 409 mapping; fixed. My backtest found lineage saying "no audit record" for organisers (audit_events is staff-read only); fixed with a test.
- Pre-push: `test_public_repo.py` and a regex secret scan over the added lines of every pushed commit (see the report).

## Commits since the last push (`fed22e3a`)
`8b8e78e8` submission fields · `8beae6e2` mapper and Hypothesis invariants · `e1278a27` event save audit · `c88ba0cd` submission in save RPCs · `1c953e3e` helper gate · `cf75b2a6` snapshot table · `1d790c06` snapshot service · `831b2c99` lineage audit read · `3ddd1263` post-publish details · `97545b3a` test fixtures. Then `1d96f219` (this handoff) and `31a8546f` (graph refresh), pushed 2026-12-18 as `origin/rag-build`; `d0cbcdef` (leak test, below) pushed after Ivan's go. The local tag `rag-closed-2026-12-18` is at `31a8546f`, not pushed.

## Known limits (one line each)
1. A midnight-crossing agenda block is refused (HH:MM cannot express 24:00); the organiser splits the block.
2. The wizard cannot enter a two-day event (blocks carry a time of day, no day selector); multi-day is outside the MVP.
3. Word not checked; the Hybrid glyph is unverified in Word.
4. The Gate 2 holdout cannot show zero false passes (0/9, bound 28%) and missed coverage (0.784 against 0.85).
5. The 3B extraction model is fragile: one unrelated deleted line moved fields to review (G4-14).
6. The edit page is read-only after publish, although the writer now accepts published events; there is no screen to fix details then.
7. The 409 snapshot message gives no next step and the objectives input shows no "N of 10" count.
8. Vitest and `test:rls` were not run on the parked UI.
9. The mock-index fixture has no lock: two overlapping runs on one database can restore each other's value.

## G4 backlog (one line each)
- G4-1 Coverage 0.784 on holdout: abstentions on tables, form labels and an identifier.
- G4-2 False-pass zero is not demonstrated; needs more unanswerable cases.
- G4-3 Scope check ceiling: one-word body names pass; three bodies configured.
- G4-4 Scope and key defects: year inside the cycle, overseas bodies, substring alias, decimal as key, no confidence check without a minimum, silent drop of a candidate.
- G4-5 No response field says which name or year caused OUT_OF_SCOPE or KEY_NOT_IN_SPAN.
- G4-6 `trace` accepts rule-derived values (hours, cap) as given; recompute them.
- G4-7 Move the contract and form to versioned paths with hashes in a manifest (the manifest now exists; the form stays private).
- G4-8 Contact name placement: F02 holds the title with the name.
- G4-9 `passed: true` while required fields are blank; add a blank count and a reason glossary.
- G4-10 E2E takes 4.5 to 10.5 minutes with no progress line and no timeout on the model call.
- G4-11 Console prints no output paths; raw tracebacks on a missing file; README gaps.
- G4-12 Scope check rejects ordinary queries with a leading verb or "and" between bodies; it fails closed.
- G4-13 Small: NaN reranker minimum passes the guard, evidence `page: 0`, `text_lines` label guard, whitespace readback, stale outputs after a failed render.
- G4-14 Extraction fragility (limit 5).

## What the pilot needs from Ivan
One single-day event, with its dossier: the event details (title, date and times, venue, organiser, agenda with speakers, contact, submitter, delivery mode, objectives, attachments answer) and the source documents. Single-day only: the wizard has no day selector (limit 2). Place the dossier under `services/rag_api/dossiers-private/<event>/` (git-ignored) and say which accrediting body. Claude runs it through the snapshot path and scores it against what you confirm.

## Addendum: leak scan of the pushed graph output and handoff (2026-12-18)
- Scanned every tracked `graphify-out/` file (2,412) and the handoff at `31a8546f` against the text of the 4 accreditor PDFs, the HKCP form and the Christmas and holdout dossiers.
- Sample of 20 distinctive 8-word phrases (12 corpus, 4 Christmas, 4 holdout): **0 hits**. Full sweep of all 13,397 private 8-word sequences: **0 matches**. `FROZEN-CODE.txt` is excluded: it lists our own code paths and hashes, and its only matches were those path strings in `graphify-out/manifest.json`.
- New test `test_no_tracked_graph_or_handoff_repeats_eight_words_of_a_private_source` in `services/rag_api/tests/test_public_repo.py` (`d0cbcdef`). It runs only where the private sources exist; CI skips it. Mutation: 12 corpus words planted in `GRAPH_REPORT.md` make it fail.
- Open: `services/rag_api/tests/data/hkcp_test_dossier_source.txt` is tracked and passes the path rule. Ivan to confirm it is invented text.

Closing: repo graph done (2026-12-18) · vault note done (/Users/ivan/Desktop/Eventar/20 — Roadmap/B9 RAG Close — Event Snapshots and Test Debt (2026-12-18).md) · vault graph done (2026-12-18)
