# B9 RAG: issues register and benchmark record

Started 2026-12-11. The current repo and the Seoul project are a test environment, kept intact as a benchmark of what works and what does not. Production will be a separate new patch built beside it.

Clause references only; no corpus quotes. "Local" is the local stack (127.0.0.1:54322). Nothing here changes Seoul.

## 1. Issues

| # | Issue | Found | Cause | Fix | Evidence | Status |
|---|---|---|---|---|---|---|
| I-1 | dev-0012's passage is in no chunk | Stage 4 recall ceiling (B9-S4-D §2 "Where dev-0012 and dev-0017 lose their passages") | Its source is the DOCX application form; `ingest_corpus.py` skips every DOCX until Stage 5 | Stage 5 item 8: DOCX ingest | Ceiling 18.5/20 for every pipeline at k = 100; gate false pass on dev-0012 | Open (item 8) |
| I-2 | dev-0017 loses one of two passages | Same section | HKCP Guidelines clause 6.1 wrapped after its first line; the parser made it a heading and its last word a separate paragraph | `wrapped_clause_verb` rule (commit `23910692`) | Parser test on the 6.1 shape; corpus coverage test | Fixed in code; not re-ingested |
| I-3 | 12 coverage losses | Coverage check `QC_COVERAGE_GAP` (commit `23910692`, 12 strict xfails) | HKCP Operational p8 points-table cells split from their labels (5 counted); HKCP Guidelines 8.x exclusions parsed as bodyless headings (7) | Rule B makes the 8.x run list items; the p8 cells go to the known gap register (10 cells: 5 gaps, 5 unusable) | `test_rule_b_puts_the_exclusions_in_the_8_exclusions_chunk`; register tests; 4 corpus PDFs have no gap | Fixed / registered (commit `856493e8`); register expires at Stage 5 sign-off |
| I-4 | Truncated section paths | Path prototype (B9-S4-D, Stage 5 item 7) | A numbered line that wraps (ends on a function word or hyphen) became a heading, so the path held half a clause | Path fix: `wrapped_trailing_word` (commit `856493e8`) | Truncated-path chunks 11 → 0; emulated lexical recall 18/24 → 19/24 (dev-0014), §2 | Fixed in code; not re-ingested |
| I-5 | HKCP Guidelines p1, clause 3.2 is a heading | Path flags (`long`) | An 11-word sentence-case clause wrapped; the next line starts with a capital | `wrapped_long_line` (uncommitted, see §3) | 1 corpus hit; positive and negative parser tests | Fix ready, not committed |
| I-6 | HKAM p5, 6.14 heading truncated | Path flags (`long`) | A two-line title-case heading; its second line merged into the body | None. A rule that unwraps it puts its body in 6.13's chunk | Prototype: 6.14 body lands in 6.13's chunk | Known issue; keeps its `long` flag |
| I-7 | HKAM p12 tier 1 points cell split from its row | Excused-heading review | The cell parses as a heading; a range rule would put it in tier 2's chunk | Register entry, excused but unusable | Prototype: cell joins tier 2's chunk | Registered; expires at the plan line 722 ruling; counts as a miss |
| I-8 | HKAM p12 tier 3 row has lost its tier number | Table check | Extraction order in the current extractor | None (plan line 722) | Element text of the table paragraph | Known defect; expires at the 722 ruling; counts as a miss |
| I-9 | HKAM Appendix II, 3.2 heading merged into the table paragraph | Table check | Same | None (plan line 722) | Element text of the table paragraph | Known defect; expires at the 722 ruling; counts as a miss |
| I-10 | Appendix I and II titles fused with what follows | Excused-heading review | Title, first heading and first clause parse as one paragraph | None yet | Element text | Open, not ruled |
| I-11 | CI gap | Review of commit B and the P6 test | `rag-api.yml` runs `-m "not integration"` with the default group only: integration tests and the real-tokenizer test skip | Proposed second CI job (B9-S4-D, CI section) | Workflow file; skip reasons | Open |
| I-12 | Seoul migrations applied without Ivan's own words | Ivan, 2026-12-11 | The go came from a button label Claude wrote ("Push + migrate all 9") | Memory rule: no production change without Ivan's explicit words, quoted; no one-click production buttons | 9 migrations `20261211100000`…`20261212040000` on Seoul; 6 index rows draft, 0 assignments, 0 documents | Applied; process fixed; Seoul is now part of the benchmark |
| I-13 | History rewrite | Before commit A (2026-12-11) | Local paths in a pushed peer handoff (`4ce5d36d`) were redacted by rewriting history | Rewrite done once; rule since: never amend or rewrite history | Full suite on `ad948c33` after the rewrite: 788 passed, 3 skipped | Closed; details in that session's transcript, not re-verified here |
| I-14 | Corpus text in pushed code and tests | Content scan, 2026-12-11 | Synthetic fixtures copied real clause shapes | Scrubbed in `856493e8` for HKCP Operational p5 clause 6 only | §5 scan | Open for the other hits (§5); not edited |
| I-15 | dev-0019 passage 1 moved from rank 8 to 9 | Emulator validation | `23910692` made HKCP Guidelines 5.6 a paragraph, so the 5.5 chunk gained clause 5.6's text (47 → 83 words); its score rose 0.4118 → 0.5000 and it moved from rank 24 to 4, above the passage chunk (0.4737, tied at ranks 6 to 11) | None needed: it stays inside the top 10 | §2 ranks | Recorded |
| I-16 | First emulator runs used placeholder chunk metadata | Live tie check, 2026-12-12 | `source_title`, body, declared version came from placeholders, so `text_for_embedding` and every score differed from live | Emulator now takes each document's live metadata | Scores and tie ranges equal live on the original set | Fixed; the 17/24, 15.0/20 and rank 10 → 11 figures of 2026-12-11 were artefacts and are corrected in §2 |
| I-17 | pypdfium2 described as installed | Ivan, 2026-12-12 | It is declared only in the optional `forms-tools` group and is not in the repo venv | Corrected here | `uv pip show` finds nothing; uv.lock pins 5.15.2 | Closed |

## 2. Results store

Every result carries its chunk set, parser version, model commit, index and method. Lexical runs use no model and no index (Postgres full-text, `rag_lexical_search`, query built by `or_query`).

| Date | Result (k = 10) | Found / expected | Tie bounds | Case mean | Chunk set | Parser | Code commit | Index | Method |
|---|---|---|---|---|---|---|---|---|---|
| 2026-12-11 | Lexical passage recall | 18/24 | — | 15.5/20 | Local active sets, 121 children, `hier-v1+hk-regulator-v1` | `pdf-pypdf-v1` | `c630f7df` | none | Live SQL function |
| 2026-12-12 | Same | 18/24 | 17–19 | 15.5/20 | Re-parsed, 121 children | `pdf-pypdf-v1` | `c630f7df` | none | Emulated, live metadata |
| 2026-12-12 | Same | 18/24 | 17–19 | 15.5/20 | Re-parsed, 121 children | heading fix | `23910692` | none | Emulated, live metadata |
| 2026-12-12 | Same | 19/24 | 18–19 | 16.5/20 | Re-parsed, 120 children | `pdf-pypdf-v2` | `856493e8` | none | Emulated, live metadata |
| 2026-12-12 | Same | 19/24 | 18–20 | 16.5/20 | Re-parsed, 119 children | v2 + `wrapped_long_line` | follow-up tree | none | Emulated, live metadata |

Tie bounds: found count if every tie at the k = 10 cut-off broke against, or for, the expected passage. Live breaks ties by chunk UUID, the emulator by row number, so only the bounds carry over.

With each document's live metadata, the emulator reproduces the live scores and tie ranges exactly on the `c630f7df` set; the order inside a tie differs (emulated 12, 8, 17; live 15, 10, 14).

Ranks (emulated order, [tie range], score):

| Case, passage | `c630f7df` (121) | Live on that set | `23910692` (121) | `856493e8` (120) |
|---|---|---|---|---|
| dev-0014 p1 | 12 [9–21] 0.3333 | 15 | 13 [10–20] 0.3333 | 7 [3–9] 0.4118 |
| dev-0019 p1 | 8 [5–11] 0.4737 | 10 | 9 [6–11] 0.4737 | 9 [6–11] 0.4737 |
| dev-0019 p2 | 17 [12–17] 0.4444 | 14 | 17 [12–17] 0.4444 | 18 [12–18] 0.4444 |

Earlier dense results (bge-m3, Qwen, Arctic, e5, Harrier) are in B9-S4-D with their model ids; their index commits are listed there.

## 3. Needed cases for the frozen set

Each counts as a miss in end-to-end recall until fixed; add each to the Stage 6 frozen set:
- HKAM p12 table, tier 1 points value (I-7). Expires at the 722 ruling.
- HKAM p12 table, tier 3 row (I-8). Expires at the 722 ruling.
- HKAM Appendix II, 3.2 declaration clause (I-9). Expires at the 722 ruling.
- HKCP Operational p8 points table, one case per cell class (I-3). Expires at Stage 5 sign-off.
- HKAM p5, 6.14 (I-6), to show the truncated heading does not hide its body.

## 4. Deferred, recorded, not applied

- Ruff: 91 pre-existing findings across the 96 tracked Python files (20 F811 are false positives in `test_retrieve_hybrid.py`).
- Ponytail: −4 lines in `parsers/pdf.py` (compute the wrap reason once inside the heading branch).

## 5. Content scan of pushed history (`c630f7df`, `23910692`)

543 added lines. No credentials, local paths, emails or pricing. Corpus text found (not edited):
- `23910692 parsers/pdf.py:65`: comment quoting HKCP Guidelines clause 6.1 (still at HEAD).
- `23910692 tests/test_chunker.py:239`: HKCP Guidelines clause 6.1 sentence (still at HEAD, line 280).
- `23910692 tests/test_chunker.py:245–249`: the 5 HKCP Operational p8 cell labels and the HKCP Guidelines 8.x labels (removed at `856493e8` except one 8.x pair used as a fixture).
- `23910692 tests/test_parser_pdf.py:111, 113, 118`: HKCP Guidelines 6.1, 6.2 and the section 8 lead sentence (still at HEAD).
The HKCP Operational p5 clause 6 text is not in pushed history; it was only in `856493e8`'s draft and was scrubbed before that commit.

## 6. Proposals (not built)

### 6.1 Plan line 722: table extraction (compared 2026-12-12, throwaway env outside the repo)
Env: `uv pip compile --generate-hashes`, installed with `--require-hashes`; 114 packages. Licences from each package's metadata: pdfplumber 0.11.11 MIT; pdfminer.six 20260107 MIT; pypdfium2 5.15.2 BSD-3-Clause and Apache-2.0; docling 2.158.0, docling-core 2.110.0, docling-parse 7.29.1, docling-ibm-models 4.0.5 MIT; torch 2.15.0 Apache-2.0 and others; pypdf 7.2.0 BSD-3-Clause. Docling downloads model weights at run time into the user's Hugging Face cache: docling-layout-heron (model card: apache-2.0) and docling-models (cdla-permissive-2.0). Its OCR model download failed; both pages are born-digital, so no OCR was needed. pypdfium2 resolves to 5.15.2, the version uv.lock pins: no conflict.

| Table | Measure | Current (pypdf) | pdfplumber, lines | Docling |
|---|---|---|---|---|
| HKCP Operational p8 | points cells in a row with their row and column labels | 0/10 (split off as headings) | 10/10 in the right column, but B1–B2 and C1–C3 share one row each, values stacked in one cell | 10/10, one row per activity |
| HKAM p12 | tier rows with number, type, description and points together | 1/3 | 3/3 | 3/3 |
| HKAM p12 | next heading (3.2) kept out of the table | no | yes | yes, as a section header |

pdfplumber's text strategy gave 38×13 and 53×10 grids that split prose into cells: not usable. Docling is the only one that separates every p8 activity row; it costs torch and model weights.

### 6.2 Held-out parser check
Every parser rule was derived from all four corpus PDFs, so no PDF is held out. The DOCX goes through a different reader. Proposal: before Stage 5 sign-off, take 3 to 5 regulator PDFs the rules never saw (other Hong Kong colleges' CME/CPD guidelines). Parse them with v2, without ingest. Report, per rule, every reclassified element with its reason code, every path flag and every coverage gap. Ivan rules on each hit.

### 6.3 Pass criteria for the benchmark
1. The Stage 6 rerun under Q57 rule 10 passes on the frozen set.
2. The held-out parser check (6.2) shows no wrong reclassification, or each one is ruled.
3. The table decision (6.1) is made at plan line 722.
4. The coverage check passes on every ingested file, and the register is empty or ruled.
5. The gate is calibrated (false pass rate measured on the frozen set).

### 6.4 Production patch plan
- Reuses: the schema migrations as a reviewed set, the parser and chunker at the version that passes 6.3, the evaluation harness and cases, the RLS and grant guards.
- Rebuilds: a fresh Supabase project from the full schema baseline (every migration replayed from zero, the replay-from-zero check of `d60b596`), not only the index migration; with no index rows for unchosen models and one index migration for the chosen model only; ingest from zero; embeddings built on the production worker. Reason: Seoul holds 6 draft index rows and migrations applied without an explicit go, so it is kept as the benchmark, not promoted.
- Seoul: untouched. Its migrations stay as applied; it is not the base of production.
- Every step needs Ivan's explicit words before any push, migration or deploy.
