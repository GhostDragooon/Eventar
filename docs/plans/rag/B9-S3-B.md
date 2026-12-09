# B9-S3-B PDF parser, chunker and QC

STATUS: DONE (2026-12-09). Written by the failed S3-B session (2026-12-07), verified and committed by the session "Hanfoff RAG building".

Changed:
- New: `services/rag_api/src/rag_api/versions.py`, `parsers/{__init__,pdf}.py`, `chunkers/{__init__,hierarchical}.py`, `tests/test_parser_pdf.py`, `tests/test_chunker.py`, this file.
- `services/rag_api/pyproject.toml`: pytest marker `corpus`.
- After review: the `corpus` test now fails when only some of the manifest's PDFs are present (the card says all four).
- No database or migration.

Gates (2026-12-09): `uv run pytest -q` 438 passed, 2 skipped (integration, no env); parser and chunker files 24 passed; `uv run pytest -q -s -m corpus tests/test_chunker.py` 1 passed.

Corpus run (4 PDFs in `scratch-demo/rag-corpus/`, QC passed on each):

| File | Pages | Elements | Headings | Parents | Children | Max child tokens | Warning codes |
|---|---|---|---|---|---|---|---|
| `HKAM_CME_CPD_Guidelines_2026-28.pdf` | 12 | 137 | 25 | 26 | 55 | 212 | `page_number_removed` |
| `HKCP_CME_Operational_guidelines_2026-2028.pdf` | 11 | 106 | 16 | 9 | 30 | 170 | `page_number_removed`, `running_line_removed` |
| `HKCP_Guidelines_on_CME_CPD_2026-2028.pdf` | 7 | 78 | 22 | 15 | 29 | 131 | `page_number_removed`, `running_line_removed` |
| `MCHK_Guidelines_on_Credit_Point_System.pdf` | 3 | 15 | 3 | 4 | 7 | 146 | none |

Dev-lens review (separate agent, 2026-12-09, regexes, thresholds and edge inputs probed by running code): "commit as is", no BLOCKER. Recorded deviations and notes:
1. Whitespace fallback cuts at the last whitespace character, so a double space leaves a trailing space in the child text (spec wording; changes `content_sha256`).
2. A leaf over 512 tokens with no whitespace gets a hard cut at token 512 (no rule in R2.6; a `ponytail:` comment names Stage 5). `。` with no following space is not a sentence end, so Chinese text is cut mid-sentence.
3. `toc_removed.count` includes the "Contents" line itself.
4. A Chinese heading followed by a Chinese body line is never a heading candidate (`isupper`/`isdigit` false), as card step 6 says. Matters for Stage 5 only.
