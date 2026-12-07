# B9-S2-B corpus manifest and seed cases

**P6 result: no file is above the 0.05 Chinese-character share (all five read 0.0). Decision D5 is not triggered; 0 `zh_hant` cases.**

STATUS: DONE (2026-12-07). The 24 cases await Ivan's review; none is approved.

Reviews: dev lens and user lens, separate agents. No BLOCKER. Fixed after review: dev-0020 names HKAM (carry-forward is only in the HKAM file); dev-0013 quote carries the table header and its question is narrowed to 36 to 89 points; dev-0024 query class `comparison`; DOCX merged cells read once; blank basis terms skipped; `build_manifest` keeps reviewed metadata and refuses a missing file; a missing `corpus` group gives a command, not a traceback; seed table gained a "How to review" block. Not changed, for Ivan: alternative gold passages (open question 2); section numbers in the seed table.

Changed:
- `services/rag_api/pyproject.toml` and `uv.lock`: dependency group `corpus` = `pypdf>=7.2.0`, `python-docx>=1.2.0` (the lock also adds `lxml`, a `python-docx` dependency).
- New: `services/rag_api/evaluation/tools/{__init__,build_manifest,check_quotes}.py`, `services/rag_api/evaluation/corpus_manifest.json`, `services/rag_api/evaluation/cases/development/dev-0001.json` to `dev-0024.json`, `docs/plans/rag-evaluation-cases-seed.md`, this file.
- No database, migration, TypeScript or `src/rag_api/` file was touched.

## Deviation: the agent downloaded the corpus (Ivan's ruling)

The card says "The agent does not download anything." Ivan overrode this for this run on 2026-12-07: "You download them". Rules kept: official sites only (hkcp.org, mchk.org.hk, hkam.org.hk); URL, filename and size listed before each download; files stored in the gitignored `scratch-demo/rag-corpus/`; files treated as untrusted (parsed with `python -I` or under `uv run`, nothing executed from that folder). Ivan should confirm the provenance below at review.

| File | Source URL (downloaded 2026-12-07) | Bytes | sha256 |
|---|---|---|---|
| `HKCP_Guidelines_on_CME_CPD_2026-2028.pdf` | https://www.hkcp.org/documents/124986/127289/GUIDELINES+ON+CME+CPD+2026-2028.pdf/be4d5425-8fcb-af80-bc67-9ca94bcf37f2?t=1782323580641 | 434,624 | `1c0d7dbc5874f2e0adf652723bbde88f8035dca58a562fb84bfbdbd4253d045c` |
| `HKCP_CME_Operational_guidelines_2026-2028.pdf` | https://www.hkcp.org/documents/124986/332475/CME+Operational+guidelines+2026-2028.pdf/a20d81df-1a11-4781-6b2f-4fc5737c2343?t=1782323597218 | 469,595 | `00919b631591ae81cc116cda0116bf0be83018bf3066afabb3f7c64b2ee25ae0` |
| `HKCP_CME_Application_Form.docx` | https://www.hkcp.org/documents/124986/332477/HKCP+CME+Application+Form.docx/a4e33ee5-339e-86d4-ef23-8e15d4487f8c?t=1782323685857 | 42,038 | `f7ab8dc2008aadd009e80ea743fa0d47fc0351b70a0cb68e929dd8e1bb503200` |
| `MCHK_Guidelines_on_Credit_Point_System.pdf` | https://www.mchk.org.hk/english/cme/files/Guidelines_on_Credit_Point_System.pdf | 100,595 | `090ab2060da6397497c32ad0431238bbe9c3d484f034d334e147db20f1417e87` |
| `HKAM_CME_CPD_Guidelines_2026-28.pdf` | https://www.hkam.org.hk/sites/default/files/PDFs/2026/CMECPD%20Guidelines%202026-28.pdf (linked from https://www.hkam.org.hk/en/cme-cpd-principles-and-guidelines) | 261,567 | `fe6c07b3c32c48f1a42397087e765bd8066fba1eec089170b2097467333e57be` |

The HKCP files were found through https://www.hkcp.org/web/hkcp-website/cme; an older HKCP path (`/docs/FellowsArea/CME%20Operational%20guidelines%202026-2028.pdf`) returned 404. The HKAM 2023-25 guidelines were seen and not downloaded, to keep the corpus at five files.

## Manifest (proposed metadata, `metadata_review: "pending"`)

| File | Type | Pages | Chars | zh_hant_share | body | family | declared_version |
|---|---|---|---|---|---|---|---|
| HKAM_CME_CPD_Guidelines_2026-28.pdf | pdf | 12 | 21163 | 0.0 | HKAM | body_rule_source | 2026-28 |
| HKCP_CME_Application_Form.docx | docx | null | 3370 | 0.0 | HKCP | body_rule_source | null |
| HKCP_CME_Operational_guidelines_2026-2028.pdf | pdf | 11 | 13347 | 0.0 | HKCP | body_rule_source | 2026-2028 |
| HKCP_Guidelines_on_CME_CPD_2026-2028.pdf | pdf | 7 | 9344 | 0.0 | HKCP | body_rule_source | 2026-2028 |
| MCHK_Guidelines_on_Credit_Point_System.pdf | pdf | 3 | 3418 | 0.0 | MCHK | body_rule_source | null |

Points for Ivan's metadata review:
- **The DOCX is an application form**, not a rule document. It holds a few rule sentences (deadline, commercial-bias declaration). `body_rule_source` is the nearer of the two allowed families; `accreditation_letter` does not fit either. It is the only DOCX, and Stage 3's first format is DOCX.
- **MCHK `declared_version` is null.** Page 3 carries a footer "Guidelines on Credit Point System 2001"; amendments are marked "December 2018". Neither is a clean version label, so the agent proposes none.
- HKCP files: the title pages read "2026-2028" and "Updated on 27 May 2025, Version 1". HKAM reads "For Cycle 2026-2028", footer "May 2026".
- `body_short_name` HKCP, MCHK and HKAM all exist in local `public.accrediting_bodies`. No Allied Health file was supplied, so the R3 note (4 Allied Health cases, `PTB`) does not apply.
- Tables: HKCP-OP pages 5 to 11 are one large table; HKCP-GL page 6 (section 7.3) and HKAM page 12 (Appendix II) hold small ones. `pypdf` flattens them into lines, so table cases quote one cell run.

## Cases

24 cases, `dataset_version` `2026-12-v1`: 12 narrative, 4 table_lookup, 4 multi_section, 4 unanswerable, 0 zh_hant. Use cases: rule_lookup 16, pack_authoring_support 4, source_location 3, version_comparison 1. Query classes: exact_value 13, requirement 6, comparison 3, checklist 2. Each case carries one stratum. Full table: `docs/plans/rag-evaluation-cases-seed.md`. Every case is `review_status: "pending"`, `reviewer: null`; the agent approved none.

- Multi_section: two passages each. dev-0017 uses two sections of one file; dev-0018 to dev-0020 cross two bodies' files. dev-0020 names HKAM in its question, because carry-forward appears only in the HKAM file; whether the Academy rule binds an HKCP Fellow is a domain point for your review.
- dev-0022 is a deliberate hard negative: HKAM names an administrative fee ($3,000 or $5,000) for a Fellow's late review, not an organiser's accreditation fee, so its basis avoids "fee" and "$".
- Unanswerable: each basis has 3 terms with 0 case-insensitive hits in the corpus (Pharmacy and Poisons Board / pharmacist / dispensing; accreditation fee / application fee / HK$; nurse / Nursing Council / midwife; 2029-2031 / 2029 / 2031).

## Gates and evidence

- `uv run --group corpus python -m evaluation.tools.build_manifest` → `wrote corpus_manifest.json: 5 file(s); zh_hant_share > 0.05: none`, exit 0.
- `uv run python -m evaluation.runner --partition development --validate-only` → `24`, exit 0.
- `uv run --group corpus python -m evaluation.tools.check_quotes` → `checked 24 case(s) against 5 file(s): 0 failure(s)`, exit 0.
- Negative check: two probe cases (a changed quote, and a basis term `FCAA` that occurs in the corpus) gave `2 failure(s)`, exit 1. Probes deleted; 24 case files remain.
- `build_manifest` keeps the metadata already in the manifest on a rerun, so a review is not reset, and refuses (exit 1, manifest untouched) when a listed file is missing or changed. Tested: a value set to `approved` survived a rerun; a hidden MCHK file gave the refusal; a clean rerun is byte-identical. Without the `corpus` group the tools print the command to use instead of a traceback.
- DOCX extraction reads each merged table cell once (`row.cells` repeats a cell per column or row it spans); after that fix the application form counts 3370 non-whitespace characters, against 3374 in the raw XML text runs (before the fix: 4396).
- Page column of the seed table recomputed from per-page `pypdf` text: 23 of 23 PDF passages on the stated page (the one DOCX passage has no page).

## Notes

- **Local fixture drift (reported, not cleaned):** local `accrediting_bodies` holds 607 rows; 582 carry fixture prefixes (`MB-`, `A2-`, `RLS-`), plus `ELIG-FIXTURE`. The real bodies are among the remaining 25.
- `pnpm test:rls` ran twice in this session (Stage 1 re-verification, not this card): run 1, 45 failures, nearly all statement or test timeouts under load; run 2, 752 passed, 4 failed (`verify_audit_chain` statement timeout `57014` in `tests/audit/chain.test.ts` x2, `tests/audit/chain_timezone.test.ts`, `tests/rls/publish_event.rls.test.ts`; local `audit_events` holds 221,325 rows). Both RAG RLS files passed in run 2. `credit_ledger` 1883 → 1889 (+3 per run, accepted residue, not deleted). Authority: step 1 of the plan Ivan accepted on 2026-12-07 (Stage 1 re-verification), not this card.

Open questions for Ivan:
1. The DOCX family and the MCHK version label (above).
2. **Alternative gold passages.** Some answers also appear in a source the case does not list: dev-0005 and dev-0012 (the one-month deadline is in HKCP-OP 1.1 and in the application form), dev-0015 (HKCP-GL 5.2.1(f) adds the 15-per-year and 30-per-cycle caps), dev-0002 (HKCP-OP page 4 item 5). Recall counts only the listed sources, so a correct retrieval of the other source scores 0. Recommend: an "any of" rule in the metrics, a separate ruling; the cases are unchanged until then.

Provenance re-check (the HKCP `?t=` query may change): `curl -sL '<url>' | shasum -a 256` and compare with the table above. Section numbers are not in the seed table; pages are.
Needs from other cards: none. Stage 3 (ingestion, `/retrieve`) consumes these cases and waits for Ivan's go.
Executor: Claude Sonnet 5.5, Claude Code
Fixtures created: none in the database; two probe case files created and deleted in the case folder.
Suggested commit message: `feat(rag): B9-S2-B corpus manifest, quote checker and 24 pending development cases`
