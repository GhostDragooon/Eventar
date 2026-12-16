# B9 Stage 5: parser ruling, routing policy v1, decision and register text (2026-12-13)

Status: parser ruling and table rulings received from Ivan 2026-12-13. Nothing is ingested with them yet. Nothing is committed. Cites clauses and files only; no corpus text.

## Ruling
1. pdfplumber 0.11.11 and Docling 2.158.0 are installed, pinned, in the service venv (`pyproject.toml` dependency group `parse`; hashes in `uv.lock`). They run at ingestion only. The API process never imports them.
2. Routing policy `route-v1` (`src/rag_api/parsers/route.py`): DOCX goes to direct OOXML extraction; a PDF with form fields goes to field extraction; on a flat PDF a page with a detected table (pdfplumber, lines strategy) goes to both parsers, any other page to the text layer only.
3. Per table, the two outputs are compared cell by cell (`tables_agree`: same grid, same whitespace-normalised text, wrap hyphen joined). Agree: accepted. Disagree: Ivan reviews (packet: `scratch-demo/rag-eval-v1/review/`).
4. Reviewed tables are stored as the canonical extraction under the source SHA-256 and the parser policy (`save_canonical`, `load_canonical`). A file is parsed again only when its hash or the policy changes.
5. TEDS is reported next to cell and row accuracy (`scratch-demo/rag-eval-v1/teds.py`).

## Decisions Log entries (text only; numbers not yet claimed)
The vault log ends at Q56. Q57 (2026-12-11) is also text-only in this repo. These two take the next free numbers after Q57 is landed in the vault: **Qnext: Docling** and **Qnext+1: pdfplumber**.

**Qnext: Docling 2.158.0 is an ingestion-time table parser.** Context: plan D4 (2026-11-16) named Docling a bake-off candidate; the 118-cell hand sample (B9-S5 table comparison, 2026-12-13) shows it separates grouped rows that pdfplumber merges (HKCP Operational p8) and, on the 6 sampled tables, leads on 1 (HKCP Operational p8), ties on 2 (HKCP Guidelines p6, HKCP Operational p7) and trails pdfplumber on 3 (HKAM p12, HKCP Operational p6 and p10). Decision (Ivan, 2026-12-13): install pinned, run at ingestion only, on pages with a detected table, beside pdfplumber; disagreements go to a person. Not decided: reranker, embedder, Stage 7. Cost: 25 s and 1.3 to 1.9 GB per run on 2 table PDFs; model weights below.

**Qnext+1: pdfplumber 0.11.11 is an ingestion-time table detector and parser.** Decision (Ivan, 2026-12-13): install pinned; it decides which pages count as table pages (lines strategy) and is the second table parser. 1.1 s and 113 MB on the same PDFs.

**Qnext+2: dependency groups `parse` and `verify`.** Decision (Ivan, 2026-12-13): `parse` = docling 2.158.0 + pdfplumber 0.11.11; `verify` = hypothesis 6.173.2 (scikit-image 0.26.0 is removed in verifier step 2; the SSIM visual check was rejected). Both groups are ingestion and test tooling only: they stay out of the default install and out of the Docker image (`uv sync --frozen --no-dev`). The CI job `parse` installs `parse`.

**Qnext+3: Stage 5 item 11 is dropped (Ivan, 2026-12-13).** No definition exists in any plan, handoff or log. It is not carried forward.

**Ruling record (Ivan, 2026-12-13), no Q number needed:** hours fields B14, B24, B34 = end time minus start time, capped at 8.00 per day, no break deduction (Guidelines on CME/CPD 2026-2028 s5.2(a)). Tick bullets H01 to H03 are left for the organiser; the fill flag is `organiser_ticks`.

## External processor register update (guideline §6.7)
| Service | Purpose | Data | Approval |
| --- | --- | --- | --- |
| None. Self-hosted libraries in the offline ingestion worker: Docling 2.158.0 (MIT), pdfplumber 0.11.11 (MIT); test-only: hypothesis 6.173.2 (MPL-2.0), group `verify` | Table detection and cell extraction from digital PDFs | Source PDFs, processed locally; nothing is sent out. Docling reads model weights from the local Hugging Face cache; no network call at parse time (`HF_HUB_OFFLINE=1`) | Ivan ruling 2026-12-13; Decisions Log numbers pending (above) |

Docling weight provenance (all safetensors; no `.py` files in either snapshot; `config.json` has no `auto_map`; `trust_remote_code` not used):
| Repo | Commit | File | SHA-256 |
| --- | --- | --- | --- |
| docling-project/docling-layout-heron | `8f39ad3c0b4c58e9c2d2c84a38465abf757272d8` | `model.safetensors` | `00333a43451945aaf89db8ca9c0a17e75d1537c17db60fdb91aa95f4c7929e0c` |
| docling-project/docling-models | `fc0f2d45e2218ea24bce5045f58a389aed16dc23` | `tableformer/accurate/tableformer_accurate.safetensors` | `2a7d6c924b3cd12fb99a09280ca9c33a89c5d60b93253617d2e088c1a40374d9` |
| docling-project/docling-models | `fc0f2d45e2218ea24bce5045f58a389aed16dc23` | `tableformer/fast/tableformer_fast.safetensors` | `3119563aab5a7c96fda4d621119b63fd8806272b86c30936d15507616422f718` |

The comparison ran Docling with the accurate table model (V1). Docling V2 weights were never downloaded.

## Install side effect
`uv sync --inexact --group parse` also moved `typer` from 0.29.3 to 0.27.3 (a Docling constraint) and added the Docling dependency tree (133 packages resolved). `torch` stays 2.15.0 and `sentence-transformers` 6.3.0. CI runs the default groups only: `test_route.py` skips its pdfplumber test there (`importorskip`). CI selection after the change: 796 passed, 7 skipped, 5 deselected, 2 xfailed.

## Stage 2 figures, corrected for the record
Hand sample: 118 cells, 27 rows, 6 tables (read from page renders by Claude; not yet checked by Ivan). The Docling margin over pdfplumber is **net +17 cells overall (103 against 86)**. OPS p8 alone: Docling 35 of 37, pdfplumber 13 of 37, net +22 (24 cells only Docling got, 2 only pdfplumber got). Outside OPS p8: pdfplumber 73 of 81, Docling 68 of 81, net +5 for pdfplumber. The earlier wording "24 cells in OPS p8" gave the gross count and left the 2 reverse cells out; the net is 22.

| Parser | Cell text | Text and column | Whole row |
| --- | --- | --- | --- |
| pypdf | 117/118 (no cells) | 0/118 | 0/27 |
| pdfplumber lines | 86/118 | 86/118 | 21/27 |
| Docling v1 | 103/118 | 103/118 | 18/27 |

TEDS against the two completely labelled tables: HKAM p12: pdfplumber 1.000, Docling 0.988. HKCP Guidelines p6: both 1.000. The four OPS tables are only partly labelled, so TEDS against hand truth is not computed for them; the reviewed canonical tables become their truth.

## Table agreement (routing step 3)
10 tables on 10 table pages. **1 agrees** (HKCP Guidelines p6, TEDS 1.000). **9 disagree** and wait for review: HKAM p12; HKCP Operational p5, p6, p7, p8, p9, p10, p11; HKCP Guidelines p3 (pdfplumber finds a 3x1 table, Docling finds none; the earlier check calls it a paragraph box). TEDS between the two parsers on the disagreeing pairs runs 0.283 (p8) to 0.988 (HKAM p12). MCHK has no table page.

## Table rulings (Ivan, 2026-12-13) and what the canonical store holds
Store: `scratch-demo/rag-canonical/canonical/<sha256>.json` (gitignored: it holds source text). Built by `scratch-demo/rag-eval-v1/canonical.py` from a live pdfplumber run (`route.extract_tables`), which is raw-identical to the stored Task 1 run on all four PDFs. Each file stores parser versions (pdfplumber 0.11.11, docling 2.158.0), raw cell text (never the normalised text), and, for a hand-fixed table, the original parser grid per page.

| Table | Reading kept | Source |
| --- | --- | --- |
| HKAM p12 | pdfplumber grid | pdfplumber |
| HKCP Guidelines p6 | both parsers agree | agreed |
| HKCP Operational p5 | pdfplumber grid | pdfplumber |
| HKCP Operational p6 + p7 | pdfplumber grid; the p7 first-row remarks cell joins the A4 remarks | pdfplumber, joined |
| HKCP Operational p8 + p9 | B1 and B2, and C1 to C3, in their own rows; the C remarks and the B remarks each span their rows; the two "(Total)" cells stay single; C4 from p9 follows C3 | hand |
| HKCP Operational p10 + p11 | E1 and E2 under E; empty spacer row dropped; F1 merged with its p11 continuation; F2 to F9 in their own rows | hand, **p11 reading pending** |
| HKCP Guidelines p3 | not a table: text path | text |

Pending reading, p10 and p11: "Not applicable" and "Not approved for CME/CPD accreditation" span F1 to F9 as Ivan ruled. The three "Not applicable" cells under per-year, per-cycle and remarks stay on F1 only, because the ruling names two cells. If they also span F1 to F9 the grid changes by three cells. Two further choices of mine: B1 and B2 share one remarks cell (rowspan 2, as the single parser cell implies), and the E row holds only its code, with the E1 and E2 rows keeping the parser's "E1." and "E2." text prefix in the second column.

Join rule (`route.join_pages`): a table at the top of page n+1 with the same column count and edges (3 pt) and no header row (not more than half of its filled first-row cells repeat the chain's header) continues the table on page n. An empty first column merges the first row into the previous row; a code in the first column appends rows. A table with one column goes to the text path. Text outside the tables on a table page stays on the text path (`route.outside_text`, tested).

## Images and CI
- Seoul and production images exclude the `parse` group. The only image definition is `services/rag_api/Dockerfile`: `uv sync --frozen --no-dev`, and `parse` is not a default group. Checked: `uv tree --frozen --no-dev` lists no docling, pdfplumber or torch. No Seoul or production image exists yet (Stage 8).
- CI: the existing job runs without `parse`; its pdfplumber and docling tests skip. A new job `parse` (`.github/workflows/rag-api.yml`) runs `uv sync --frozen --group parse` and `pytest tests/test_route.py`. The golden test of `route()` on the 5 source files needs the corpus, which is gitignored, so it runs locally only: recorded run 2026-12-13, 5 of 5 pass.
- reportlab is in the `dev` group, which both jobs install.
