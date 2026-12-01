# Eventar RAG Execution Plan v0.1

_Date: 2026-11-29. Short brief. The design, schema and agent cards are in [the B9 execution plan](2026-08-29-rag-execution-plan.md), "Revision R3" and "Revision R2". This page repeats no card. If this page and R3 disagree, R3 wins._

_Status: Stage 1 (schema, security, service skeleton) is built. The forms schema is proven in a rolled-back transaction and is not migrated. No form code exists._

Evidence tags: [V] source page read. [S] search snippet only. [M] memory, not checked.

## 1. Purpose and non-goals

B9 reads the official rules and the official template forms of accrediting bodies. For each template it builds a field map: what each field asks, which evidence it needs, and which rule passage says so. An `eventar_staff` person approves each map before anything uses it. The attendee then sees the official form, filled from their own Eventar records and from fields they type. The attendee reviews and approves the form before it counts as final, and stays responsible for the submission. Retrieval also serves staff lookup and, later, Board Pack authoring. Retrieval never runs on the award or check-in path, never writes a credit, and never invents a rule.

**Layer:** B9 sits beside the event spine. It reads identity, writes audit rows, and hands the product one thing: an approved, versioned field map. See R3.2 for the four boundaries (asynchronous work, separation from deterministic logic, tenant and source limits, versioned artefacts).

**Not in v1:**

- Live retrieval while an attendee uses a form.
- Any write to the credit ledger or other spine tables, and any points calculation (Q26 gated).
- Personal data in a B9 table.
- Hosted models (ruling E1), model output before gate calibration (E3).
- Scanned images and OCR, Graph RAG, agentic retrieval, a separate vector database, live crawling, running RAGFlow.
- Organiser form help.
- Asking any person or agent for passwords, API keys or secrets.

## 2. Relevant state of the art

| Source | Adopt | Reject | Why this over the alternative |
|---|---|---|---|
| RAGFlow 1.0.0 | heading-chain chunking, table handling, verbatim-evidence citations | running it | Its default stack adds a search engine, a database, an object store, NATS and Kvrocks; 4 CPU and 16 GB is its recommended start; macOS is not supported [V 2026-11-29] |
| RAGFlow evaluation | nothing | relying on it | No quality-metric tool was found in it; the search was not exhaustive [V] |
| LlamaIndex parent and auto-merging retrieval | parent chunks as context | promising a recall gain | The LlamaIndex example reports roughly equal results; one paper reports about +2.5 to +3.4 points on one task [V] |
| Haystack | nothing | the framework | Its pgvector keyword search ranks with `ts_rank_cd`, which our SQL calls directly under row-level security [V] |
| Unstructured, Docling, MinerU | all three as PDF bake-off candidates | picking one now | Public benchmarks do not cover our documents; 10 labelled pages of our own decide [V 2026-11-16 for the benchmark gap] |
| ColBERT, late interaction | nothing | v1 and later until measured need | pgvector has no MaxSim, and storage is about 21 times one 1,536-number vector per chunk (own arithmetic) [V] |
| Cross-encoder reranker | tested in Stage 7 | adopting by default | Kept only if recall at 5 rises 3 points and false passes do not rise |
| RAGAS | ID-based recall idea, per-claim checks | the library as a gate | Its standard faithfulness and context metrics call a language model; a blocking gate must be deterministic [V] |
| RAPTOR, GraphRAG | nothing | both | Below plain dense retrieval in one published comparison [S 2026-11-16] |
| Clustering | e-means (faiss 1.16.0), only where evaluation shows a gain | any default clustering step | No measured need yet [V] |
| `pypdf` | read fillable-PDF field names and boxes | guessing fields with a model | Deterministic; boxes come from the page annotations [V] |
| `@cantoo/pdf-lib` | fill the official PDF | upstream `pdf-lib` | Upstream has had no release since 2021; the MIT fork released in 2026-09 [V] |

**Too much for a small team now:** a RAG framework, a separate vector database, late interaction, graph or tree indexes, agentic retrieval, visual retrievers, an outside observability platform.

## 3. Pipeline architecture

| # | Stage | Input | Output | How it fails |
|---|---|---|---|---|
| 1 | Register source | file, body, declared version | `documents`, `document_versions` | unknown body is refused; the same hash is reused |
| 2 | Parse rules | approved file | `parse_runs`, `parsed_elements` | a scan is marked `ocr_required` and is not indexed |
| 3 | Chunk | parsed elements | child and parent chunks, whole tables | a split table records a warning |
| 4 | Embed | chunks | one vector table per index version | mixed indexes fail the gate |
| 5 | Retrieve (staff) | query with organisation, body and version filters | up to 5 passages with location and hash | gate fails with a reason code and returns no passage |
| 6 | Extract fields | template PDF, or PDF plus overlay JSON | draft field map | encrypted or field-free PDF is an error; radio and choice fields are skipped with a warning |
| 7 | Link citations | field and passage | citation with a verbatim quote | the database refuses another body, a superseded version or a changed quote |
| 8 | Approve map | staff review of each field | immutable map, hash, audit row | any pending field or missing citation refuses approval |
| 9 | Resolve and fill | approved map, attendee records | draft PDF and a list of unfilled fields | a changed template file is refused; a missing value stays blank and is listed |
| 10 | Attendee approval | draft PDF | final PDF | not designed; waits for Ivan's go (stage F6) |

| Choice | Decision | Why this over the alternative |
|---|---|---|
| Rule file types | DOCX first, then PDF, Excel, HTML | DOCX parsing is the most predictable |
| Template types | fillable PDF, flat PDF, DOCX converted to PDF by staff | no office converter runs in the product |
| Chunking | heading chain, child about 350 tokens (max 512), parent section, whole tables, no overlap | a citation needs the clause and its headings |
| Embedding | `bge-m3` against `Qwen3-Embedding-0.6B`, local, 1,024 numbers; tie within 1 point picks `bge-m3` | open weights satisfy E1; our cases choose |
| Index | Postgres full-text plus pgvector with exact search | the corpus is small; exact search loses no recall |
| Chinese lexical search | **open** (decided after a language count) | Postgres full-text likely needs extra Chinese tokenising [M] |
| Fusion | 100 lexical and 100 vector candidates, reciprocal rank fusion (k = 60), top 5 returned | no score calibration between the two searches |
| Filters | organisation, body and version in SQL before any model sees text | a prompt instruction cannot stop leakage |
| Field values | fixed code registry, no model | the same records always give the same form |
| Map timing | built offline, approved, then read | no live retrieval on a product path (ADR-0003 section 5) |

**Folders:** `services/rag_api/` (`src/rag_api/{auth,privileged,forms,worker}`, `evaluation/` with `cases/` and `forms/gold/`), `lib/forms/`, `supabase/migrations/`, `docs/plans/rag/` (schema specs and hand-backs).

**Interfaces:** `Pipeline.run(case) -> Trace`; `FieldMap`, `GoldMap`, `PredictedMap`; database functions `rag_create_form_template`, `rag_add_form_field_citation`, `rag_review_form_item`, `rag_approve_form_map`; `resolveValues(...)`; `fillForm(...)`.

## 4. Evaluation harness (built first)

Two gold sets: retrieval cases (24 seed cases now, 200 or more frozen for Stage 6) and field maps (three templates, one of each type). An agent may draft a case or map. Only Ivan, or a reviewer Ivan names, approves it.

| Leg | Blocking now (must be 1.0) | Measured, no threshold yet |
|---|---|---|
| Retrieval (R2.5) | `source_location_present`, `citation_exact_match` | document and passage recall, precision, reciprocal rank, abstention, false-pass rate |
| Forms (R3.5, with a worked example) | `citation_verbatim`, `fill_exact_match` | `field_extraction_recall`, `field_map_accuracy`, `citation_coverage`, `citation_support_rate` |

- **Good enough for retrieval (provisional, Stage 6):** false-pass rate 0; passage recall at 5 at least 0.90; abstention specificity at least 0.85. Ivan approves the final numbers.
- **Good enough for forms:** every field of an approved map is staff-reviewed (the database enforces this) and `fill_exact_match` is 1.0. Draft-quality thresholds stay `pending_baseline` until the first three templates have been measured.
- **Regression:** each fixed defect adds a case. The runner exits 1 on a blocking failure. A changed chunker, model or parameter reruns the same cases.

## 5. Implementation sequence and first tickets

| Order | Ticket (card in R2.5 or R3.7) | Needs | Estimate (agent time, not measured) |
|---|---|---|---|
| 1 | B9-S2-A evaluation scaffold | nothing | 2 to 3 h |
| 2 | B9-F1-A forms migration and grant tests | nothing | about 2 h |
| 3 | B9-S2-C field model and field metrics | 1 | about 2 h |
| 4 | B9-F2-A template extraction and staff command line | 2, 3, and Ivan's go for the Python packages | about 3 h |
| 5 | B9-F3-A value resolvers and fill engine | 2, and Ivan's go for three npm packages | about 4 h |

Then: B9-S2-B when rule files arrive; B9-S2-D when template files arrive and ticket 4 is done; Stage 3 (lexical retrieval) on Ivan's go; staff citation linking (F4); remaining retrieval stages; model proposals (F5) only after calibration; the attendee screen (F6) on Ivan's go with the frontend design pipeline.

**Where a person decides:** Ivan supplies files; a reviewer approves cases and gold maps; staff approve each document version, field and citation, then the map; Ivan opens Stage 3 and F6 and approves gate numbers; the attendee approves each filled form.

## 6. Quality gates, failure modes and success metric

**Success for the v1 back end:** three templates have approved maps; each filled test form reads back exactly (`fill_exact_match` 1.0); each stored citation is verbatim (`citation_verbatim` 1.0); each field that needs a rule has an approved citation; baselines for draft quality are recorded.

| Risk | Control | Smallest end-to-end test |
|---|---|---|
| Another body's or organisation's rule is cited | database eligibility check | F1-A: cite a chunk of body Y on a body X template, expect refusal |
| A superseded rule is cited | same check at storing and at approval | F1-A: supersede the version, expect refusal |
| A superseded rule stays in an approved map | **no control yet** | decide at F6 (R3.9 item 8) |
| Wrong value on the form | registry plus read-back | F3-A tests 1 to 3: generate a PDF, fill, read back |
| Typed input replaces a record | resolver ignores it | F3-A test 6 |
| The body publishes a new template file | hash check | F3-A test 4: changed bytes, expect `template_mismatch` |
| Chinese text prints blank | reported as unfilled | F3-A test 4: Chinese name, expect `unsupported_characters` |
| A person reads another person's data | row-level security plus user filter | F3-A test 7 |
| A draft is taken as final | draft watermark; final only after approval (F6) | F3-A tests 1 and 2 |

**Gap:** no test yet runs from a stored approved map to a filled PDF. That join is built with F6. Until then F2 and F3 share one map shape.

## 7. Open questions

Full list with recommendations: R3.9. Not yet answered by any source:

1. Will each body accept a form filled by software, and what signature does it require? Ask the body before F6.
2. How good is machine field extraction on real body templates? Unknown until three templates are measured.
3. How should Chinese text be searched? Unknown until the corpus language count.
4. Which Allied Health boards will you supply? Only `PTB` has a body row today.

## START HERE FIRST

1. Create the two input folders (both are kept out of git):

```bash
mkdir -p /Users/ivan/Eventar/scratch-demo/rag-corpus /Users/ivan/Eventar/scratch-demo/rag-forms
```

2. Put rule documents in `rag-corpus` (at least one DOCX, plus the HKCP, MCHK and Allied Health manuals you have).
3. Put three official templates in `rag-forms`: one fillable PDF, one flat PDF, and one DOCX with a PDF copy of it.
4. Start two agents now, since neither needs files: card **B9-S2-A** and card **B9-F1-A**. Each reads rules R2.3, the R3.7 introduction and its own card. The plan files are not committed yet, so both run in the shared checkout (R3.9 item 10).
