# Handoff 2026-12-12: B9 Stage 5 item 7 parser rules, DOCX parser, frozen-set drafts

Session task: B9 RAG Stage 5 on `services/rag_api`, from the Stage 4 bake-off close (`ad948c33`) to the frozen-set drafts. Goal stated by Ivan on 2026-12-12: "choose the embedding model and the table extractor." Detail and numbers: `docs/plans/rag/B9-ISSUES.md` (issues, results store, proposals) and `docs/plans/rag/B9-S4-D.md` (bake-off, Stage 5 notes). No new vault-only facts.

Context Ivan set on 2026-12-11/12: "The current repo and Seoul are a test environment. They stay intact as a benchmark of what works and what does not. Production will be a separate new patch built beside it."

## §0 Ivan's action list

**STATUS (2026-12-12):** 3 commits ahead of `origin/main`, NOT pushed: `856493e8`, `f3e68189`, `5cd68f6d`. Local annotated tag `rag-benchmark-2026-12-12` on `5cd68f6d`, NOT pushed. Two untracked files: `services/rag_api/src/rag_api/parsers/docx.py` and `services/rag_api/tests/test_parser_docx.py` (not committed, not wired into ingest). Seoul untouched this session. Nothing deployed.

**Decide (recommendation first)**
1. **Table extractor: pdfplumber (recommended).** 1.1 s and 113 MB against Docling's 25.1 s and 1.26 GB on the 2 table PDFs. pdfplumber stacks grouped rows of the HKCP Operational p8 table into one cell; Docling separates all 10 cells. Pick Docling only if p8-style tables are common in the unseen documents. This is plan line 722 work, which is held.
2. **Release Stage 7** when ready. Step 4 (rerun Harrier, Qwen and e5 with the reranker) is parked: no reranker exists (`routers/retrieve.py` sends `"reranker": None`). Your ruling on 2026-12-12: "Wait for Stage 7".
3. **Frozen set edge cases are yours:** unanswerable, superseded, zh_hant, multi_section (floor 20 each), plus the B9-ISSUES §3 parser cases (HKAM p12 tier 1 and tier 3, HKAM Appendix II 3.2, HKCP Operational p8 cells, HKAM 6.14). Recommend: also tag the 33 drafts with query class `exact_value` with the `exact_value` stratum.
4. **DOCX parser:** commit `parsers/docx.py` and its test as they are (recommended), or hold. Wiring into `ingest_corpus.py` and the corpus-level manifest need your go (you said not to touch `ingest_corpus.py`).
5. **Index-time threshold proposal (item 10):** child chunks under 5 words are not embedded, are listed in the manifest as `below_min_body`, and count as a miss. It catches 2 DOCX signature-line chunks only. A 10-word threshold would also drop HKAM 6.5 (a real 9-word clause). Recommend 5.
6. **Leftover corpus text:** the test heading "8 Exclusions" (a 2-word section title) and a paraphrase of HKCP Guidelines 6.1 at `services/rag_api/tests/test_ingest_integration.py:34`. Neither was scrubbed: neither was on your list.

**Execute (only you), in order**
1. Say "push" with the SHA if you want `5cd68f6d` (and its two parents) on `origin/main`. The tag push is separate: say so if you want it. The origin is public; the content scan of the added lines was clean.
2. Supply the 3 to 5 unseen documents (item 7). Before parsing, the parser rules freeze at a commit hash (recommend `5cd68f6d`).
3. Optional: delete the Docling model weights from `~/.cache/huggingface` (layout-heron, docling-models), downloaded by the table comparison.

**Queued for Claude**
1. On the unseen documents: freeze rules at the hash, parse only, report each reclassification, path flag and gap per rule by clause reference, no quotes, commit nothing.
2. On the Stage 7 go: build the reranker, then rerun Harrier, Qwen and e5 on the approved frozen set, counts with paired intervals.
3. On the edge cases arriving: merge into `scratch-demo/frz-draft/`, hash at freeze, run the full-text near-duplicate search (not run yet).

**Other sessions:** none checked live this turn. Peer files in the tree (`.claude/skills/*`, `graphify-out/cache`) are not mine and stay unstaged.

## The Goal

Choose the embedding model (Harrier, Qwen3-0.6B or e5-large-instruct; no embedder is chosen, Harrier is only a lean) and the table extractor, on evidence. The evidence path: fix the PDF parser so clauses land in chunks (Stage 5 item 7), measure lexical recall before and after each fix, build a 200-case frozen set, then rerun the candidates with the Stage 7 reranker. Held by Ivan: item 11, the rebuild, plan line 722, Q57 rule 10, Stage 7, Part 3 and the assignment guard.

## Where We Are

- `856493e8` (feat): rule B, path fix, file-keyed gap register, `PARSER_POLICY_VERSION` `pdf-pypdf-v2`; 8 files. Clean-worktree suite: 809 passed, 3 skipped, 2 xfailed.
- `f3e68189` (chore): corpus text scrubbed from `pdf.py:65`, `test_chunker.py`, `test_parser_pdf.py`; replaced by made-up text of the same shape or clause references; register cell labels kept. dev-0017 test pins clause 6.1 by sha256 `f4652487…`. Suite 809 / 3 / 2; content scan clean.
- `5cd68f6d` (feat): long-line rule (`wrapped_long_line`) for HKCP Guidelines 3.2; HKAM p12 tier 1 points cell added to the known gap register with expiry `plan-722-ruling`; register values now `(reason, expiry)`; new `docs/plans/rag/B9-ISSUES.md`; one line in `B9-S4-D.md`. Exact-tree suite: 813 passed, 3 skipped, 2 xfailed. `SCHEMA_SUMMARY.md` unchanged by the hook.
- Tag `rag-benchmark-2026-12-12` (annotated, local) on `5cd68f6d`; message holds the results store.
- `parsers/docx.py` (untracked): returns the PDF parser's `ParseResult`; on the HKCP application form 35 elements (1 heading, 12 paragraphs, 12 list items, 10 table) and 11 child chunks; coverage check passes. 4 tests in `tests/test_parser_docx.py`. Full suite with them: 817 passed, 3 skipped, 2 xfailed. Ruff clean.
- Frozen-set drafts: 84 cases (27 `table_lookup`, 57 `narrative`), approved by Ivan 2026-12-12 ("Approve drafts"), `reviewer: Ivan`, `review_status: approved`, `dataset_version: 2026-12-frz-draft1`, in gitignored `scratch-demo/frz-draft/cases/`. Anchors in `scratch-demo/frz-draft/anchors.json`.
- Emulator and table-env scripts kept in gitignored `scratch-demo/rag-emulator/` (session scratch is temporary).
- Local DB: index rows 0001 bge-m3 active, 0002 Qwen active, 0003 Arctic evaluating, 0004 e5 evaluating, 0005 Harrier evaluating, 00f0 mock. Local active chunk set is still the `c630f7df` parse (121 children); no ingest used `pdf-pypdf-v2`.
- Seoul: the same 6 index rows, all draft, 0 assignments, 0 documents. Not touched.

## What We Tried (Chronological)

1. **Heading fix (`23910692`)**: numbered clause lines that are sentences became paragraphs; ingest coverage check added. Moved clause 5.6 into the 5.5 chunk (see I-15).
2. **Rule B and path fix (`856493e8`)**: truncated section paths 11 → 0. dev-0014 found (0/1 → 1/1).
3. **First emulator runs (wrong)**: chunk metadata came from placeholders (source_title, body, version), so `text_for_embedding` and every score differed from live. Reported 17/24 → 18/24 and "dev-0019 rank 10 → 11". Withdrawn (I-16). The `856493e8` B9-S4-D line carries a correction note in `5cd68f6d`; history not rewritten.
4. **Emulator with live metadata (`meta.json`)**: scores and tie ranges equal live on the `c630f7df` set. Order inside ties differs (live by chunk UUID, emulator by row number).
5. **Long-line rule**: threshold set so HKAM 6.14 (title case, 7 of 10 capitalised) stays a heading and HKCP Guidelines 3.2 (3 of 10) wraps. One corpus hit. It broke the 12/13-word boundary test (lowercase filler wrapped); fixed by title-case filler words.
6. **Table comparison**: throwaway env outside the repo, 114 packages, `uv pip compile --generate-hashes` + `--require-hashes`. Docling's OCR model download failed (not needed: born-digital pages).
7. **DOCX parser first pass**: a Title-styled full sentence became a heading and left the heading before it bodyless (a coverage gap). Fixed by the PDF parser's `NO_HEADING_END` rule.
8. **Frozen drafts**: 100 drafted; 16 dropped for sharing 25 or more characters with a development case's passage; 84 kept.
9. **Step 4 rerun**: stopped. No reranker exists; Ivan chose "Wait for Stage 7".

## Key Decisions

- Scrub in a separate commit, no history rewrite (Ivan). Commit made in a clean worktree, then `main` moved with a guarded `git update-ref` (old SHA given).
- Long-titled headings stay headings (HKAM 6.14 is a known issue, keeps its `long` path flag); only mostly-lowercase long lines wrap.
- Known gap register keyed by file sha + page + text + occurrence, each entry with an expiry (`stage-5-signoff` or `plan-722-ruling`).
- DOCX: a 1×1 table is a text box (paragraph rules); other tables give one element per group of rows sharing a first-column cell; merged cells (same `_tc`) emitted once.
- DOCX parts: only `word/document.xml` is read; header/footer `header_footer_not_indexed`, footnotes/endnotes `notes_not_indexed`, comments `comments_not_indexed`, others `non_text_part`.
- Frozen drafts kept outside git: case files hold corpus quotes.
- Rejected: running the rerun without a reranker, and a throwaway scratch reranker (Ivan chose to wait).

## Evidence & Data

Lexical passage recall, k = 10, 20 answerable development cases, 24 passages:

| Set | Found / expected | Tie bounds | Case mean | Method |
|---|---|---|---|---|
| `c630f7df` (121 children) | 18/24 | — | 15.5/20 | live SQL |
| `c630f7df` | 18/24 | 17–19 | 15.5/20 | emulated, live metadata |
| `23910692` (121) | 18/24 | 17–19 | 15.5/20 | emulated |
| `856493e8` (120) | 19/24 | 18–19 | 16.5/20 | emulated |
| `5cd68f6d` (119) | 19/24 | 18–20 | 16.5/20 | emulated |

Ranks (emulated order [tie range]); live on `c630f7df`: dev-0014 p1 15, dev-0019 p1 10, dev-0019 p2 14.

| Passage | `c630f7df` | `23910692` | `856493e8` |
|---|---|---|---|
| dev-0014 p1 | 12 [9–21] 0.3333 | 13 [10–20] | 7 [3–9] 0.4118 |
| dev-0019 p1 | 8 [5–11] 0.4737 | 9 [6–11] | 9 [6–11] |
| dev-0019 p2 | 17 [12–17] 0.4444 | 17 [12–17] | 18 [12–18] |

Long-line rule, every corpus heading of 10+ words (at HEAD before the rule):

| Heading | Words | Capitalised after number | Result |
|---|---|---|---|
| HKAM p5, 6.14 | 11 | 7/10 | heading |
| HKCP Guidelines p1, 3.2 | 11 | 3/10 | paragraph |

Threshold: number + ≥ 9 words, `caps * 2 < words`, next line unnumbered.

Table extractors (2 PDFs, 23 pages, warm cache, `/usr/bin/time -l`):

| | Runtime | Peak RSS | p8 cells with labels | HKAM p12 tiers |
|---|---|---|---|---|
| pypdf (current) | — | — | 0/10 | 1/3 |
| pdfplumber 0.11.11 | 1.1 s | 113 MB | 10/10 column, rows stacked | 3/3 |
| Docling 2.158.0 | 25.1 s (5.2 s load) | 1.26 GB | 10/10 | 3/3 |

Licences from package metadata: pdfplumber MIT; pdfminer.six MIT; pypdfium2 BSD-3-Clause and Apache-2.0; docling, docling-core, docling-parse, docling-ibm-models MIT; torch Apache-2.0 and others; pypdf BSD-3-Clause; pillow MIT-CMU. Model cards: layout-heron apache-2.0, docling-models cdla-permissive-2.0. pypdfium2: declared only in the `forms-tools` group, not installed in the repo venv, resolves to 5.15.2 as `uv.lock` pins (no conflict).

Child chunk body length (130 children: 119 PDF + 11 DOCX), words:

| 0–4 | 5–9 | 10–19 | 20–39 | 40–79 | 80–159 | 160+ |
|---|---|---|---|---|---|---|
| 2 | 2 | 3 | 9 | 76 | 37 | 1 |

Min 4, median 64, max 175. Reconciliation: the 8 zero-body headings = 5 coverage-gap cells + 3 of the 4 "45 Points" cells (HKCP Operational p8). The 4th "45 Points" (428 words) and "60 Points" (132 words) carry other rows' text; #25 (HKAM p12 tier 1) has 278 words. 8 + 2 + 1 = 11 register entries.

Frozen drafts:

| | Table | Narrative |
|---|---|---|
| Kept | 27 | 57 |
| Query class exact_value / requirement / checklist | 16 / 7 / 4 | 17 / 37 / 3 |

By document: HKCP Operational 32, HKAM 29, HKCP Guidelines 13, DOCX 6, MCHK 4. 15 cases have alternate-answer candidates (key value found in other chunks). DOCX is not ingested, so its 6 cases score `source_not_indexed` until it is.

Suite counts: 809/3/2 at `856493e8` and `f3e68189`; 813/3/2 at `5cd68f6d`; 817/3/2 with the DOCX files.

## Code Analysis

- `parsers/pdf.py`: wrap reasons computed inside `if i + 1 < n and match[i + 1] is None:`; new `wrapped_long_line` after the existing reason. `NO_HEADING_END` reused by the DOCX parser.
- `chunkers/hierarchical.py`: `CHILD_MAX = 512`, `PARENT_MAX = 2000`; `KNOWN_GAPS[(sha, page, text, occurrence)] = (reason, expiry)`; `coverage(elements, chunks, source_sha256) -> (gaps, manifest)`.
- `parsers/docx.py`: `parse_docx(data: bytes) -> ParseResult`; heading = Title or Heading N style, ≤ 12 words, no `NO_HEADING_END`; page always 1; `line_start`/`line_end` = body block index; one `docx_parts` warning.
- Scoring (`evaluation/metrics/registry.py`): `contains()` = same sha and whitespace-normalised quote is a substring of the child text.
- Lexical: `public.rag_lexical_search` ranks with `ts_rank_cd(..., 32)` over `websearch_to_tsquery('english', or_query)`, ties by `c.id` (uuid).
- Runner reads cases only from `evaluation/cases/<partition>/`; `--partition frozen_validation` exists.

## Files Changed

### Source code
- `services/rag_api/src/rag_api/parsers/pdf.py` — rule B, path fix (`856493e8`); scrubbed comment (`f3e68189`); long-line rule (`5cd68f6d`).
- `services/rag_api/src/rag_api/chunkers/hierarchical.py` — gap register with expiry, HKAM entry (`5cd68f6d`).
- `services/rag_api/src/rag_api/versions.py` — `pdf-pypdf-v2` comment.
- `services/rag_api/src/rag_api/parsers/docx.py` — new, untracked.

### Tests
- `tests/test_parser_pdf.py`, `tests/test_chunker.py` — rule tests, register tests, scrubbed fixtures.
- `tests/test_parser_docx.py` — new, untracked (4 tests: element shape with merged cells, part record, coverage, non-DOCX error).

### Docs
- `docs/plans/rag/B9-ISSUES.md` — I-1 to I-17, results store, needed cases, deferred items, history scan, proposals 6.1–6.4 (6.4: production plan includes the full schema baseline, replay from zero, not only the index migration).
- `docs/plans/rag/B9-S4-D.md` — frozen-set pointer and the 2026-12-12 correction line.

### Data (gitignored, not committed)
- `scratch-demo/frz-draft/` — 84 cases, `anchors.json`, `drafts.py`, `build.py`.
- `scratch-demo/rag-emulator/` — emulator scripts, `meta.json` (live chunk metadata), content scan, table-env `req.txt` (hashes), `bench.py`, `cmp.py`.

## User Feedback & Preferences

- "Ask in plain words before any push, migration or deploy. Production includes Seoul."
- "If any check finds something, stop and list it, and do not amend or rewrite history."
- "Hard rule 6 stands." No branch.
- "Work through the steps below without waiting for review. Stop only for a decision that blocks you, a push, migration or deploy, or exposure of corpus text. Report once per milestone, in under 15 lines."
- "Park everything else."
- "Approve drafts" (2026-12-12), then "Wait for Stage 7".
- Report counts as found over expected; say what was not run and what could not be confirmed.
- Unseen documents: "Parse only, and report each reclassification, path flag and gap per rule by clause reference, with no quotes. Do not commit the documents."

## Where We're Going

1. Ivan's push go (or hold) for `5cd68f6d` and the tag.
2. Unseen documents: freeze, parse, report.
3. Edge-case cases from Ivan; freeze the 200-case set (hash recorded).
4. Stage 7 go: reranker, then the three-model rerun with paired intervals.
5. Plan line 722 ruling: table extractor (pdfplumber recommended).

## Risks & Blockers

- Stage 7 held: blocks the model choice.
- The DOCX is not ingested: 6 frozen cases score as misses until it is.
- Local active chunks are still the `c630f7df` parse; a rerun on today's parser needs a re-ingest (the rebuild is held).
- Frozen drafts live only in a gitignored folder; no backup outside this machine.

## Open Questions

- Corpus-level manifest: allowed as a manifest-only change in `ingest_corpus.py`?
- Should `exact_value` drafts carry the `exact_value` stratum?
- The 80 % found threshold (B9-S4-D) is still unverified on the development set.

## Quick Start for Next Session

```bash
cd /Users/ivan/Eventar && git log --oneline -4 && git status --porcelain -- services/rag_api docs
sed -n 1,40p docs/plans/rag/B9-ISSUES.md
ls scratch-demo/frz-draft/cases | wc -l   # 84
```

Closing: repo graph done (2026-12-12) · vault note done (/Users/ivan/Desktop/Eventar/20 — Roadmap/B9 Stage 5 — Parser Rules and Frozen Drafts (2026-12-12).md) · vault graph done (2026-12-12)
