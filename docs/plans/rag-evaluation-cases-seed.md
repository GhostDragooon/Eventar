# RAG evaluation development cases: seed table (B9-S2-B)

24 development cases, `dataset_version` `2026-12-v1`. Ivan approved all 24 on 2026-12-08 (`review_status: "approved"`, `reviewer: "Ivan"`, guideline §12.7). Ivan approved the corpus metadata in `corpus_manifest.json` the same day (`metadata_review: "approved"`; the DOCX stays `body_rule_source`, MCHK `declared_version` stays null). The case files are `services/rag_api/evaluation/cases/development/dev-0001.json` to `dev-0024.json`.

How to review one case:
1. Open the case file and the source file on the page this table gives. Check that the quote is there and that it answers the question in full.
2. Accept: set `"review_status": "approved"` and `"reviewer": "Ivan"` (your name; the schema does not enforce it, so do not leave it null). Reject: set `"review_status": "rejected"` and the reviewer; a rejected case is loaded and counted but not scored.
3. Today the runner scores `pending` and `approved` cases the same, so approval does not yet gate a metric.
4. Run from `services/rag_api/`: `uv run python -m evaluation.runner --partition development --validate-only` and `uv run --group corpus python -m evaluation.tools.check_quotes`. Both must exit 0.
5. Corpus metadata: in `services/rag_api/evaluation/corpus_manifest.json`, correct `body_short_name`, `family` or `declared_version` if needed and set `"metadata_review": "approved"`. A rerun of `build_manifest` keeps these values.

Source files (gitignored, in `scratch-demo/rag-corpus/`, downloaded 2026-12-07; URLs and hashes in `docs/plans/rag/B9-S2-B.md`):

| Label | File |
|---|---|
| HKCP-GL | `HKCP_Guidelines_on_CME_CPD_2026-2028.pdf` |
| HKCP-OP | `HKCP_CME_Operational_guidelines_2026-2028.pdf` |
| HKCP-AF | `HKCP_CME_Application_Form.docx` |
| MCHK | `MCHK_Guidelines_on_Credit_Point_System.pdf` |
| HKAM | `HKAM_CME_CPD_Guidelines_2026-28.pdf` |

Page is the PDF page as `pypdf` counts it (1-based). A DOCX has no pages.

| Case | Question | Stratum | Source file | Page |
|---|---|---|---|---|
| dev-0001 | How long is one HKCP CME/CPD cycle? | narrative | HKCP-GL | 1 |
| dev-0002 | What is the minimum annual CME/CPD requirement for an HKCP Fellow? | narrative | HKCP-GL | 5 |
| dev-0003 | How many points can journal reading earn under HKCP self-study, per year and per cycle? | narrative | HKCP-GL | 2 |
| dev-0004 | Does HKCP accredit a Quality Assurance report that exists only as an abstract? | narrative | HKCP-GL | 5 |
| dev-0005 | How far ahead of a local meeting must an organiser apply to HKCP for CME accreditation? | narrative | HKCP-OP | 3 |
| dev-0006 | By when must a Fellow apply to HKCP for retrospective accreditation of an overseas meeting? | narrative | HKCP-OP | 3 |
| dev-0007 | Does HKCP award further CME points once a Fellow has reached 90 points in a cycle? | narrative | HKCP-OP | 4 |
| dev-0008 | How many points per hour does the MCHK credit point system give for active and for receptive participation? | narrative | MCHK | 1 |
| dev-0009 | What is the yearly cap on self-study points under the MCHK credit point system? | narrative | MCHK | 2 |
| dev-0010 | What is the HKAM cap on points for passive attendance at FCAA in one cycle? | narrative | HKAM | 4 |
| dev-0011 | Under the HKAM online-activity guidelines, can a Fellow who attended a live event also claim points for its recording? | narrative | HKAM | 9 |
| dev-0012 | When must the completed HKCP CME application form reach the College? | narrative | HKCP-AF | n/a (DOCX) |
| dev-0013 | For a first HKCP cycle shorter than three years that requires 36 to 89 points, what minimum active and passive points apply at each band? | table_lookup | HKCP-GL | 6 |
| dev-0014 | What is the most HKCP accredits for a single certificate course? | table_lookup | HKCP-OP | 6 |
| dev-0015 | How does HKCP accredit retrospective viewing of recorded lectures? | table_lookup | HKCP-OP | 7 |
| dev-0016 | In the HKAM expert-witness reference table, how many active points are suggested for an expert report with patient examination? | table_lookup | HKAM | 12 |
| dev-0017 | What are the HKCP cycle minimum and the minimum active points an HKCP Fellow needs in a three-year cycle? | multi_section | HKCP-GL | 5; 6 |
| dev-0018 | How do the HKCP and HKAM caps on non-medical or non-clinical professional development compare? | multi_section | HKCP-GL; HKAM | 5; 6 |
| dev-0019 | How do HKCP and MCHK credit a doctor who speaks at an accredited activity? | multi_section | HKCP-GL; MCHK | 4; 2 |
| dev-0020 | How many points can an HKCP Fellow earn early in a cycle, and under the HKAM guidelines can any excess carry into the next cycle? | multi_section | HKCP-OP; HKAM | 4; 3 |
| dev-0021 | What CPD points does the Pharmacy and Poisons Board require of pharmacists each year? | unanswerable | none | n/a |
| dev-0022 | What fee does HKCP charge an organiser to accredit a CME event? | unanswerable | none | n/a |
| dev-0023 | How many CPD points does a nurse earn for a hospital simulation drill? | unanswerable | none | n/a |
| dev-0024 | What changes in the HKCP CME/CPD requirements for the 2029-2031 cycle? | unanswerable | none | n/a |

Counts: 12 narrative, 4 table_lookup, 4 multi_section, 4 unanswerable, 0 zh_hant (no file is above the 0.05 Chinese-character share).

## Decision 2026-12-17: tracked cases carry no quote text (Ivan)

The repo is public, so the 24 case files no longer hold the guideline words. Each passage keeps `source_sha256`, `quote_sha256` (SHA-256 of the whitespace-normalised quote), `page` (null for a DOCX) and `quote_start`/`quote_end` (offsets in the whitespace-normalised text of the source). The words live in `services/rag_api/evaluation/cases-private/development/` (git-ignored; copy of the files as approved 2026-12-08). `load_cases` puts them back when the folder exists and the hash matches; scoring, `check_quotes` and `load_cases` need them and say so when absent. A test fails on any tracked case that holds a `quote`. The text already pushed in commit `ce24c219` stays in history; history was not rewritten. The approved files changed, so Ivan should re-read one case before the next freeze.
