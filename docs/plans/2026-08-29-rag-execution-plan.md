# RAG (B9) execution plan — 2026-08-29

_Governing spec: [2026-08-29-rag-guideline-v0.5.2.md](2026-08-29-rag-guideline-v0.5.2.md). Block admission: [../architecture/B9-admission-2026-08-29.md](../architecture/B9-admission-2026-08-29.md). Decisions Log: Q41 (draft at [decisions-Q41-draft-rag-adoption.md](decisions-Q41-draft-rag-adoption.md), pending vault paste)._

_This plan turns the guideline's nine stages into concrete Eventar-shaped work — files to touch, migrations to write, gates to pass, and what to hand to which agent. **Nothing here is on the current MVP week's critical path.** Kick-off waits on Stage-10.4/10.9 close plus the pre-work below._

## Revision R1 — 2026-11-16 (draft, awaiting Ivan's review)

_Scope set by Ivan, 2026-11-16: revise this plan in place; borrow patterns from ragflow, do not run it; cluster with e-means, never k-means, and only where evaluation shows a gain; this session produces a plan only. No code, no migration, no change of active phase. Every changed passage below is marked **R1**. Sources and numbers: `.claude/skills/rag-engine-planning/references/rag-state-of-art-2026-11.md`, plus the two research reports summarised in "R1 evidence" at the end of this file._

**What R1 changes, in one screen**

| # | Change | Where | Status |
|---|---|---|---|
| R1-a | Chunker borrows ragflow's `laws` hierarchy merge: every child chunk carries its full heading chain. The chain feeds the deterministic contextual header. | Stage 3 | In plan |
| R1-b | Gold set gains four strata and two metrics. Zero-result queries are never dropped from scoring. | Stage 2 | In plan |
| R1-c | Vector search is exact (no ANN index) for this corpus size. | Stage 4 | In plan |
| R1-d | Reranker evaluation becomes expected, not optional. | Stage 7 | In plan |
| R1-e | Clustering has three named roles, each with an entry trigger. e-means is the only permitted algorithm. | New section "Clustering (e-means)" | In plan |
| R1-f | Verbatim-evidence check added to the gate. | Stage 3 | In plan |
| R1-g | Decision record number corrected: vault Q41 is taken; RAG adoption takes the next free number, Q53. | Pre-work P2 | In plan |
| D1–D5 | Five changes that touch the governing guideline. | "R1 flagged decisions" | **Ruled 2026-11-16 (Ivan): all five recommendations accepted** |

**Revision R2 — 2026-11-16, same day.** A cross-check against ADR-0003 and Decisions Log Q48 found four conflicts with the guideline. Ivan ruled on all four. R2 reverses D3, adds a digest stage, narrows who may query, and lets Stages 1 and 2 start now. **Where R2 and an older passage of this file disagree, R2 wins.** Rulings, fixed parameters and the agent cards are in "Revision R2" near the end of this file. Agents: start there.

**Revision R3 — 2026-11-29. The primary v1 target is now official-form fill.** Where R3 and an older passage disagree, R3 wins. The goal, new stage order, agent cards and open items are in "Revision R3". Agents: start there, then read the R2 parts your card names. Short version: [v0.1 brief](2026-11-29-rag-execution-plan-v0.1-brief.md).

**What R1 does not change**: the block (B9), the boundary (no B3 write, no generation in Phase 1), the security design (Hard Rule 11 matrix with `42501` tests, forwarded JWT, privileged client confined to `services/rag_api/privileged/`), the stage count, and the kick-off gate.

## The five running invariants

Every stage below closes only when all five gates pass on a clean local stack:

1. `pnpm exec tsc --noEmit` clean.
2. `pnpm exec eslint .` — 0 errors (existing 5–10 pre-existing `devEmailStub` warnings tolerated).
3. `pnpm exec vitest run` — full suite green.
4. `pnpm exec next build` — 25+ routes, no build errors.
5. `pnpm test:rls` — 201/201+ against the local Supabase stack (never the Seoul production project; `.env.local` currently points at Seoul, so re-point via `scripts/demo/dev-local.sh` before any `test:rls` run).

Plus the RAG-specific additions:

6. `pytest services/rag_api/tests -q` — Python unit + integration green.
7. Architecture import-boundary test green (retrieval routers cannot import the privileged client).
8. `scripts/ci/replay-and-verify.sh` — replay-from-zero PASS with both hash chains clean and zero probe residue.

And every "shipped" claim runs the three-lens phase-completion protocol from `~/.claude/CLAUDE.md`: dev-lens agent + user-lens agent (SEPARATE agents) + backtest against real DB.

## Pre-work (before any Stage-1 code)

None of these are code. All are blockers on the container host or on documentation:

- **P1. Container host account.** Pick Railway or Fly.io (per guideline §2.5 item 5). Create the account, set up a project, note the region (Singapore/Tokyo preferred for latency + PDPO alignment). Record in the external processor register (§6.7 of the guideline).
- **P2. Vault paste of Q41.** Copy [decisions-Q41-draft-rag-adoption.md](decisions-Q41-draft-rag-adoption.md) into vault `02 — Decisions Log.md` under the next free Q. Bump Q-number if Q41 is taken.
  - **R1:** Q41 is taken (vault Q41 = Core-UX design round, 2026-10-01). The vault's highest entry on 2026-11-16 is Q52, so RAG adoption is **Q53**. **Done: pasted into the vault 2026-11-16.** In-repo references that still say "Q41" for RAG adoption: this file, the guideline (lines 4, 409, 1012–1074), `B9-admission-2026-08-29.md`, `BLOCK-ARCHITECTURE.md:50`. Each of those files now carries a note that "Q41" means Q53; the old text is left in place.
- **P3. Vault RAG note.** Paste [vault-updates-2026-08-29.md](vault-updates-2026-08-29.md) content into the vault (four notes touched).
- **P4. Supabase pg_cron availability check.** Confirm pg_cron is enabled on the target project. Local stack: `create extension if not exists pg_cron;` If enabling requires a Supabase-paid tier that Eventar isn't on yet, that's a purchase decision — flag before Stage 1.
- **P5. pgvector availability check.** Same as P4 but for pgvector. Should be trivially available on Supabase.

- **P6 (R1). Corpus language count.** Count Traditional Chinese content in the Phase-1 corpus (pages or characters per document). Postgres `tsvector` has no Chinese word parser, so any non-trivial share triggers flagged decision D5 before Stage 3. Half an hour once the first documents are in hand.

Estimated pre-work effort: **1 day of Ivan-time** (all decisions + a few CLI checks).

## Stage 1 — security + schema foundation

**Goal**: security controls and every audited-mutation table exist and pass their negative tests. Not a byte of retrieval logic yet.

**R2: the cards B9-S1-A and B9-S1-B in "Revision R2" replace the deliverables list below.** Three things in the list below are wrong today: the migration timestamps `20261101…` are older than the newest migration (`20261114140000`); `pg_cron` is no longer used; and the Next.js Server Action is removed from Stage 1.

**Deliverables**:
- `services/rag_api/` directory tree:
  - `services/rag_api/pyproject.toml` (uv-locked)
  - `services/rag_api/Dockerfile`
  - `services/rag_api/src/rag_api/main.py` (FastAPI app with `/health` only for this stage)
  - `services/rag_api/src/rag_api/auth/` — JWT verify + membership resolve + role authorise (matches [lib/auth.ts](../../lib/auth.ts) semantics)
  - `services/rag_api/src/rag_api/privileged/` — service-role client isolated in its own module
  - `services/rag_api/src/rag_api/user_scoped/` — anon-key + forwarded-JWT client for RLS-scoped reads
  - `services/rag_api/tests/` — pytest fixtures + a two-organisation security fixture mirroring `tests/helpers/`
- New Next.js Server Action `/app/rag/actions.ts` (or similar) fronting the FastAPI `/health` call, gated by `withSecurity()`.
- Migrations under `supabase/migrations/` (timestamps `20261101xxxxxx`):
  - `20261101000000_rag_init_extensions.sql` — `create extension if not exists vector; create extension if not exists pg_cron;`
  - `20261101010000_rag_schema_core.sql` — `documents`, `document_versions`, `document_relationships`, `document_approvals`
  - `20261101020000_rag_schema_processing.sql` — `processing_jobs`, `parse_runs`, `parsed_elements`, `chunks`
  - `20261101030000_rag_schema_indexes.sql` — `embedding_indexes`, `retrieval_index_assignments` (per-index embedding tables come at Stage 4)
  - `20261101040000_rag_schema_pinning.sql` — `pack_versions`, `pack_sources`, `pack_source_passages`
  - `20261101050000_rag_schema_evaluation.sql` — `evaluation_cases`, `retrieval_traces`
  - `20261101060000_rag_grants_rls.sql` — RLS policies + Hard Rule 11 grant matrix (`REVOKE INSERT/UPDATE/DELETE ... FROM public, anon, authenticated, service_role` for each of the seven audited-mutation tables)
  - `20261101070000_rag_definer_functions.sql` — `SECURITY DEFINER` functions that are the only write path to audited-mutation tables (mirror the `record_credit_entry`/`write_audit_event` pattern already in the repo)
- New TS test suite `tests/rls/rag_audited_table_writes.rls.test.ts` — a table-per-row assertion of the grant matrix for all seven audited RAG tables (SQLSTATE `42501` on every forbidden direct write; positive round-trip for any retained grant per `tests/rls/audited_table_writes.rls.test.ts` precedent).

**Tests** (all must pass):
- Python unit: JWT verify, membership resolve, authorisation decisions per role.
- Python integration: two-organisation fixture confirms `organisation_a` cannot read `organisation_b` rows through the user-scoped client.
- Python architecture: `tests/rag/import_boundary_test.py` fails CI if any file under `src/rag_api/routers/` imports from `src/rag_api/privileged/`.
- TS RLS: `rag_audited_table_writes.rls.test.ts` green.
- Replay-and-verify PASS.

**Gates**: five running invariants + gates 6–8. Full phase-completion protocol.

**Estimated effort**: **7–10 days** (first Python in the repo, first pgvector migration, first `_rag_*` test suite — pace-setter cost).

**Dependencies**: P1, P4, P5.

## Stage 2 — evaluation foundation

**Goal**: the empty scaffolding for measurement — no cases yet, just the structure to add them.

**R2: cards B9-S2-A and B9-S2-B in "Revision R2" replace the deliverables, the "R1 additions" and the tests below.** In particular the runner's arguments, the case format and the definition of citation exact-match are the ones in R2.5.

**Deliverables**:
- `services/rag_api/evaluation/` directory:
  - `cases/development/` (empty), `cases/frozen_validation/` (empty), `cases/security/` (empty), `cases/regression/` (empty)
  - `metrics/registry.py` — metric formula register per guideline §12.4 (Document Recall @k, Passage Recall @k, Passage Precision @k, etc.). Each metric declares `pending_baseline` threshold.
  - `runner.py` — takes a partition name + a pipeline_version, emits a JSON report.
- Seed 20–30 development cases (P3 for guidance — Ivan or a delegated author writes them based on the HKAM Guide to CPD / HKCP CPD Manual if available, or a public alternative).
- `docs/plans/rag-evaluation-cases-seed.md` — table of seed cases with expected sources + passages + answerability. This is where authoring effort actually lives.

**R1 additions**:
- Seed cases cover four more strata from day one: unanswerable (the gate must fail), table lookup (an exact value from a table cell), multi-section (evidence in two or more sections), and Traditional Chinese queries if P6 finds Chinese content.
- Two more metrics in `metrics/registry.py`: gate false-pass rate (a fail-expected case that passes) and citation exact-match (the returned span equals the expected passage span). A wrong pass is the worst outcome for this service, so false-pass rate is the headline number.
- Scoring rule: a query that returns nothing scores zero. It is never removed from the set. (ragflow's `rag/benchmark.py` deletes such queries, which inflates its recall. Do not copy that.)
- Cases are written by a person against real passages. Synthetic cases are allowed only as a supplement and are hand-checked, because generated questions copy the generator's wording and inflate scores.
- Size guide from current practice: 50–100 cases give a useful signal; 200–300 labelled query/passage pairs give trustworthy recall@k. The Stage-6 frozen set aims for the upper range.

**Tests**:
- Python unit: each metric formula returns the correct value on a hand-crafted trace.
- Integration: `runner.py` executes end-to-end against the seed set, produces the report, exits 0.

**Gates**: five + 6–7. Phase-completion protocol.

**Estimated effort**: **3–5 days** for the scaffolding + runner. Case authoring is separate work — **1 day per 10 well-written cases** with real regulator content, more if we're writing them against synthetic content.

**Dependencies**: Stage 1 (schema exists). Real cases depend on the corpus arriving (see Stage 5).

## Stage 3 — one format end-to-end (FTS-only)

**Goal**: prove the full path — register → job → parse → chunk → FTS retrieve → gate → return — before adding embeddings or every parser. **Only ONE format** in this stage.

**R2: "Revision R2 → R2.6, Stage 3" governs.** Superseded in the list below: the `pg_cron` job (the worker polls), the Next.js Server Action (none in Stage 3), and the backtest through Next.js (the backtest calls FastAPI directly with a real local token).

**Deliverables**:
- Pick the format: recommend **DOCX** because python-docx is the most predictable parser and we can hand-craft an evaluation-friendly source. PDF has the bake-off cost. Excel and HTML both have edge cases that pull attention off the pipeline shape.
- `services/rag_api/src/rag_api/parsers/docx.py` — python-docx-based parser adapter conforming to the common parser interface (§10 of the guideline). Writes `parse_runs` + `parsed_elements`.
- `services/rag_api/src/rag_api/chunkers/hierarchical.py` — parent/child chunking per guideline §11. Writes `chunks` referencing the approved `parse_runs.id`. Contextual header for `text_for_embedding` uses only approved metadata.
- `services/rag_api/src/rag_api/retrievers/fts.py` — Postgres FTS candidate retrieval, RLS-scoped.
- `services/rag_api/src/rag_api/gate.py` — the nine-stage gate per guideline §10.
- `services/rag_api/src/rag_api/routers/documents.py` — `POST /documents`, `POST /documents/{id}/processing_jobs`, `GET /processing_jobs/{id}`, `POST /processing_jobs/{id}/retry`, `POST /processing_jobs/{id}/cancel`.
- `services/rag_api/src/rag_api/routers/retrieve.py` — `POST /retrieve` returning the guideline §11 response contract.
- `services/rag_api/src/rag_api/worker.py` — polls `processing_jobs` via the transactional claim (`FOR UPDATE SKIP LOCKED`), runs the offline pipeline.
- A `set_processing_job_claimed(...)` `SECURITY DEFINER` function + a pg_cron job that pokes the worker on a short interval.
- Next.js Server Action `app/rag/retrieve/actions.ts` fronting `POST /retrieve`, gated by `withSecurity()`.

**R1 additions** (patterns read from ragflow source, Apache-2.0; re-implemented here, no ragflow code or service is added):
- **Heading chain per chunk (R1-a).** `chunkers/hierarchical.py` follows the idea of ragflow's `hierarchical_merge` (`rag/nlp/__init__.py`, v0.20.5): detect the document's numbering family, bind each leaf to its nearest preceding ancestor at every level, and store the chain in `chunks.section_path`. The deterministic contextual header in `text_for_embedding` is that chain plus approved metadata (body, document title, version, effective date). This gives most of the benefit of "contextual retrieval" while `chunks.text` stays untouched, as guideline §7.8 requires.
- **Own numbering patterns.** ragflow's English patterns stop at PART / Chapter / Section / Article and `N.N.N`. HK regulator manuals need their own set (for example `Appendix A`, `Schedule 1`, `(a)(i)`, and `第N條`). The pattern set is a versioned constant; a change is a chunker version change.
- **Front-matter hygiene.** Drop the table of contents before chunking and ignore dot-leader lines (`1.2 ..... 14`). Drop running headers and footers. Each rule records what it removed in `parse_runs`, so nothing disappears silently (Rule 12).
- **Tables stay whole.** A table is one chunk with its caption and header row, `is_table = true`. Stage 5 extends this to PDF and Excel.
- **Source position on every chunk.** `page_start`, `page_end` and `location` are filled for every chunk at write time. A passing result with no `source_location` is already a hard fail (guideline §10.4 item 8).
- **Verbatim-evidence check (R1-f).** Before the gate returns `pass`, each returned passage is compared byte-for-byte with `chunks.text` at its stored `character_start`/`character_end`, and `content_sha256` is re-verified. A mismatch is a hard fail with its own reason code. This is deterministic code, not a model.
- **Deterministic query expansion only.** The approved synonym list (guideline §5.2) gains two maintained glossaries: body names and acronyms, and English ↔ Traditional Chinese term pairs. No LLM query rewriting and no hypothetical-document expansion: published evidence shows the latter helps mainly where the model already knows the answer, which is not the case for HK regulator text.

**Tests**:
- Unit: parser adapter, chunker, gate logic.
- Unit (R1): heading-chain binding on a fixture with skipped levels; contents-table removal; verbatim-evidence check fails on a one-character change.
- Integration: register a DOCX → job runs → chunks exist → FTS retrieval returns them → gate passes → response contract validated.
- Cancellation: `POST /cancel` mid-stage results in `cancelled` without partial artefacts.
- Recovery: kill the worker mid-run, restart, verify no duplicate active chunks.
- Security: two-organisation retrieval — organisation A never sees organisation B's chunks.
- Backtest: run the full Next.js → Server Action → FastAPI → Postgres path with a real Supabase JWT. Verify the response, query `retrieval_traces` back, assert `resolved_organisation_scope` matches.

**Gates**: five + 6–8. Phase-completion protocol with all three lenses.

**Estimated effort (R1)**: **12–18 days** (was 10–15; the hierarchy chunker and its pattern set add 2–3 days) — the pipeline is small but every component is new, and this is the stage where cross-block reads first bite (if the retrieve router needs event/registry context it must go through B1/B2 definer functions per BLOCK-ARCHITECTURE fitting rule 2).

**Dependencies**: Stages 1 + 2. Enough of the seed case set to run one meaningful evaluation.

## Stage 4 — embedding + hybrid retrieval

> **R5 (2026-12-10):** cards in "Revision R5". The migration name below is replaced by four migrations (one per index), and there is no worker embedding stage in Stage 4.

**Goal**: candidate embedding index + vector retrieval + RRF fusion + activation flow + rollback proof.

**Deliverables**:
- Migration `20261102000000_rag_first_embedding_table.sql` — creates the first per-index embedding table (e.g. `emb_<uuid_prefix>`) per guideline §7.10. Named by controlled convention, never interpolated from user input.
- `services/rag_api/src/rag_api/embedders/` — embedding provider adapter (starts as a mock; real provider decided post-bake-off).
- `services/rag_api/src/rag_api/retrievers/vector.py` — pgvector KNN retrieval.
- `services/rag_api/src/rag_api/retrievers/fusion.py` — RRF fusion per guideline §14.1.
- `services/rag_api/src/rag_api/indexes/activate.py` — the atomic pointer-swap in `retrieval_index_assignments`. Rollback is the same code with the previous approved index.
- Extend the Server Action + `POST /retrieve` to use hybrid retrieval when an active embedding index exists.

**R1 additions**:
- **Exact search, no ANN index (R1-c).** The Phase-1 corpus is thousands of chunks. pgvector with no index scans every row and returns perfect recall, in milliseconds at this size. This is the baseline answer to guideline §2.5 item 6 ("vector index type and parameters"). It also removes the pgvector dimension limit (2,000 for `vector`, 4,000 for `halfvec`) from the embedding bake-off. `ivfflat` is excluded outright: its lists are trained with k-means inside pgvector, which cannot be replaced. If an index is ever needed, it is HNSW, and that is a material pipeline change (guideline line 1001).
- **R2: both bake-off candidates are local, open-weight and multilingual** (fixed in "Revision R2 → Fixed parameters"). No hosted provider. The bake-off must score the Traditional Chinese stratum separately if P6 found Chinese content. Public leaderboards are mostly Simplified Chinese; no Traditional Chinese evidence was found for any model.
- **Candidate ceiling.** Retain the top 50–150 fused candidates so the Stage-7 reranker has room to work.

**Tests**:
- Unit: RRF math.
- Integration: build a candidate index → reconcile chunk count == embedding count → activate → retrieve returns higher-quality results than FTS-only on the seed set → rollback swaps back.
- Rollback backtest: activate index A → run 5 retrievals → activate index B → run 5 retrievals → rollback to A → verify `retrieval_traces.pipeline_versions.embedding_index` matches the restored version.

**Gates**: five + 6–8. Phase-completion protocol.

**Estimated effort**: **5–7 days** for the pipeline + activation, plus **1–2 weeks** for the embedding provider bake-off (open-ended — a data-boundary decision blocks it).

**Dependencies**: Stage 3 shipped. Embedding provider decision (Decisions Log entry required per guideline §6.7).

## Stage 5 — remaining formats, one at a time

**Goal**: add PDF (bake-off), Excel (dual-load), static HTML. Each format is its own slice with its own three-lens review.

**Deliverables** (per format):
- Parser adapter under `services/rag_api/src/rag_api/parsers/`.
- Parser QC checks per guideline §3.3.
- Bake-off record where relevant (PDF: Docling vs Unstructured — the winner recorded on `parse_runs.parser_name`).
- Regression cases added to `evaluation/cases/regression/`.

**Order**:
1. **PDF** first — highest value (regulator manuals are usually PDF). Bake-off adds cost but this stage's value is real.
2. **Excel** — the HKAM cycle-return format that Colleges send. Dual formula/cached-value load is the tricky bit.
3. **Static HTML** — lowest risk, useful for online regulator content saved to disk.

**R1 additions**:
- **PDF tables.** Keep each table as one chunk, stored as HTML with row and column spans, with its caption. Index a tag-stripped copy for lexical search. Hand-check every table in the Phase-1 corpus; the corpus is small enough.
- **PDF positions.** Carry page and bounding box from the parser through to `chunks.location`, so a citation can highlight the source region.
- **Excel.** One chunk per row as `column: value` pairs, with merged and multi-level headers inherited down to each row (ragflow `table` template pattern). This sits beside the formula/cached-value dual load, not in place of it.
- **Bake-off candidates (D4, ruled 2026-11-16).** Three: Docling, Unstructured, MinerU pipeline. The judge is our own files, not a public benchmark.

**Tests** (per format):
- Parser adapter unit tests.
- Real-file integration tests using fixtures under `services/rag_api/tests/fixtures/<format>/`.
- Regression test for every known-defect fixture.

**Gates**: five + 6–8 per format. Phase-completion protocol per format.

**Estimated effort**: **5–8 days per format** including the bake-off for PDF.

**Dependencies**: Stage 4 shipped. Real regulator files for each format (P3 covers HKCP manual availability).

## Stage 6 — gate calibration

**Goal**: turn `pending_baseline` thresholds into approved numbers.

**Deliverables**:
- Expanded evaluation cases per guideline §12.3 stratification: answerable + unanswerable, temporal + supersession, exact-value + table, single-source + multi-source.
- Model-specific + query-class-specific + version-tagged score thresholds recorded in a new `services/rag_api/gate/thresholds.yaml` (or equivalent).
- Frozen validation set locked, versioned, and stored under `evaluation/cases/frozen_validation/`.

**Tests**:
- Answerable cases pass, unanswerable cases fail-closed with the right reason codes.
- Threshold changes require a new `gate_version` + a re-run of the frozen validation set.

**Gates**: five + 6–7. Phase-completion protocol.

**Estimated effort**: **7–10 days** of iterative measurement + calibration.

**Dependencies**: Stage 4 shipped (embeddings needed for score thresholds).

## Stage 7 — reranker evaluation (R1: expected, was optional)

**Goal**: decide whether a reranker is worth adding.

**R1**: plan for this stage to run. A cross-encoder reranker over fused candidates is the largest measured gain in current evidence (Anthropic 2024-09: retrieval failure 2.9% → 1.9% on top of contextual hybrid; ViDoRe V3, 2026-01: +13.2 nDCG@10). Skip it only if Stage 6 shows recall and false-pass rate already at target. Ruled 2026-11-16: this stage runs **before** Stage 6 (D2). The reranker is a **local open-weight model** (R2 ruling E1; D3 reversed). Dependencies become: Stage 5 and the gold set. Candidates and the adoption rule are fixed in "Revision R2 → Fixed parameters".

**Deliverables**:
- ~~Only run if Stage 6 error analysis identifies a material retrieval problem a reranker could plausibly fix.~~ (replaced by the R1 note above)
- If run: candidate rerankers (Cohere / open-source cross-encoder / etc.) evaluated on the same corpus + gold cases per guideline §15.
- Decisions Log entry for whichever is picked (or "no reranker" if none picked).

**Tests**:
- Same evaluation harness, plus the rerank-precision metric.

**Gates**: five + 6–7.

**Estimated effort**: **5–10 days** if we run it. Zero if we don't.

**Dependencies**: Stage 6. Data-boundary approval for any external reranker.

## Stage 8 — observability evaluation

**Goal**: decide whether internal `retrieval_traces` are enough, or an external platform (Langfuse, Helicone, etc.) is worth adding.

**Deliverables**:
- Only run after internal traces are stable and data-boundary approved.
- If run: candidate platforms evaluated per guideline §6.7 register criteria.

**Tests**:
- Redaction correctness for anything shipped externally.

**Gates**: five + 6–8.

**Estimated effort**: **3–7 days** if run.

**Dependencies**: Stage 6. Data-boundary approval.

## Stage 9 — production release

**Goal**: pass the fifteen-item release gate (§3.5 of the guideline) and go live.

**Deliverables**:
- `docs/runbooks/rag.md` — incident procedure, escalation, rollback steps.
- Backup + restoration procedure documented and rehearsed.
- Production configuration in the container host (secrets in the host's secret store, not the repo).
- Final activation of the approved embedding index.
- A `credit_ledger`-untouched proof (a DB-level query showing the RAG deploy wrote nothing into B3 tables), captured in the release evidence directory.

**Tests**:
- Everything above, run against the production stack in a rehearsal window.
- Backtest: end-to-end retrieval through the real Next.js → FastAPI → production Supabase path with a real JWT.

**Gates**: all fifteen items of §3.5 green + full phase-completion protocol.

**Estimated effort**: **3–5 days** of release hygiene, plus rehearsal time.

**Dependencies**: Stage 6 (thresholds locked). Real container host provisioned + credentials rotated. Vault paste of Q41 completed.

## Clustering (e-means) — R1-e

**Rule**: the only clustering algorithm in this service is e-means (arXiv 2611.09501, Meta FAIR, 2026-11-06; `faiss.contrib.e_means`, shipped in `faiss-cpu` 1.16.0). k-means is never written into code, tests or plans. A one-line CI check greps `services/rag_api/` for `KMeans|kmeans` and fails on a hit.

**What e-means is, plainly**: it minimises the same objective as k-means, with EMA mini-batch updates. Its published gain is speed at large scale (the authors report Lloyd's 25-epoch loss reached in 1.4–2.6 epochs). It does not by itself raise retrieval accuracy. It needs `k` chosen in advance. It is a v1 preprint with no independent replication yet. On a few thousand chunks its speed gain is not measurable. So the choice of e-means is safe, and the choice of *whether to cluster at all* is the one that needs evidence.

**No clustering step is in Stages 1–9 by default.** A step enters only through one of three named roles, each with a trigger:

| Role | What it would do | Entry trigger | Evidence today |
|---|---|---|---|
| **C1. Corpus analysis (offline)** | Cluster chunk embeddings to (a) sample gold cases evenly across topics and (b) group near-identical passages across document versions for `version_comparison`. Never on the query path. | Stage 2 or 6, if the gold set is found to be lopsided, or Stage 6 if version-comparison cases miss paired passages. | Low risk: output is a worklist for a person. Most likely first use. |
| **C2. Summary tree (steering only)** | RAPTOR-style: cluster chunks, summarise each cluster, search summaries, then expand to member chunks. Summaries are stored in their own table, never in `chunks.text`, and are never returned as evidence. | Stage 6 error analysis shows a class of `checklist` / `comparison` questions that still fail on recall after hybrid + rerank. | Against, for exact lookup: RAPTOR scores below plain dense retrieval on NQ and MuSiQue (HippoRAG 2 paper, Table 2). RAPTOR's own ablation shows clustering beating contiguous grouping by 0.8 points. ragflow removed UMAP + GMM clustering and now cuts contiguous runs in document order. Also needs flagged decision D1, because summaries are machine text. |
| **C3. IVF centroid training** | Train the coarse centroids of a faiss IVF index. | Corpus above roughly 1 million vectors. | Not in this plan. Exact search covers Phase 1 (R1-c). |

**Admission rule for any role**: a written hypothesis, a run on the frozen validation set before and after, and acceptance only if the target metric improves without raising false-pass rate. A step that fails this is removed, not kept "for later".

**Implementation notes, for when a role is admitted**: `faiss-cpu` is pinned at 1.16.0 or later and added to `pyproject.toml` only then. Use `NumpyEmeans(d, k)` with `spherical=True` for cosine embeddings and a fixed `seed`. Choose `k` by a small sweep scored on the gold set, and record `k`, seed and faiss version on the artefact. Labels returned by `train()` come from the last pass; call `assign()` for final labels. Before first use, confirm the 1.16.0 wheel contains `faiss/contrib/e_means` (the release notes say so; the wheel itself was not opened).

## R1 flagged decisions (ruled 2026-11-16 — Ivan accepted all five recommendations)

**Rulings, as they now bind the stages:**
- **D1 — not now.** No LLM-written chunk context. The deterministic heading-chain header ships. Re-open only on Stage-6 evidence.
- **D2 — yes.** Run order after Stage 5 is **7 → 6 → 8 → 9**. Stage numbers keep their names. Stage 7 now depends on Stage 5 and the gold set, not on Stage 6; Stage 6 depends on Stage 7's outcome. This amends the guideline's §16 stage order.
- **D3 — REVERSED by R2 ruling E1 (same day).** ~~Hosted reranker, public regulator documents only.~~ The recommendation was made without reading ADR-0003 §5, which requires local models. The reranker is local. See "Revision R2".
- **D4 — MinerU pipeline joins the PDF bake-off** beside Docling and Unstructured (Stage 5). This amends guideline §2.4 item 7. No vision-model parser; "OCR execution deferred" stands.
- **D5 — decide after P6.** No lexical-engine change until the corpus language count exists.

The two guideline amendments (D2, D4) are carried in the decision draft and applied to the guideline text as v0.5.3 in the same sweep as the Q-number correction (P2).

The table below is the record of what was asked and why. Recommendation first.

| # | Question | Recommendation | Why | Cost of the alternative |
|---|---|---|---|---|
| **D1** | May an LLM write a short context sentence per chunk, stored in a separate column and used only for embedding and lexical search? Guideline §7.8 says the header comes only from approved metadata. | **Not now.** Ship the deterministic heading-chain header (R1-a) first. Re-open only if Stage 6 shows recall misses that a context sentence would fix. | Measured gain is large (retrieval failure 5.7% → 3.7% with contextual embeddings, → 2.9% with contextual lexical; Anthropic, 2024-09). But much of that gain comes from restoring document and section context, which the heading chain already supplies deterministically. | Allowing it now: one LLM call per chunk at ingest (small), a new external processor entry, and machine text inside the retrieval path that must be proven never to leak into evidence. |
| **D2** | Run order: reranker evaluation (Stage 7) before gate calibration (Stage 6)? | **Yes: 5 → 7 → 6.** | Guideline §10.3 item 5 requires thresholds to be re-calibrated after a reranker change. Calibrating first means doing Stage 6 twice (7–10 days each). | Keeping 5 → 6 → 7: a second calibration pass if a reranker is adopted. |
| **D3** | Where does the reranker run? Guideline §2.6 item 5 excludes self-hosted models in Phase 1; a hosted one is a new external processor. | **Hosted, for public regulator documents only**, with its Decisions Log entry and register row. Revisit self-hosting when non-public content (accreditation letters) is in scope. | Phase-1 `body_rule_source` documents are public, so the data-boundary risk of a hosted call is low. Self-hosting adds a model server to a service that has no GPU host. | Self-hosted now: lifts §2.6 item 5, adds hosting cost and an ops surface. No reranker: gives up the largest measured gain. |
| **D4** | Widen the PDF bake-off beyond Docling and Unstructured? | **Add one layout-model candidate (MinerU pipeline)** and keep the bake-off on our own files as the judge. | Neither named candidate has a score on OmniDocBench v1.6. MinerU's pipeline scores 86.47 there; vision-model parsers score 92–97 but are self-reported. Regulator manuals are table-heavy. | Staying with two candidates: cheaper bake-off, risk of picking the better of two weak table parsers. Adding a vision-model parser as well: touches the "OCR execution deferred" line (§2.6 item 10) and the self-hosting exclusion. |
| **D5** | Lexical search for Traditional Chinese, if P6 finds Chinese content. | **Decide after P6.** If Chinese is under a few percent, keep `tsvector` and rely on the vector leg plus the EN ↔ 繁中 glossary. Otherwise evaluate PGroonga, which Supabase offers. | `tsvector` cannot segment Chinese. True-BM25 extensions with Chinese support exist (`pg_textsearch` with zhparser) but no evidence was found that hosted Supabase offers them. | PGroonga: a second lexical engine and a material pipeline change. Doing nothing with real Chinese content: the lexical leg is blind for those queries. |

## R1 — deliberately not adopted

- **Running ragflow** (whole, or as a parsing box). Version 1.0.0 is a Go service that needs Elasticsearch or Infinity, MySQL, MinIO, NATS and kvrocks. Tenancy, RLS and audit would live outside Supabase.
- **ragflow's retrieval scoring.** Its fusion weights are fixed (0.05 text / 0.95 vector at the store, then 0.7 token / 0.3 vector at re-scoring) and its token score is not BM25. RRF stays the baseline.
- **ragflow's automatic loosening on zero results** (`min_match` 0.3 → 0.1). It trades precision for an answer; this service prefers a clean gate failure.
- **Graph RAG, LightRAG, agentic retrieval, hypothetical-document expansion, visual-page retrieval.** Out of Phase 1 by guideline §2.6, and current evidence does not favour them for exact lookup on a small corpus.
- **LLM sufficiency judges and per-claim entailment checks.** These belong to a future generation phase. Published checkers reach about 75–77% balanced accuracy, too weak to be a sole gate. Phase 1 returns passages, not claims.

## Revision R2 — rulings, fixed parameters and agent cards (2026-11-16)

### R2.1 Rulings (Ivan, 2026-11-16)

| # | Conflict | Ruling | What it changes |
|---|---|---|---|
| **E1** | Models: ADR-0003 §5 (local, no external model input) vs guideline §2.6 item 5 (no self-hosted models) | **Local only.** | Embedding and reranker are open-weight models run inside our own worker and API. No vendor entry. D3 reversed. Guideline §2.6 item 5 reversed. |
| **E2** | Who may query: ADR-0003 (no live RAG on a product path) vs guideline §4.3 (organiser lookup) | **Staff workbench only.** | Only `eventar_staff` and `body_admin` (own body) may read B9 data or call `/retrieve`. `organiser_admin`, `organiser_member` and `auditor` get nothing. |
| **E3** | Digest: Q48 (B9 is an LLM document digest) vs guideline (no generation in Phase 1) | **Digest after gate calibration.** | New Stage D after Stage 6. Retrieval is built and measured first. |
| **E4** | Start: plan (after Stage 10.4/10.9 and Q26) vs Q48 (inside Stage 12, per partner) | **Foundation now.** | Stages 1 and 2 may start now, in parallel with Stage 8, on public HKCP and MCHK documents. Stage 3 onward waits for Ivan's go. |

**Precedence for any later conflict:** this R2 section → ADR-0003 and Q48 → guideline (now v0.5.3, amendment block at its top) → older text in this file. If two of these still disagree, stop and write `STATUS: BLOCKED`; do not pick one.

**ragflow:** Ivan chose "borrow patterns". ADR-0003 also permits running ragflow as a self-hosted offline batch box. That option is not taken. No ragflow code, container or dependency enters the repo.

### R2.2 Stage map and start conditions

R3: the order below is replaced by R3.6. Stages 3 to 9 keep their content; stages D and WB move after the attendee form screen.

| Stage | Content | May start when | Cards |
|---|---|---|---|
| Pre-work | P2, P6 (P1 moves to before Stage 9; P4 dropped; P5 closed) | now | B9-P |
| 1 | Schema, grants, RLS, Python skeleton, auth | now | B9-S1-A, B9-S1-B |
| 2 | Evaluation scaffold and seed cases | S1-A and S1-B are DONE | B9-S2-A, B9-S2-B |
| 3 | One format end to end, lexical only | Ivan's go, and S2 DONE | parameters fixed in R2.6; cards written at S2 hand-back |
| 4 | Local embedding, hybrid | Stage 3 DONE, and Ivan's go to download model weights | parameters fixed in R2.6 |
| 5 | PDF, Excel, HTML | Stage 4 DONE | parameters fixed in R2.6 |
| 7 | Reranker evaluation | Stage 5 DONE | parameters fixed in R2.6 |
| 6 | Gate calibration | Stage 7 DONE | targets in R2.6, Ivan approves the numbers |
| D | Document digest | Stage 6 DONE | outline in R2.7 |
| WB | Staff workbench page | Stage 6 DONE, and Ivan's rulings W1 and W2 (R2.8) | none yet (design card) |
| 8 | Observability | merged into Stage 9: internal traces only, no external platform (E1) | none |
| 9 | Release | Stages D and WB DONE, P1 done | none yet |

P4 (pg_cron) is dropped: the worker polls the database (R2.6). P5 is closed for the local stack: `vector` 0.8.2 is available on local Postgres 17.6 (checked 2026-11-16 by query). `pgroonga` 3.2.5 is also available locally, which matters only if P6 finds Chinese content.

### R2.3 Rules for every B9 agent

**Read first, in this order:** repo `CLAUDE.md`; `AGENTS.md`; `docs/plans/2026-10-11-mvp-execution-plan.md` §4 ("Rules for every agent": it binds here in full, including the Never list, the local environment, locks, tests-first and the hand-back format); this R2 section; your card; the guideline sections your card names. `superpowers:*` skills are not used: this is ongoing-project work.

**B9 additions to that contract:**
1. Hand-back file: `docs/plans/rag/<CARD-ID>.md`, same format. Add one line: `Python gates: pytest <passed/failed/skipped>`.
2. Never run `scripts/ci/replay-and-verify.sh` locally. It calls `supabase db reset`, which is forbidden on the shared stack. CI runs it. Locally, apply migrations with `supabase migration up --local` and follow the `eventar-migration-replay-rollback` skill.
3. Python never reads `.env.local`. Its environment comes only from `supabase status -o env` (`API_URL`, `ANON_KEY`, `SERVICE_ROLE_KEY`).
4. Python talks to Supabase over HTTP only (`httpx` against `{API_URL}/rest/v1` and `{API_URL}/auth/v1`). No `supabase-py`, no direct Postgres connection.
5. No model, vendor API or network call to an outside service is added by any Stage 1 or Stage 2 card.
6. The words `kmeans`, `k-means` and `KMeans` never appear in `services/rag_api/` (test in B9-S1-B).
7. Skills to invoke by name: `eventar-migration-replay-rollback` and `eventar-grant-guard-proof` (B9-S1-A); `eventar-static-gates` (every card, before hand-back); `eventar-fixture-leak-cleanup` (any card that creates test users); `rag-engine-planning` (any edit to this plan).
8. Gate order for a B9 card: `uv run pytest -q` in `services/rag_api/` (Python cards) → `pnpm exec tsc --noEmit` → `pnpm exec eslint .` → `pnpm exec vitest run` → `pnpm exec next build` → `pnpm test:rls` under the lock (S1-A only; R3: also any B9 card whose "Done when" names it). Sequential, never in parallel.

**Lanes:** SQL cards run one at a time (B9-S1-A first). B9-S1-B and B9-S2-A are self-contained Python and suit a Codex or Sonnet lane; B9-S2-A needs only B9-S1-B's `pyproject.toml`, so it can start as soon as that file exists. B9-S2-B needs Ivan's corpus files, then a person to review the cases.

### R2.4 Stage 1 cards

#### B9-S1-A — schema, grants, RLS and the grant tests (`sql`)

**The DDL is already written and proven.** `docs/plans/rag/B9-S1-A-schema-spec.sql` is the authoritative schema: 15 tables, 2 read helpers, 15 policies, 5 definer functions. On 2026-11-16 the whole file was applied to the local stack inside a rolled-back transaction and smoke-tested (15 tables, row-level security on all 15, `42501` on direct writes to the seven audited tables, all five functions exercised, database clean afterwards). You copy it. You do not design, add, drop, rename or retype anything. If a statement fails to apply, stop with `STATUS: BLOCKED`.

**Files you may create or edit:**
- the eight migration files (step 2);
- `supabase/seed.sql` (append the block in step 4 at the end of the file, nothing else);
- `tests/rls/rag_audited_table_writes.rls.test.ts` and `tests/rls/rag_read_scope.rls.test.ts` (new);
- `docs/db/SCHEMA_SUMMARY.md` (append a section `## B9 RAG (2026-11-17)` with one line per table: name and one-phrase purpose);
- `docs/plans/rag/B9-S1-A.md` (your hand-back).

**Steps, in order:**
1. Run `ls supabase/migrations | tail -1`. If the newest file is `20261117100000` or later, replace the date part `20261117` in all eight names with that file's date plus one day. Keep the `HHMMSS` parts.
2. The spec has eight sections, each starting `-- FILE: <name>`. Copy each section's statements, unchanged, into `supabase/migrations/<name>`. The two `do $$ … $$` self-check blocks are part of their sections; copy them too. Add a three-line header comment to each file: what it creates; `-- Spec: docs/plans/rag/B9-S1-A-schema-spec.sql`; and `-- Rollback: drop the objects this file creates (new B9 tables, policies and functions only; no existing object is altered).`
3. Take the `scratch-demo/locks/test-rls.lock` lock. Replay first (skill `eventar-migration-replay-rollback`). The files depend on each other, so replay all eight together, in name order, in one rolled-back transaction: `(echo "begin;"; cat supabase/migrations/20261117*_rag_*.sql; echo "rollback;") | /opt/homebrew/opt/libpq/bin/psql postgresql://postgres:postgres@127.0.0.1:54322/postgres -v ON_ERROR_STOP=1 -q`. Silence means success; the self-check blocks prove the grants. Only then run `supabase migration up --local`. Never run `supabase db reset` or `scripts/ci/replay-and-verify.sh`.
4. Append to `supabase/seed.sql` (the seed file re-grants select, insert, update and delete on every table, so the revokes must be repeated after it):

```sql
-- B9 RAG. Mirror of 20261117160000_rag_grants_rls.sql: no API role writes a B9
-- table directly, except service_role on the eight non-audited tables.
revoke all on
  public.documents, public.document_versions, public.document_relationships, public.document_approvals,
  public.processing_jobs, public.parse_runs, public.parsed_elements, public.chunks,
  public.embedding_indexes, public.retrieval_index_assignments,
  public.pack_versions, public.pack_sources, public.pack_source_passages,
  public.evaluation_cases, public.retrieval_traces
  from anon;
revoke insert, update, delete on
  public.documents, public.document_versions, public.document_relationships, public.document_approvals,
  public.processing_jobs, public.parse_runs, public.parsed_elements, public.chunks,
  public.embedding_indexes, public.retrieval_index_assignments,
  public.pack_versions, public.pack_sources, public.pack_source_passages,
  public.evaluation_cases, public.retrieval_traces
  from authenticated;
revoke insert, update, delete on
  public.processing_jobs, public.document_approvals, public.embedding_indexes,
  public.retrieval_index_assignments, public.pack_versions, public.pack_sources,
  public.pack_source_passages
  from service_role;
```

5. Write the two test files (below). Fail-first: write the read-scope test with the `body_admin` expected to see both documents, and the write test with `service_role` INSERT on `processing_jobs` expected to succeed; run them; confirm they fail on those two assertions; then correct the expectations.
6. Mutation proof (skill `eventar-grant-guard-proof`): with `sqlSuperuser`, run `grant insert on public.processing_jobs to service_role`; run `rag_audited_table_writes.rls.test.ts`; confirm that exactly the `processing_jobs` service-role INSERT assertion fails; run `revoke insert on public.processing_jobs from service_role`; confirm `select has_table_privilege('service_role','public.processing_jobs','insert')` returns `f`.
7. Gates, sequentially: `pnpm exec tsc --noEmit` → `pnpm exec eslint .` → `pnpm exec vitest run` → `pnpm exec next build` → `pnpm test:rls` (under the lock). Release the lock.

**Fixtures (both test files).** Create fixtures with `sqlSuperuserQuery` (it returns rows, so `returning id` works) and remove them with `sqlSuperuser`, both from `tests/helpers/clients.ts`. Build each statement as a string with the ids interpolated; every id is a uuid your own test created. Give each document a different `<n>` (a unique index forbids a repeated hash). Mark fixtures with the prefix `B9S1A`: `storage_path` starts `rag/B9S1A/`, embedding index `name` starts `B9S1A-`, `idempotency_key` starts `B9S1A-`. For the organisation, accrediting body, staff rows and signed-in clients, copy the setup of `tests/cpd/organisation_body_authorisation.rls.test.ts`. In `afterAll`, run the cleanup SQL below with `sqlSuperuser`, then delete the staff rows, bodies, organisations and test users you created. Audit rows written by the definer functions are permanent; that is expected.

Minimal fixture SQL (the NOT NULL columns without defaults):
```sql
insert into public.documents (scope_type, body_id, family, source_filename, source_mime, source_sha256, storage_path)
values ('global_authority', '<body uuid>', 'body_rule_source', 'B9S1A.docx', 'application/octet-stream',
        sha256('B9S1A-<n>'::bytea), 'rag/B9S1A/<n>') returning id;
insert into public.document_versions (document_id, declared_version, parser_policy_version)
values ('<document id>', 'B9S1A v1', 'p1') returning id;
insert into public.parse_runs (document_version_id, parser_name, parser_version, parser_policy_version)
values ('<version id>', 'fixture', '0', 'p1') returning id;
insert into public.chunks (document_version_id, parse_run_id, chunk_set_id, chunk_version, ordinal, text, text_for_embedding, content_sha256, token_count)
values ('<version id>', '<parse run id>', gen_random_uuid(), 'fixture', 0, 'B9S1A text', 'B9S1A text', sha256('B9S1A text'::bytea), 2);
```

Cleanup SQL, in this order:
```sql
delete from public.retrieval_index_assignments where active_embedding_index_id in (select id from public.embedding_indexes where name like 'B9S1A-%');
delete from public.processing_jobs where idempotency_key like 'B9S1A-%';
delete from public.document_approvals where document_version_id in (select v.id from public.document_versions v join public.documents d on d.id = v.document_id where d.storage_path like 'rag/B9S1A/%');
delete from public.chunks where document_version_id in (select v.id from public.document_versions v join public.documents d on d.id = v.document_id where d.storage_path like 'rag/B9S1A/%');
delete from public.parse_runs where document_version_id in (select v.id from public.document_versions v join public.documents d on d.id = v.document_id where d.storage_path like 'rag/B9S1A/%');
delete from public.embedding_indexes where name like 'B9S1A-%';
delete from public.document_versions where document_id in (select id from public.documents where storage_path like 'rag/B9S1A/%');
delete from public.documents where storage_path like 'rag/B9S1A/%';
```

**`tests/rls/rag_audited_table_writes.rls.test.ts`.**
- For each of the seven audited tables (`processing_jobs`, `document_approvals`, `embedding_indexes`, `retrieval_index_assignments`, `pack_versions`, `pack_sources`, `pack_source_passages`), the same assertions as the "permanent append-only" block at `tests/rls/audited_table_writes.rls.test.ts:73-125`: with the `admin` (service-role) client, INSERT, UPDATE and DELETE each return error code `42501`; with an anon client and a signed-in organiser client, INSERT returns `42501`.
- One positive round trip per definer function, called with `admin.rpc(...)`: `rag_enqueue_processing_job` (call twice with one key: same id both times, exactly one `rag_job_enqueued` audit row for that id); `rag_record_document_approval` (row exists, the version's `review_status` is `approved`); `rag_create_embedding_index` (status `draft`, `storage_table` matches `^emb_[0-9a-f]{8}$`); `rag_set_embedding_index_status` (`draft→active` fails with code `22023`; `draft→building→evaluating→approved` succeeds); `rag_assign_retrieval_index` (called twice: exactly one row with `effective_to` null, index status `active`). For each, read the audit row back with `sqlSuperuserQuery` and assert its `event_type`.
- A signed-in `eventar_staff` client calling any of the five through `rpc` gets `42501` (same behaviour as `tests/rls/self_check_in_grant.rls.test.ts:33`).
- Seed parity: read `supabase/seed.sql` as text and assert that, after the line `-- B9 RAG.`, each of the 15 table names appears in the `from anon` statement and in the `from authenticated` statement, and each of the seven audited names appears in the `from service_role` statement. This is the only check that the seed block mirrors the migration, because the seed runs only on a reset.

**`tests/rls/rag_read_scope.rls.test.ts`.** Fixtures: body X and body Y (each owned by its own organisation), one document, version, parse run and chunk per body. Signed-in clients: `eventar_staff`; `body_admin` in body X's organisation; `organiser_admin`, `organiser_member` and `auditor` in a third organisation. Assert, for `documents` and for `chunks`, filtering to the `B9S1A` rows: `eventar_staff` sees both; the `body_admin` sees X only; the other three see zero rows; an anon client's select returns error code `42501`.

**Done when:** `supabase migration up --local` applies all eight files; both new test files pass; `pnpm test:rls` passes; the other gates pass; the hand-back contains the output of `select t, has_table_privilege('service_role','public.'||t,'insert') from unnest(array['processing_jobs','document_approvals','embedding_indexes','retrieval_index_assignments','pack_versions','pack_sources','pack_source_passages']) t` showing `f` seven times.

**Known and intended (not defects):** a document with `body_id` null is readable by `eventar_staff` only; actor columns have no foreign key; `pack_*` tables have no write function yet; the claim and heartbeat functions for `processing_jobs` are Stage 3; there is no vector column yet.

**Stop (`STATUS: BLOCKED`) if:** a spec statement does not apply; an existing test in `tests/rls` or `tests/audit` fails for a reason other than a name list; `seed.sql` has changed shape so the block cannot simply be appended.

#### B9-S1-B — Python service skeleton and auth (`python`; needs B9-S1-A applied locally for its integration test)

**Files you may create:** everything under `services/rag_api/`; `.github/workflows/rag-api.yml`; `docs/plans/rag/B9-S1-B.md` (hand-back). You may append these four lines to the repo `.gitignore`: `services/rag_api/.venv/`, `__pycache__/`, `.pytest_cache/`, `*.pyc`. You edit nothing else. No Next.js file.

```
services/rag_api/
  pyproject.toml
  uv.lock                   generated by `uv lock`; committed
  Dockerfile
  README.md                 how to run locally; 20 lines at most
  src/rag_api/
    __init__.py             __version__ = "0.1.0"
    main.py                 FastAPI app; GET /health; GET /whoami
    settings.py
    auth/__init__.py
    auth/tokens.py          verify_token(bearer: str) -> dict
    auth/membership.py      Staff, NotAuthorised, resolve_staff(token: str, claims: dict) -> Staff
    auth/authorise.py       authorise(role: str, use_case: str) -> bool
    user_scoped/__init__.py
    user_scoped/client.py   user_client(token: str) -> httpx.Client
    privileged/__init__.py
    privileged/client.py    privileged_client() -> httpx.Client
    boundary.py             find_boundary_violations(root: Path) -> list[str]
  tests/
    conftest.py
    test_tokens.py  test_membership.py  test_authorise.py
    test_two_org_isolation.py           marked `integration`
    test_import_boundary.py  test_no_kmeans.py
```

**`pyproject.toml`, exactly these settings:**
- `[project]`: `name = "rag-api"`, `version = "0.1.0"`, `requires-python = ">=3.12,<3.15"`, `dependencies = ["fastapi", "uvicorn", "pydantic>=2", "httpx", "pyjwt[crypto]"]`.
- `[dependency-groups]`: `dev = ["pytest"]`. No `pytest-asyncio`: everything in Stage 1 is synchronous (`def` endpoints, `httpx.Client`).
- `[tool.uv]`: `package = false`.
- `[tool.pytest.ini_options]`: `pythonpath = ["src", "."]`, `testpaths = ["tests"]`, `markers = ["integration: needs the local Supabase stack"]`.
- No other section. A sixth runtime dependency is a stop condition.

**Python version.** This machine has Python 3.13 and 3.14 under `uv`, and no 3.12. Let `uv` pick an installed one: do not download another interpreter. If `uv sync` fails because a dependency has no build for 3.14, stop with `STATUS: BLOCKED` and name the package (Ivan then decides whether `uv` may download 3.12). CI and the Dockerfile use 3.12.

**Environment.** `settings.py` reads exactly `SUPABASE_URL`, `SUPABASE_ANON_KEY`, `SUPABASE_SERVICE_ROLE_KEY` and `RAG_ENV` (default `local`). Set them for a local run with this line (it never prints a value and never reads `.env.local`):

`_e="$(supabase status -o env)"; g(){ printf '%s\n' "$_e" | sed -n "s/^$1=\"\(.*\)\"\$/\1/p"; }; export SUPABASE_URL="$(g API_URL)" SUPABASE_ANON_KEY="$(g ANON_KEY)" SUPABASE_SERVICE_ROLE_KEY="$(g SERVICE_ROLE_KEY)"`

`settings.py` raises at import when the host of `SUPABASE_URL` is not `127.0.0.1`, unless `RAG_ENV=production`. Do not accept `localhost`: the token issuer is `http://127.0.0.1:54321/auth/v1` (read from the local auth container, 2026-11-16), so a `localhost` URL would fail the issuer check.

**Fixed behaviour:**
- `GET /health`: no auth. Returns `{"status":"ok","version":"0.1.0"}`.
- `GET /whoami`: reads `Authorization: Bearer <token>`. Missing or malformed header, or a token that fails verification → `401` with body `{"error":"AUTH_FAILED"}`. No single active staff row → `403` with `{"error":"NOT_AUTHORISED"}`. Success → `200` with `{"staff_id","role","organisation_id"}`. One FastAPI dependency (`current_staff`) does the whole sequence. Error bodies never contain the token, an email or a stack trace.
- `verify_token`: `jwt.PyJWKClient(f"{SUPABASE_URL}/auth/v1/.well-known/jwks.json")`; `jwt.decode(..., algorithms=["ES256","RS256"], audience="authenticated", issuer=f"{SUPABASE_URL}/auth/v1", options={"require":["exp","sub"]})`. Any `jwt.PyJWTError` → `NotAuthorised` mapped to `401`.
- `Staff`: a frozen pydantic model with `id: UUID`, `role: str`, `organisation_id: UUID`.
- `resolve_staff`: with `user_client(token)`, `GET /rest/v1/staff` with params `select=id,role,organisation_id`, `status=eq.active`, `email=eq.<claims["email"].lower()>`. Exactly one row → `Staff`. Zero rows, two or more rows, a missing `email` claim, or a non-200 response → `NotAuthorised` (→ `403`). This mirrors `requireStaff` at `lib/auth.ts:162`: it also fails closed when one address is staff in two organisations, and row-level security (not this code) rejects an unconfirmed address. Both are intended.
- `authorise(role, use_case)`: `True` only when role is `eventar_staff` or `body_admin` and use case is one of `rule_lookup`, `source_location`, `version_comparison`, `pack_authoring_support`. Otherwise `False` (ruling E2). Stage 1 has no endpoint that calls it; it is tested on its own.
- `user_client(token)`: `httpx.Client(base_url=SUPABASE_URL, headers={"apikey": ANON, "Authorization": f"Bearer {token}"}, timeout=10.0)`.
- `privileged_client()`: `httpx.Client(base_url=SUPABASE_URL, headers={"apikey": SERVICE, "Authorization": f"Bearer {SERVICE}"}, timeout=10.0)`.
- Both are used as context managers, one per request. No global client.
- Logging: the staff UUID and error codes only.
- `Dockerfile`: `FROM python:3.12-slim`; install `uv`; copy the project; `uv sync --frozen --no-dev`; `EXPOSE 8000`; `CMD ["uv","run","uvicorn","rag_api.main:app","--app-dir","src","--host","0.0.0.0","--port","8000"]`. You do not build or run the image in this card.
- Local run: `cd services/rag_api && uv sync && uv run uvicorn rag_api.main:app --app-dir src --port 8000`.
- `boundary.py`: `find_boundary_violations(root)` parses every `.py` file under `root` with `ast` and returns `"<relative path>: imports rag_api.privileged"` for each file that (a) is under `routers/` with a name starting `retrieve`, or under `retrievers/`, or under `user_scoped/`, or is named `gate*.py`, and (b) imports `rag_api.privileged` or anything below it (`import` or `from … import`, absolute or relative).

**Tests.**
- `test_tokens.py`: generate an ES256 key pair in the test. `tokens.py` exposes one module-level function `_signing_key(token: str)` that wraps `PyJWKClient.get_signing_key_from_jwt(token).key`; the test monkeypatches `rag_api.auth.tokens._signing_key` to return the test public key. A valid token passes. Expired, wrong issuer, wrong audience, tampered signature, missing `sub`, and a garbage string each raise.
- `test_authorise.py`: all 5 roles × 4 use cases (20 assertions), plus an unknown use case → `False`.
- `test_membership.py`: patch the HTTP call. Zero rows, two rows, a 500 response and a missing email claim each raise `NotAuthorised`; one row returns the `Staff`; the request's `email` filter is lower-cased.
- `test_import_boundary.py`: (1) `find_boundary_violations(<real src/rag_api>)` is empty. (2) In pytest's `tmp_path`, build `routers/retrieve.py` containing `from rag_api.privileged import client` and `privileged/client.py` importing nothing: the function returns exactly one violation. (3) A `worker.py` with the same import in `tmp_path` returns none.
- `test_no_kmeans.py`: no `.py`, `.toml`, `.md` or `.json` file under `services/rag_api/` matches the regex `(?i)k[-_ ]?means`. Skip `.venv/` and `test_no_kmeans.py` itself (build its pattern from two string parts so the file does not match itself).
- `test_two_org_isolation.py` (`@pytest.mark.integration`; skipped with a clear message when `SUPABASE_URL` is unset). All fixture work goes through `privileged_client()` over HTTP; no direct database connection. The service role may insert and delete on `organisations`, `accrediting_bodies`, `staff` and `documents` (checked 2026-11-16).
  1. Create three organisations: O1 and O2, each with one accrediting body (body X in O1, body Y in O2), and O3 with no body (`POST /rest/v1/organisations`, `/rest/v1/accrediting_bodies`, header `Prefer: return=representation`). Names and slugs start `b9s1b-`. Fill the NOT NULL columns: organisations `name`, `slug`; accrediting_bodies `organisation_id`, `short_name`, `full_name`, `cycle_config` (`{}`), `category_taxonomy` (`{}`). If the insert is rejected by a constraint, copy the values `tests/cpd/organisation_body_authorisation.rls.test.ts` uses.
  2. Create three users: `POST /auth/v1/admin/users` with `{"email","password","email_confirm":true}`. Emails: `b9s1b-<role>-<8 hex>@rls-test.invalid`, lower-case. Password: a random 24-character string generated in the test.
  3. Insert three staff rows (`POST /rest/v1/staff`, columns `email`, `full_name`, `role`, `organisation_id`, `status`): an `eventar_staff` in O3, an `organiser_admin` in O3, and a `body_admin` in O1. `status` is `active`. `full_name` is `B9S1B <role>`.
  4. Insert one document per body (`POST /rest/v1/documents`). JSON for body X: `{"scope_type":"global_authority","body_id":"<X id>","family":"body_rule_source","source_filename":"B9S1B-X.docx","source_mime":"application/octet-stream","source_sha256":"\\x<hex>","storage_path":"rag/B9S1B/<8 hex>-X"}`; the same for Y with `Y`. `<hex>` is `hashlib.sha256(f"B9S1B-{run id}-X".encode()).hexdigest()`, so the two hashes differ (a unique index forbids a repeated hash). In Python source the value is `"\\x" + hex`: the JSON carries one literal backslash.
  5. Sign each user in: `POST /auth/v1/token?grant_type=password` with the anon key as `apikey`; take `access_token`.
  6. Assert with `user_client(token)` on `GET /rest/v1/documents?storage_path=like.rag/B9S1B/*`: the `organiser_admin` gets `[]`; the `body_admin` gets only body X's document; the `eventar_staff` gets both.
  7. Assert `/whoami` through FastAPI's `TestClient` for each user (role and organisation id match), and `401` for a garbage token.
  8. In a `finally`: delete the documents, staff rows, bodies, organisations (`DELETE /rest/v1/<table>?id=eq.<id>`), then the users (`DELETE /auth/v1/admin/users/<id>`). Assert each delete's status code. Then follow the `eventar-fixture-leak-cleanup` skill to confirm nothing with `b9s1b` or `B9S1B` is left in the live tables (`organisations`, `accrediting_bodies`, `staff`, `documents`, `auth.users`). `audit_events` is excluded: inserting an accrediting body writes a permanent audit row by trigger, and that row is expected. Never delete from `audit_events`. Name the count of such rows in the hand-back.
- `.github/workflows/rag-api.yml`: triggers `push` and `pull_request` with `paths: ["services/rag_api/**"]`; one job on `ubuntu-latest`; steps: `actions/checkout@v4`; `astral-sh/setup-uv` at the major version its README currently recommends (record the tag in the hand-back) with `python-version: "3.12"`; `uv sync --frozen` then `uv run pytest -q -m "not integration"`, both with `working-directory: services/rag_api`.

**Gates:** `cd services/rag_api && uv run pytest -q` with the three variables exported (all tests, including integration) → then the repo gates `pnpm exec tsc --noEmit` and `pnpm exec eslint .` (they must be unchanged; this card touches no TypeScript).

**Done when:** every test passes, including the integration test against the local stack; `curl -s 127.0.0.1:8000/health` returns the JSON above; the fixture-leak check is clean.

**Stop (`STATUS: BLOCKED`) if:** `uv sync` fails on the installed Python; the JWKS document has no key; a real local token's `iss` is not `http://127.0.0.1:54321/auth/v1`; the staff query returns a row for an unconfirmed address; a fixture insert is refused for lack of privilege; a sixth runtime dependency seems necessary.

### R2.5 Stage 2 cards

#### B9-S2-A — evaluation scaffold, metric register, runner (`python`)

**Needs:** `services/rag_api/pyproject.toml` from B9-S1-B (it sets `pythonpath = ["src", "."]`, which makes `evaluation` importable from tests and from `python -m evaluation.runner` run in `services/rag_api/`). No database and no local stack.

**Files you may create:** everything under `services/rag_api/evaluation/`; `services/rag_api/tests/test_metrics.py`, `test_runner.py`, `test_case_schema.py`; `docs/plans/rag/B9-S2-A.md` (hand-back). You do not edit `pyproject.toml`: `pydantic` is already a dependency and nothing else is needed.

```
services/rag_api/evaluation/
  __init__.py
  schema.py              pydantic models: Case, Trace, Report
  metrics/registry.py    one function per metric + REGISTRY dict
  pipelines.py           Pipeline protocol + StubPipeline
  runner.py              CLI
  cases/development/  cases/frozen_validation/  cases/security/  cases/regression/   (each with a .gitkeep)
```

**Case file:** one JSON file per case, `cases/<partition>/<case_id>.json`:

```json
{
  "case_id": "dev-0001",
  "question": "…",
  "use_case": "rule_lookup",
  "expected_query_class": "requirement",
  "answerability": "answerable",
  "strata": ["table_lookup"],
  "expected_sources": [{"source_sha256": "<hex>"}],
  "expected_passages": [{"source_sha256": "<hex>", "quote": "<verbatim text, 20 to 400 characters>"}],
  "dataset_partition": "development",
  "dataset_version": "2026-11-v1",
  "reviewer": "<name or null>",
  "review_status": "pending"
}
```

**Validation rules (a violation is an error, exit code 1):**
- `case_id` matches `^(dev|frz|sec|reg)-\d{4}$`; the prefix matches the partition (`dev` = development, `frz` = frozen_validation, `sec` = security, `reg` = regression); the file is named `<case_id>.json`; `dataset_partition` equals the directory name.
- `use_case` ∈ `rule_lookup`, `source_location`, `version_comparison`, `pack_authoring_support`.
- `expected_query_class` ∈ `exact_value`, `requirement`, `checklist`, `comparison`, `superseded`.
- `answerability` ∈ `answerable`, `unanswerable`. `review_status` ∈ `pending`, `approved`, `rejected`. `reviewer` is a required key and may be `null`.
- `source_sha256` is 64 lower-case hex characters.
- An `answerable` case has at least one expected source and one expected passage, and does not carry the `unanswerable` stratum. An `unanswerable` case carries the `unanswerable` stratum, has both lists empty, and has an extra key `unanswerable_basis`: a list of 3 or more search terms that each return no hit in the corpus.
- All cases in one partition share one `dataset_version`.
- Unknown keys are rejected (pydantic `extra="forbid"`). `unanswerable_basis` is allowed only on an `unanswerable` case.
- Every `expected_passages[].source_sha256` also appears in `expected_sources`.

The `evaluation_cases` database table (guideline §7.15) stays empty in Stage 2. The JSON files are the source of truth. Stage 3 adds the loader that resolves each quote to a chunk id and fills the table.

`strata` values: `unanswerable`, `table_lookup`, `multi_section`, `zh_hant`, `superseded`, `exact_value`, `narrative`. A case identifies a passage by a verbatim quote, not by a chunk id, because chunk ids change whenever the chunker changes. A returned chunk "contains" an expected passage when its text contains the quote after both are whitespace-normalised (`" ".join(s.split())`).

**Trace** (what a pipeline returns per case): `{case_id, gate_status: "pass"|"fail", gate_reason_codes: [..], results: [{chunk_id, source_sha256, text, source_location, content_sha256}], stored_text_matches: [bool per result]}`. Results are in rank order, best first, up to 20 (the evaluation response returns 20; the production response returns 5). `text` is the child chunk's text. `source_sha256` is lower-case hex.

**Trace validation (a violation is an error, exit code 1):** `stored_text_matches` has the same length as `results`; a `fail` trace has no results; a `pass` trace has at least one result; every case in the partition has a trace. In Stage 2 the stub's `stored_text_matches` values are recorded in the traces file. From Stage 3 the pipeline fills them from the verbatim-evidence check.

**Metrics** (`k` defaults to 10; the runner also reports `k` = 5 and 20). Each returns a float in 0..1 or `None` when no case is eligible. Ties keep the pipeline's order. Definitions that apply to every row:
- "Top-k results" means the first `min(k, results returned)` results. A `fail` trace has none.
- An expected source is "found" when a top-k result has the same `source_sha256`.
- "Mean" is the mean of the per-case value over eligible cases. The two blocking metrics are pooled instead: total over all eligible cases ÷ total results.
- `reciprocal_rank` looks only at the top-k results; no hit there scores 0.
- `passage_precision_at_k` divides by `min(k, results returned)`; 0 when nothing was returned.
- `false_pass_rate` has no `k`: it looks at all returned results and is reported once.
- A result "contains" an expected passage only when its `source_sha256` equals the passage's and its text contains the quote.
- A `fail` trace contributes 0 to each per-case mean and contributes nothing to the two pooled metrics (only `pass` cases are eligible there).
- `source_location` is a JSON object; it is "non-empty" when it has at least one key.
- "Points" anywhere in this plan means absolute percentage points: 3 points = 0.03.

| Name | Eligible cases | Formula | Status |
|---|---|---|---|
| `document_recall_at_k` | answerable | mean over cases of: expected sources found among the top-k results ÷ expected sources | advisory |
| `passage_recall_at_k` | answerable | mean of: expected passages contained in some top-k result ÷ expected passages | advisory |
| `passage_precision_at_k` | answerable | mean of: top-k results that contain an expected passage ÷ results returned (max k); 0 if none returned | advisory |
| `reciprocal_rank` | answerable | mean of 1 ÷ rank of the first result containing an expected passage; 0 if none | advisory |
| `source_location_present` | cases with gate `pass` | results with a non-empty `source_location` ÷ results | blocking, must be 1.0 |
| `citation_exact_match` | cases with gate `pass` | `True` values in `stored_text_matches` ÷ results | blocking, must be 1.0 |
| `abstention_sensitivity` | unanswerable | cases with gate `fail` ÷ cases | advisory |
| `abstention_specificity` | answerable | cases with gate `pass` ÷ cases | advisory |
| `false_pass_rate` | all | (unanswerable cases with gate `pass` + answerable cases with gate `pass` whose results contain no expected passage) ÷ all cases | advisory until Stage 6, then blocking |

A case whose pipeline returned nothing counts as zero in every formula. It is never removed. Every numeric threshold other than the two blocking ones is the string `pending_baseline`.

**`pipelines.py`:** `class Pipeline(Protocol): def run(self, case: Case) -> Trace`. `StubPipeline(traces_path)` returns pre-recorded traces from a JSON file. The real pipeline arrives in Stage 3.

**`runner.py`:** run from `services/rag_api/`: `uv run python -m evaluation.runner --partition development --pipeline stub --traces <file> [--out <file>]`.
- `--partition`: one of the four directory names. `--pipeline`: `choices=["stub"]` in Stage 2. `--traces`: required with `stub`; the file is a JSON list of Trace objects. A duplicate `case_id`, or a trace for a case that is not in the partition, is an error.
- `--validate-only`: load and validate every case in the partition, print the count, exit `0` or `1`. Needs no `--traces` and writes no report.
- A partition with no case file is an error (exit `1`).
- `--out` default: `<repo root>/scratch-demo/rag-eval/<partition>-<UTC as YYYYMMDDTHHMMSSZ>.json`, where repo root is `Path(__file__).resolve().parents[3]`. That folder is gitignored.
- Steps: load and validate every case (an invalid case is an error, not a skip); run the pipeline; validate every trace; compute; write the report.
- Exit code `0` normally; `1` when a case or trace is invalid or a blocking metric is below 1.0. A blocking metric that is `None` (no eligible case) is not a failure.
- R4 (B9-S3-E) added to the report: `per_stratum` (passage recall at k = 5 per stratum) and, in each `per_case` entry, `gate_reason_codes`; the key list below predates both, and `rejected_case_count` also exists. `--pipeline` also accepts `live`.
- `Report` JSON, exactly these keys: `dataset_version`; `partition`; `pipeline_versions` (for the stub: `{"pipeline": "stub"}`); `case_count`; `cases_per_stratum` (object, stratum → count); `metrics` (object, metric name → `{"5": x, "10": y, "20": z}`, except `false_pass_rate`, `source_location_present`, `citation_exact_match`, `abstention_sensitivity`, `abstention_specificity`, which map to one number); `blocking_failures` (list of metric names); `per_case` (list of `{case_id, gate_status, passage_recall_at_10, reciprocal_rank_at_10}`, sorted by `passage_recall_at_10` ascending with `null` last, then `case_id`; both values are `null` for an unanswerable case).

**Tests.** `test_metrics.py`: one hand-built set of 4 cases and 4 traces with the expected value of every metric worked out in a comment; include a zero-result case and an unanswerable case that wrongly passes. `test_case_schema.py`: a missing field, an unknown stratum and an `unanswerable` case with passages each fail validation. `test_runner.py`: end to end with `StubPipeline` on a temp directory; assert exit codes `0` and `1`.

**Done when:** `uv run pytest -q` passes and the runner produces a report from the test fixtures.

#### B9-S2-B — corpus manifest and seed cases (`content`; needs Ivan's files, see R2.8 item 1)

R3: corpus files now include Allied Health board documents. Read the R3.7 note for this card first.

**Files you may create or edit:** `docs/plans/rag/B9-S2-B.md` (hand-back), `services/rag_api/evaluation/tools/__init__.py`, `services/rag_api/evaluation/tools/build_manifest.py`, `services/rag_api/evaluation/tools/check_quotes.py`, `services/rag_api/evaluation/corpus_manifest.json`, the case files under `evaluation/cases/development/`, `docs/plans/rag-evaluation-cases-seed.md`, and `services/rag_api/pyproject.toml` plus `uv.lock` for one change only: a dependency group `corpus` containing `pypdf` and `python-docx`.

- The corpus files stay **outside git**, in `<repo root>/scratch-demo/rag-corpus/` (gitignored). The agent does not download anything. If the folder is empty, write `STATUS: BLOCKED`.
- Both tools compute the repo root as `Path(__file__).resolve().parents[4]` (they sit one level deeper than `runner.py`) and import `Case` from `evaluation.schema`. Run them from `services/rag_api/`: `uv run --group corpus python -m evaluation.tools.build_manifest` and `… -m evaluation.tools.check_quotes`. `evaluation/tools/` needs an `__init__.py`.
- Text extraction, the same in both tools: PDF → `pypdf`, `page.extract_text()` joined with newlines. DOCX → `python-docx`, every paragraph and every table cell in document order. Any other file type is listed in the hand-back and skipped.
- `build_manifest.py` writes `corpus_manifest.json`: a list of `{filename, source_sha256, file_type, page_count, char_count, zh_hant_share, body_short_name, family, declared_version, metadata_review}`.
  - `source_sha256`: lower-case hex of the file bytes. `page_count`: number of PDF pages; `null` for DOCX. `char_count`: non-whitespace characters of the extracted text.
  - `zh_hant_share` (this is P6): characters in U+4E00 to U+9FFF ÷ `char_count`, rounded to 3 decimals.
  - `body_short_name`, `family`, `declared_version`: the agent proposes them from the title page. `body_short_name` must equal a `short_name` in `public.accrediting_bodies` or be `null`. `family` is `body_rule_source` or `accreditation_letter`. `metadata_review` is `"pending"`; Ivan confirms it with the case review.
- P6 result: if any file has `zh_hant_share` above `0.05`, say so at the top of the hand-back. That triggers decision D5.
- Draft 24 development cases as JSON files: 12 `narrative`, 4 `table_lookup`, 4 `multi_section`, 4 `unanswerable`. Add 4 `zh_hant` cases if any file is above the 0.05 share. If the corpus has no table, write 0 `table_lookup` and 16 `narrative` and say so in the hand-back. Fewer than 3 documents is not a blocker; `multi_section` may use two sections of one document.
- Each `quote` is copied character for character from the extracted text. `check_quotes.py` asserts that every quote is a substring of the extracted text of the file with that hash (both whitespace-normalised) and that every `unanswerable_basis` term has zero case-insensitive hits in the whole corpus. It exits `1` on any failure. It must pass.
- Each case has `review_status: "pending"` and `reviewer: null`.
- Write `docs/plans/rag-evaluation-cases-seed.md`: a table of case id, question, stratum, source file, page.
- The cases stay `pending` until Ivan (or a reviewer he names) checks each quote against the source and sets `review_status: "approved"` (guideline §12.7: gold labels need human review). The agent never approves its own cases.

**Done when:** `build_manifest` has written the manifest; `uv run python -m evaluation.runner --partition development --validate-only` exits `0`; `check_quotes` exits `0`; the seed table is written.

### R2.6 Fixed parameters for Stages 3 to 7

These are settled so that the later cards need no design choices. A value changes only through a measured result recorded in a hand-back.

**Stage 3 — one format, lexical only**

| Item | Value |
|---|---|
| First format | ~~DOCX, parsed with `python-docx`~~ **R4 (Ivan, 2026-12-08): PDF, parsed with `pypdf`.** DOCX moves to Stage 5. See R4.1. |
| Next.js piece | None. Staff query with `scripts/rag/query.sh` (curl with a local token). The workbench page is stage WB. |
| Chunker name and version | `hier-v1+hk-regulator-v1` |
| Token count | number of matches of `[A-Za-z0-9]+|[一-鿿]|[^\sA-Za-z0-9]` |
| Child chunk | one leaf under its heading chain; target 350 tokens, hard max 512 |
| Splitting a leaf over 512 | cut after the last sentence end before token 512. A sentence end is one of `. ! ? ; 。 ！ ？ ；` followed by whitespace or the end of text. If there is none, cut at the last whitespace before token 512. Repeat on the remainder. |
| Leaf under 64 tokens | merge it into the next sibling under the same parent; the last sibling merges into the previous one. Merge only if the result is 512 tokens or fewer; otherwise leave it small. An only child is left as it is. |
| Parent chunk | the lowest-level section as a whole. If it is over 2,000 tokens, cut it into consecutive parts of 2,000 tokens or fewer at child boundaries; each child points to its part with `parent_chunk_id`. |
| Overlap | none |
| Tables | one chunk per table, `is_table = true`, caption included, exempt from the 512 limit. A table over 2,000 tokens is cut between rows, the header row repeated in each part, with warning `{"code":"table_split"}`. |
| Heading source | Word styles `Heading 1` to `Heading 6` give levels 1 to 6. The regex table below applies only to unstyled paragraphs. A regex heading found under a styled heading gets level = that styled heading's level + the regex level. |
| Heading vs clause | a numbered line at regex level 1 to 7 is a heading when it has 12 words or fewer (for a line that is mostly Chinese: 30 characters or fewer) and does not end in `.`, `;`, `:`, `,`, `。`, `；`, `：` or `，`. Otherwise it is a clause: it becomes its own leaf and its number is appended to `section_path`. Levels 8 and 9 are always clauses. |
| `(i)` ambiguity | `(i)`, `(v)`, `(x)` are roman numerals unless the previous item under the same parent is `(h)`, `(u)` or `(w)` |
| Contents removal | after a paragraph matching `^(table of )?contents$|^目錄$` (case-insensitive), drop each following paragraph that matches `\.{3,}\s*\d+$` or `\t\d+$`. Stop at the first paragraph that matches neither, or after 200. Record `{"code":"toc_removed","count":n,"first_ordinal":a,"last_ordinal":b}` in `parse_runs.warnings`. |
| Header for `text_for_embedding` | `{body short name} | {source title} | {declared_version} | effective {effective_from or "n/a"}` newline `{section_path joined with " > "}` blank line `{text}` |
| Lexical index | generated column `fts tsvector` = `to_tsvector('english', text_for_embedding)`, GIN index (new migration in Stage 3) |
| Lexical query | `websearch_to_tsquery('english', q)`, ranked by `ts_rank_cd(fts, query, 32)`, top 100 child chunks, through a `security invoker` SQL function so RLS applies |
| Results returned | production response: top 5 child chunks, each with the child's own `text`. Evaluation response (guideline §11.3): top 20. |
| Known limit of Stage 3 | the interim confidence rule passes on any lexical match, so `false_pass_rate` is expected to be above 0 until Stage 6. Report it; do not tune it here. |
| Query class | every query is `requirement`, `classification_source = 'default'` |
| Interim confidence rule | pass needs at least one candidate with rank above 0. Gate version string: `gate-v0-uncalibrated`. |
| Worker | polling loop, every 5 s; lease 120 s; heartbeat every 30 s; 3 attempts; retry delay 60 s × 2^(attempt − 1). No `pg_cron`. |
| Gate reason codes | `AUTH_FAILED`, `NOT_AUTHORISED`, `SCOPE_UNRESOLVED`, `CROSS_ORG_CANDIDATE`, `NO_ACTIVE_INDEX`, `MIXED_INDEXES`, `UNAPPROVED_SOURCE`, `NO_ELIGIBLE_SOURCE`, `SUPERSEDED_ONLY`, `MISSING_SOURCE_LOCATION`, `EVIDENCE_REQUIREMENT_UNMET`, `LOW_CONFIDENCE`, `OCR_REQUIRED`, `EVIDENCE_TEXT_MISMATCH` |

Heading regex table (`hk-regulator-v1`), tried in this order; level 1 is the top:

| Level | Pattern |
|---|---|
| 1 | `^(PART|Part)\s+([IVXLC]+|\d+|[A-Z])\b` |
| 1 | `^(APPENDIX|Appendix|ANNEX|Annex|SCHEDULE|Schedule)\s+([A-Z]|\d+|[IVXLC]+)\b` |
| 1 | `^第[一二三四五六七八九十百\d]+(部分|部|章)` |
| 2 | `^(CHAPTER|Chapter|SECTION|Section)\s+\d+\b` |
| 2 | `^第[一二三四五六七八九十百\d]+節` |
| 2 + number of dotted parts | `^(\d+(?:\.\d+){0,4})\.?\s+\S` |
| 3 | `^第[一二三四五六七八九十百\d]+條` |
| 8 | `^\(([a-z])\)\s` and `^\((\d+)\)\s` |
| 9 | `^\(([ivxlc]+)\)\s` |

**Stage 4 — local embedding, hybrid**

| Item | Value |
|---|---|
| Candidates | `BAAI/bge-m3` and `Qwen/Qwen3-Embedding-0.6B`. Both 1,024 dimensions, multilingual, open-weight. Confirm each licence on its model card and pin the exact revision hash in the hand-back. |
| Runtime | `sentence-transformers` on CPU, inside the worker (documents) and the API (queries). Vectors L2-normalised. |
| Storage | per-index table with `vector(1024)`, cosine distance (`<=>`), **no index** (exact search) |
| Candidates per leg | 100 lexical, 100 vector |
| Fusion | reciprocal rank fusion, `score = Σ over legs of 1 / (60 + rank)`, rank starting at 1. A chunk missing from a leg gets 0 from that leg. Ties: lower chunk id first. Keep the top 100. |
| Winner | higher `passage_recall_at_k` (k = 10) on the development set. Within 1 point: `bge-m3`. |
| Before any download | Ivan's go (R2.8 item 4). Weights are fetched once, at build time, never at run time. |

**Stage 5 — more formats.** PDF bake-off: Docling, Unstructured, MinerU pipeline. Judge: 10 hand-labelled pages from our corpus, at least 4 with tables, labelled by Ivan or a reviewer he names (R2.8 item 8). A file profile is the triple (file type, has tables yes/no, text layer `digital` or `suspected_scan`). Winner per file profile: best table cell accuracy, then lowest reading-order error rate. Table cell accuracy = cells whose whitespace-normalised text equals the label at the same row and column ÷ labelled cells. Reading-order error rate = 1 − (length of the longest common subsequence between the parser's block order and the labelled block order ÷ labelled blocks). Digital PDFs only; a suspected scan is marked `ocr_required` and is not indexed.

**Stage 7 — reranker.** Candidates: `BAAI/bge-reranker-v2-m3` and `Qwen/Qwen3-Reranker-0.6B`, local, CPU. Input: the top 100 fused candidates. Output: top 5. Adopt the better one only if `passage_recall_at_k` (k = 5) rises by at least 3 points on the development set and `false_pass_rate` does not rise. Otherwise adopt none and record that.

**Stage 6 — gate calibration.** Provisional targets on the frozen set: `false_pass_rate` = 0; `passage_recall_at_k` (k = 5) ≥ 0.90; `abstention_specificity` ≥ 0.85. Frozen set size: 200 cases or more. Ivan approves the final numbers (R2.8 item 5).

### R2.7 Stage D — document digest (outline; cards written when Stage 6 closes)

R3: this stage is second priority. It starts after stage F6 (R3.6).

- **Purpose:** for each approved document version, a local LLM proposes rule statements that a human author can accept or reject while writing a rule pack. It supports the pack. It never produces the pack and never awards anything (Q48, ADR-0003).
- **Runs** offline, in the worker, as a batch job per document version. Never inside `/retrieve`. Local model only.
- **Input:** one parent chunk at a time, with its heading chain.
- **Output per claim:** `{statement, quote, chunk_id}`. Code then checks that `quote` is a verbatim substring of that chunk's `text`, 240 characters or fewer. A claim that fails is discarded and counted in the job record. This is the ragflow v0.27 claim-evidence pattern.
- **Storage:** a new table `digest_claims` (status `proposed`, `approved`, `rejected`; approval through a definer function with an audit row). It is not evidence: `/retrieve` never returns it and nothing copies it into `chunks`.
- **Review:** a person approves or rejects every claim. Nothing unapproved is shown outside the review queue.
- **Open at that time:** which local LLM, and on what hardware (R2.8 item 7).

### R2.8 What Ivan still has to decide or do (recommendation first)

| # | Item | Needed before | Recommendation |
|---|---|---|---|
| 1 | **Supply the corpus.** Put the first source files in `scratch-demo/rag-corpus/`: at least one DOCX and the current HKCP and MCHK CPD/CME manuals. | B9-S2-B | 3 to 5 public documents is enough to start. |
| 2 | ~~**Vault paste.**~~ Done 2026-11-16: vault Decisions Log Q53, plus an Index callout. | — | — |
| 3 | **Review the 24 seed cases** (each quote against its source). | Stage 3 | About 2 hours, once. |
| 4 | **Go to download model weights** from Hugging Face (two embedding models, later two rerankers; about 2 GB each). | Stage 4 | Yes, with pinned revisions. |
| 5 | **Approve the gate targets** (R2.6, Stage 6). | Stage 6 | Keep `false_pass_rate` = 0 as the hard line. |
| 6 | **P1 container host.** Railway or Fly.io. The service needs 8 GB RAM or more for local models. | Stage 9 | Decide late; nothing before Stage 9 needs a host. |
| 8 | **Label 10 PDF pages** (table cells and reading order) for the parser bake-off. | Stage 5 | About 3 hours; an agent prepares the labelling sheet. |
| 7 | **Digest model and hardware.** A local LLM does not run well on an 8 GB machine. | Stage D | Decide at Stage 6 close, on measured need. |
| W1 | **Workbench page design.** A new staff page is a design decision and runs the locked frontend pipeline. | stage WB | Start it when Stage 6 closes. |
| W2 | **`withSecurity` first caller.** The workbench Server Action would be the wrapper's first live use (Q45, `docs/DEFERRED.md`). Wrapper or inline? | stage WB | Wrapper, as the documented standard. |
| D5 | **Chinese lexical search.** | after B9-S2-B reports P6 | Unchanged from R1. |

**Defaults chosen in R2. Ivan confirmed all six on 2026-11-16 ("no veto"):**
1. The worker polls the database; `pg_cron` is not used (amends guideline §5.6).
2. Corpus files stay outside git; only a manifest of hashes is committed.
3. Stage 1 and Stage 3 ship no Next.js code. The only Next.js surface is the workbench, late.
4. All B9 tables live in `public` under the guideline's names.
5. Python 3.12, `httpx`, no `supabase-py`.
6. Stage 8 (external observability) is folded into Stage 9, because E1 rules out an outside platform.

## Revision R3 — 2026-11-29 (official-form fill is the primary v1 target)

_Ivan changed the goal on 2026-11-29. B9 now ingests official rules **and official template forms**, builds an approved field map per template, and fills the official PDF from Eventar records. The attendee reviews and approves the form. Organiser form help is second. Board Pack authoring (Stage D and stage WB) moves behind forms._

**Precedence:** R3 → R2 → ADR-0003 and Q48 → guideline v0.5.3 → older text. If two of these still disagree, write `STATUS: BLOCKED`.

### R3.1 Rulings (Ivan, 2026-11-29)

P1 to P4 are plan rulings; G1 to G4 are product rulings. F1 to F6 below are build stages.

| # | Question | Ruling |
|---|---|---|
| P1 | Plan shape | Revise this file as R3. A short brief ([v0.1](2026-11-29-rag-execution-plan-v0.1-brief.md)) points into it. No second plan. |
| P2 | "No hard-coded rule packs" | Cited, not invented. Every rule-pack value traces to an approved passage and a human approval (R3.8). `CONTEXT.md` does not change. |
| P3 | Generation | E3 stays. No model output before gate calibration, and every model claim passes a verbatim-quote check. |
| P4 | Corpus v1 | HKCP and MCHK manuals, plus Allied Health board documents. |
| G1 | Live path | **Offline field map.** RAG works offline per template. Staff approve the map. The attendee's form fills from the approved map and Eventar records. No live retrieval. ADR-0003 §5 holds. |
| G2 | Start scope | **Back end first.** Evaluation, field map, template extraction and fill engine start now. The attendee screen waits for Ivan's explicit go and runs the frontend pipeline. |
| G3 | Value source | **Eventar records only**, plus fields the attendee types. No personal data enters a B9 table. |
| G4 | Template types | Fillable PDF, flat PDF, DOCX. Scanned images stay out. |

Defaults chosen in R3, open to veto: a staff member converts a DOCX template to PDF once, by hand, and it is then treated as a flat PDF; flat-PDF field boxes are written as JSON with a grid picture as the aid (no editor screen); the PDF fill library is `@cantoo/pdf-lib`; event facts are read through a narrow service-role lookup like the account history's; values already typed into a fillable template are cleared before filling; the full name stays blank when the first or last name is blank (R3.9).

### R3.2 What B9 sits on

```
Next.js on Vercel      attendee fill + approve (stage F6) · staff tools are a command line first
                       value resolvers + PDF fill are plain code. They never call the B9 service.
Supabase Postgres      K1 identity/RLS · K2 audit_events · B1/B2/B3 records
                       B9: documents → document_versions → parse_runs → chunks → embedding tables
                           form_templates → form_fields → form_field_citations
                           processing_jobs · retrieval_traces
B9 Python service      FastAPI /retrieve (staff JWT) + worker and CLI tools. Local models only.
```

B9 sits beside the event spine, not under it. It reads identity and writes audit rows through definer functions. It never writes a B1 to B4 table. Its only product output is an **approved, versioned field map**.

| Boundary | Already built (Stage 1) | R3 adds |
|---|---|---|
| Asynchronous | `processing_jobs`: idempotency key, lease, heartbeat, retries | `job_type = 'template_extract'`. F2 runs as a staff command; it moves onto the queue when the Stage 3 worker exists. The PDF fill is plain code and stays synchronous. |
| Kept apart from deterministic logic | no B3 write; gate reason codes; digest claims are proposals | A map is `draft` until an `eventar_staff` actor approves it. Values come only from the code registry (R3.4). |
| Tenant and source limits applied early | RLS on every table; scope types; staff-only reads | `rag_citation_eligible` runs in the database before a citation is stored and again at approval: same accrediting body, global or same-organisation scope, approved and in-effect version, usable parse run. |
| Every artefact versioned | parser, chunk and index versions; `retrieval_traces` | `map_version`, `map_sha256`, `value_registry_version`, `extraction_tool_version`, citation `retrieval_query_id`, and `model_id`, `model_revision`, `prompt_version` for model proposals. Approved maps are immutable. |

Pipeline: ingest template → extract fields (F2) → staff edit the draft map → link rule passages (F4) → staff approve the map → resolve values and fill (F3) → attendee reviews and approves (F6).

### R3.3 Schema

[`rag/B9-F1-A-schema-spec.sql`](rag/B9-F1-A-schema-spec.sql) is authoritative: three tables (`form_templates`, `form_fields`, `form_field_citations`), three widened check constraints, three read policies, one internal guard and four definer functions. All writes go through the functions (Hard Rule 11). On 2026-11-29 the whole file was applied to the local stack inside a rolled-back transaction: 44 of 44 smoke checks passed (`42501` on direct writes for `service_role`, positive and negative calls of every function, RLS read results for staff and non-staff) and the database was clean afterwards. The smoke scripts were session scratch files and are not committed, so a card re-proves the file when it applies it.

### R3.4 Value-source registry (version `vr-1`)

Each resolver reads through the **attendee's own** Supabase client, so RLS applies. One exception: the `events` row. An attendee can read only `published` events, so the event named by the caller's own registration is read with a service-role lookup like those in `app/account/actions.ts`, narrowed to that one id, not deleted, status `published` or `completed`. No row means no value: the field stays blank and is reported. A query error throws. Dates print as `DD/MM/YYYY`; timestamps use `events.timezone`; date columns are not shifted.

| `value_source` | Read from |
|---|---|
| `attendee_entered` | the caller's input |
| `practitioner.full_name`, `.first_name`, `.last_name`, `.salutation` | `users` (same column names) where `id` = user |
| `practitioner.email` | the signed-in session's email, only when confirmed |
| `practitioner.phone` | `users.phone` alone when `phone_country_code` is null or blank, else code, space, `phone`; blank if `phone` is null or blank |
| `profile.workplace`, `profile.department` | `professional_profiles.workplace_text`, `.department_text` |
| `licence.number`, `.type`, `.track` | `practitioner_licences.licence_number`, `.licence_type`, `.track` |
| `licence.cycle_started_on` | `practitioner_licences.cycle_started_on` |
| `event.title`, `event.venue_name` | `events.title`, `.venue_name` |
| `event.organiser_name` | the `name` values in `events.organized_by`, joined with `, ` |
| `event.start_date`, `event.end_date` | `events.start_time`, `.end_time` |
| `attendance.check_in_date` | `registrations.check_in_at` (trigger-maintained earliest check-in; an attendee cannot read `registration_checkins`) |

`practitioner.full_name` is blank when the first name or the last name is blank. The sign-up default is the email prefix, and the account page rewrites `full_name` only when both names are saved.

Licence rows: `user_id` = user, `body_id` = the template's body, `status = 'verified'`, ordered by `is_primary` descending then `verified_at` descending, first row. Event and attendance rows come from the registration the caller names, filtered by `user_id`.

**Not in `vr-1`: any ledger points value.** No net-points function exists, and adding one is practitioner compliance math (Q26 gated). Such a field is `attendee_entered` until Q26 is resolved. A new source needs a new registry version, a migration that widens the check constraint, and both code lists.

### R3.5 Evaluation (built before the pipeline)

| Metric | Formula | Eligible | Status |
|---|---|---|---|
| `field_extraction_recall` | gold fields matched ÷ gold fields | all templates | advisory |
| `field_map_accuracy` | matched gold fields whose `field_type`, `required`, `value_source` and `condition` all agree ÷ gold fields | all templates | advisory |
| `citation_coverage` | gold fields with `needs_citation` that are matched, and whose matched field has a citation with `review_status` approved and `verbatim` true ÷ gold fields with `needs_citation` | such fields | advisory |
| `citation_support_rate` | predicted citations with `verbatim` true and `supports` true ÷ predicted citations | predicted citations | advisory |
| `citation_verbatim` | predicted citations with `verbatim` true ÷ predicted citations | predicted citations | **blocking, 1.0** |
| `fill_exact_match` | filled fields whose read-back equals the expected value ÷ filled fields | F3 tests | **blocking, 1.0** (measured by F3's tests, not by the Python runner) |
| `passage_recall_at_k` | unchanged from R2 | retrieval cases | advisory until Stage 6 |

All counts are pooled over templates. No eligible item gives `null`. Advisory thresholds are `pending_baseline` until F4 has run on the first three templates.

**Match rule:** a predicted field can match a gold field only on the same page. `acroform`: equal `pdf_field_name`. `overlay`: rectangle intersection-over-union of at least 0.5. Pairs are taken greedily, highest overlap first, ties by gold order, then by predicted order; each field is used once. The predicted `needs_citation` is ignored by every metric. `citation_support_rate` and `citation_verbatim` count every predicted citation, whatever its review status or field match; `supports` null counts as not supporting. A condition agrees when both are null, or when `equals` is equal and the predicted referenced field matched the gold referenced field.

Worked example: gold has 4 fields, all `needs_citation` except one. The prediction matches 3, of which 2 agree on all four attributes. It carries 3 approved citations, all verbatim, 2 judged supporting, on 2 of the 3 fields that need one, both matched. Recall 3/4 = 0.75; map accuracy 2/4 = 0.50; coverage 2/3 = 0.667; support 2/3 = 0.667; verbatim 3/3 = 1.0.

### R3.6 Stage map (replaces R2.2 order)

| Stage | Content | May start when | Card |
|---|---|---|---|
| S2 | Retrieval evaluation scaffold, seed cases | now (S2-B needs corpus files) | B9-S2-A, B9-S2-B (R3 note in R3.7) |
| S2 forms | Field model + field metrics | B9-S2-A DONE | **B9-S2-C** |
| S2 gold | Gold field maps for three templates | B9-S2-C and B9-F2-A DONE, template files supplied, package go | **B9-S2-D** |
| F1 | Forms migration and grant tests | now | **B9-F1-A** |
| F2 | Template extraction and staff command line | B9-F1-A and B9-S2-C DONE | **B9-F2-A** |
| F3 | Value resolvers and fill engine | B9-F1-A DONE (parallel with F2) | **B9-F3-A** |
| 3, 4 | Lexical then hybrid retrieval (R2.6) | Ivan's go (E4 unchanged) | Stage 3: **B9-S3-A to B9-S3-E (R4)**, go given 2026-12-08. Stage 4: written at the S3-E hand-back |
| F4 | Staff link rule passages to fields | Stage 3 DONE | **B9-F4-A DONE 2026-12-09:** [`rag/B9-F4-A-card.md`](rag/B9-F4-A-card.md), hand-back [`rag/B9-F4-A.md`](rag/B9-F4-A.md). **F4-B DONE 2026-12-09** (staff command-line sign-in, a developer bridge): [`rag/B9-F4-B.md`](rag/B9-F4-B.md) |
| 5, 7, 6 | Formats, reranker, calibration (R2.6) | as R2 | as R2 |
| F5 | Local model proposes field guidance (verbatim-checked) | Stage 6 DONE and a model chosen | not written |
| F6 | Attendee review and approval screen, submissions | Ivan's explicit go, frontend pipeline | not written |
| D, WB | Board Pack digest, staff workbench | after F6 | R2.7 |
| 9 | Release | F6 and its dependencies | not written |

### R3.7 Cards

The rules in R2.3 bind every card, with these changes:

1. Hand-backs for B9 cards stay in `docs/plans/rag/`.
2. Run each card in the shared checkout `/Users/ivan/Eventar`. The R3 files are not committed, so a new worktree does not have them (R3.9 item 10).
3. Python environment: `eval "$(supabase status -o env)"`; stop unless `API_URL` starts `http://127.0.0.1`; then `export SUPABASE_URL="$API_URL" SUPABASE_ANON_KEY="$ANON_KEY" SUPABASE_SERVICE_ROLE_KEY="$SERVICE_ROLE_KEY"`.
4. The Python project is not installed as a package. Every `python -m` command runs from `services/rag_api/` with `PYTHONPATH=src` (`pytest` sets its own path).
5. `pnpm` gates, every card. Run the setup and the gate in **one shell invocation**, every time, because shell variables do not carry over between tool calls:

   ```bash
   eval "$(supabase status -o env)" && [[ "$API_URL" == http://127.0.0.1* ]] && export NEXT_PUBLIC_SUPABASE_URL="$API_URL" NEXT_PUBLIC_SUPABASE_ANON_KEY="$ANON_KEY" SUPABASE_SERVICE_ROLE_KEY="$SERVICE_ROLE_KEY" && unset RLS_TESTS && pnpm exec next build
   ```

   Use the same prefix for `tsc`, `eslint`, `vitest run` and `pnpm test:rls`. **Only `pnpm test:rls` sets the RLS test flag (Ivan, 2026-11-30: "Only pnpm test:rls").** Never export `RLS_TESTS`, never put it in front of a `vitest run`, and never pass file names to `pnpm test:rls`. A flagged `vitest run` without file paths would load `tests/cpd/` files that the script leaves out (`attendance_issuance`, `event_freeze_trigger`, `confirm_credit_entry`, `set_event_cpd_config`; MVP plan §4, Never rule 3, forbids the first two). `pnpm test:rls` still runs `award_f1_f5_gate` and `roster_eligibility`, which leave permanent local ledger rows (accepted residue, MVP plan §4, Fixtures): run it only where a card says to, under the lock. This overrides any instruction in `eventar-static-gates` to set the flag on a `vitest run`. The one exception (Ivan, 2026-11-30: "Yes, add to CI"): the CI job `ledger-tests` in `.github/workflows/replay-verify.yml` sets the flag for the four left-out files on its own throwaway database. Never copy that command to a local run. Other values in `.env.local` still load, as with the MVP §4 recipe (R3.9 item 13).

**R3 note on B9-S2-B:** corpus files now include Allied Health board documents. A Physiotherapists Board file gets `body_short_name = "PTB"`. A board with no `accrediting_bodies` row gets `null` and is listed in the hand-back; the agent adds no body row. If any Allied Health file is supplied, at least 4 of the 24 cases use Allied Health files. Strata counts do not change.

#### B9-S2-C — field model and field metrics (`python`)

**Needs:** B9-S2-A DONE (it creates `services/rag_api/evaluation/`). No database, no template files. In this card, a path that does not start with `docs/` is relative to `services/rag_api/`.

**Create:** `src/rag_api/forms/__init__.py`, `src/rag_api/forms/models.py`; `evaluation/forms/__init__.py`, `evaluation/forms/metrics.py`, `evaluation/forms/runner.py`, `evaluation/forms/gold/.gitkeep`; `tests/test_form_models.py`, `tests/test_form_metrics.py`, `tests/test_form_runner.py`; `docs/plans/rag/B9-S2-C.md`.

**`forms/models.py`** (pydantic, `extra="forbid"` on every model). A key with no default shown here is required. A nullable key is present with the value `null`.
- `VALUE_SOURCES`: the tuple of the 19 strings in the `value_source` check constraint of the spec SQL, same order.
- `Rect(x: float >= 0, y: float >= 0, w: float > 0, h: float > 0)`, PDF points, origin bottom-left.
- `Condition(field_key: str, equals: str)`.
- `FieldSpec(field_key: str matching ^[a-z0-9_]{1,64}$, pdf_field_name: str | None, page: int >= 1, rect: Rect | None, label_text: str non-blank, field_type: "text"|"date"|"number"|"checkbox"|"signature", required: bool, condition: Condition | None, value_source: one of VALUE_SOURCES, needs_citation: bool = True)`. Validators: `pdf_field_name` or `rect` present; `signature` implies `attendee_entered`.
- `FieldMap(template_sha256: 64 lower-case hex, template_filename: str, fill_method: "acroform"|"overlay", page_count: int >= 1, extraction_tool_version: str, value_registry_version: "vr-1", fields: list[FieldSpec], at least 1)`. Validators: unique `field_key`; no non-null `pdf_field_name` appears twice; `acroform` needs every `pdf_field_name`; `overlay` needs every `rect`; every `page <= page_count`; every condition names another existing `field_key`.
- `GoldCitation(field_key: str, source_sha256: hex64, quote: str 1..240)`.
- `GoldMap(FieldMap)` adds `body_short_name: str | None`, `expected_citations: list[GoldCitation]`, `reviewer: str | None`, `review_status: "pending"|"approved"|"rejected"`, `dataset_version: str`.
- `PredictedCitation(field_key: str, source_sha256: hex64, quote: str 1..240, review_status: "pending"|"approved"|"rejected", verbatim: bool, supports: bool | None)`.
- `PredictedMap(FieldMap)` adds `citations: list[PredictedCitation]`.
- `GoldMap` and `PredictedMap` reject a citation whose `field_key` is not a field of that map.

**`evaluation/forms/metrics.py`:** `match_fields(gold: GoldMap, predicted: PredictedMap) -> dict[str, str]` (gold `field_key` → predicted `field_key`), by the match rule in R3.5. Then exactly five functions, each taking `list[tuple[GoldMap, PredictedMap]]` and returning `float | None`: `field_extraction_recall`, `field_map_accuracy`, `citation_coverage`, `citation_support_rate`, `citation_verbatim`. The counting rules are those of R3.5. `passage_recall_at_k` stays in the B9-S2-A registry. `fill_exact_match` is measured by the B9-F3-A tests. This card implements neither.

**`evaluation/forms/runner.py`:** `PYTHONPATH=src uv run python -m evaluation.forms.runner --predicted <dir> [--gold <dir>] [--validate-only] [--out <file>]`.
- `--gold` default `evaluation/forms/gold`. In both directories only `*.json` files are read. Each is named `<template_sha256>.json`; the name must equal the field inside.
- Every gold template needs a predicted file. An extra predicted file is an error. No gold file is an error. All gold files share one `dataset_version`.
- A predicted map whose `fill_method` or `page_count` differs from its gold map is invalid.
- Any invalid file: print `<file name>: <error>` to stderr, write no report, exit `1`.
- `--validate-only` validates the gold files only, needs no `--predicted`, prints the gold file count and writes no report. Without it, `--predicted` is required. Argument errors, a missing `--predicted` included, exit `1`.
- Report keys, exactly: `dataset_version`, `template_count`, `field_count` (total gold fields), `metrics` (the five names above, each a number or `null`), `blocking_failures` (list of metric names), `per_template` (list of `{template_sha256, field_extraction_recall, field_map_accuracy}`, sorted by `field_map_accuracy` ascending, null last, then hash).
- Default `--out`: `<repo root>/scratch-demo/rag-eval/forms-<UTC YYYYMMDDTHHMMSSZ>.json`, with repo root = `Path(__file__).resolve().parents[4]`. Create the folder.
- Exit `0`; `1` on an invalid file, or when `citation_verbatim` is below 1.0 (write the report first). A `null` metric is not a failure.

**Tests:** the R3.5 worked example as one test with its five numbers; one test per validator that it rejects; IoU 0.49 does not match and 0.5 does; `VALUE_SOURCES` equals the quoted strings parsed from the `value_source` list in `docs/plans/rag/B9-F1-A-schema-spec.sql`; runner exit codes `0` and `1` on temporary directories.

**Done when:** `uv run pytest -q` passes and the other R2.3 item 8 gates pass. If the stack is down, run `uv run pytest -q -m "not integration"`, then hand back `STATUS: PARTIAL`, naming the `pnpm` gates not run.

#### B9-S2-D — gold field maps (`content`)

**Needs:** B9-S2-C and B9-F2-A DONE (this card uses the F2-A grid helper and its `forms-tools` group). Ivan's go for the Python packages (R3.9 item 3) in the dispatch message; without it, `STATUS: BLOCKED`.

**Inputs:** template files in `<repo root>/scratch-demo/rag-forms/`; rule files, if present, in `<repo root>/scratch-demo/rag-corpus/`. Target set: one fillable PDF, one flat PDF, and one DOCX with a PDF copy of the same base name; the flat PDF is a different file from that copy. The agent downloads no document and converts nothing (`uv` may fetch packages). Map every PDF found. A `.docx` pairs with the `.pdf` of the same base name. A `.docx` with no pair, any other file type, a PDF with no text layer, a PDF that has form fields but none to include, and a flat PDF with a rotated page or a crop box not starting at (0,0) (B9-F3-A cannot fill it) are listed in the hand-back and skipped. No usable PDF: `STATUS: BLOCKED`. At least one map but a target kind missing: `STATUS: PARTIAL`, naming the missing kind.

**Create or edit:** `services/rag_api/evaluation/forms/gold/<sha>.json`; `docs/plans/rag-form-gold-review.md`; `docs/plans/rag/B9-S2-D.md`; `services/rag_api/pyproject.toml` and `uv.lock` only if dependency group `corpus` is absent (add it as B9-S2-B states: `uv add --group corpus pypdf python-docx`). Run the commands below from `services/rag_api/`.

**Top-level values:** `template_sha256` = SHA-256 of the file bytes; `template_filename` = base name; `page_count` from the PDF; `fill_method` = `acroform` if the PDF has any form field, else `overlay`; `extraction_tool_version` = `manual-gold+pypdf-<version>`; `value_registry_version` = `vr-1`; `dataset_version` = `forms-2026-11-v1`; `body_short_name` = the seeded short name (`HKCP`, `MCHK`, `PTB`) of the body that issued the form, else `null` and list it; `review_status` = `pending`; `reviewer` = `null`. The agent never approves its own map.

**Which fields**
- `acroform`: walk widget annotations in page order, then annotation order. `pdf_field_name` = the `/T` values from root to leaf joined with `.`. Write one field per name, with `page` and `rect` from its first widget; push buttons are excluded. `rect` is in unrotated user space: lower-left corner plus absolute width and height; if `w <= 0`, `h <= 0`, `x < 0` or `y < 0`, set `rect` to `null`. A printed blank with no widget is left out and listed in the hand-back.
- `overlay`: every fillable blank on every page, one field per table cell, including signature and office-use blanks. `rect` covers the writing blank only: the cell interior, the tick box, or the full length of a ruled line with `y` on the line and `h` = 14. An open blank has `y` on its label's text baseline, runs from the end of the label to the next printed item or margin, and has `h` = 14. A row of character boxes is one field. An unlabelled cell takes its column and row headings as `label_text`. Read coordinates from grid pictures: `PYTHONPATH=src uv run --group corpus --group forms-tools python -m rag_api.forms.grid --pdf <file> --out <repo root>/scratch-demo/rag-forms/grid/<sha>`.

**Per field**
- `field_type`: `signature` for a signature blank or `/Sig`; `checkbox` for a tick box; `date` where a date is asked; `number` only for a count or an amount; everything else `text`, including radio groups and dropdowns.
- `required`: `true` only when the AcroForm Required flag (`Ff & 2`) is set, or the form prints a mandatory word or mark for that blank. Signature and office-use blanks are always `false`.
- `condition`: only when the form prints it (for example "if yes"). `field_key` names the controlling field. `equals` is `"true"` for a ticked box, else the printed option text.
- `label_text`: the full printed label. `field_key`: the English label in snake_case, characters `a-z0-9_`, cut to 60; a repeat gets `_2`, `_3`; a blank with no English label gets `field_<n>`. Sort the fields by page, then `y + h` descending, then `x` ascending; fields with a `null` rect come last on their page, in walk order. `n` is the 1-based position.
- The gold map records the printed form, even where B9-F2-A or B9-F3-A treats a field differently (radio groups, dropdowns, a Required flag on a signature). List each such field in the hand-back.
- `value_source`: a registry source only when the meaning matches exactly; otherwise `attendee_entered`. A Chinese-name blank, a signature date and a points blank are `attendee_entered`. Signature and office-use blanks are `attendee_entered`; mark office-use blanks in the review table.
- `needs_citation`: `true` only for a licence, CPD category, points or attendance-evidence blank, or a field with an expected citation; else `false`.

**`expected_citations`:** add one only when a sentence in a supplied rule file states a requirement for that field's value or evidence: at most one per field, the shortest such sentence, 240 characters or fewer. Use only rule files issued by the form's body. No such file, no such sentence, or `body_short_name` `null`: no citation. Extract rule text as B9-S2-B states. A quote must be a substring of that text after `" ".join(s.split())` on both sides. `source_sha256` is the SHA-256 of the rule file bytes. If a quote matches the banned-algorithm test (R2.3 item 6), pick another quote. If a printed label matches it: `STATUS: BLOCKED`.

**Verify by script** (kept out of git) before the hand-back: each hash and page count against its file; each `acroform` `pdf_field_name` is produced by the widget walk above; each quote against its rule file.

**`rag-form-gold-review.md`:** one table per template: field key, printed label, page, type, required, value source, needs citation, PDF field name, rect, condition.

**Done when:** `PYTHONPATH=src uv run python -m evaluation.forms.runner --validate-only` exits `0`; the review table is written; the R2.3 item 8 gates pass, `uv run pytest -q` included. If the stack is down, run `uv run pytest -q -m "not integration"`, then hand back `STATUS: PARTIAL`, naming the `pnpm` gates not run. **No template file, grid picture or filled form is committed.**

#### B9-F1-A — forms schema and grant tests (`sql`)

**Needs:** the eight `20261117*` B9 migrations applied locally.

**Create or edit only these files** (step 10 may add names to others): two migrations; `supabase/seed.sql` (append only); `scripts/ci/replay-and-verify.sh` (one check, step 6); `tests/rls/rag_audited_table_writes.rls.test.ts`; `tests/rls/rag_read_scope.rls.test.ts`; `docs/db/SCHEMA_SUMMARY.md` (generated); `docs/plans/rag/B9-F1-A.md`. `seed.sql` and `rag_read_scope.rls.test.ts` may already hold uncommitted edits from other work: keep them, and list your own hunks in the hand-back.

**Test runs (steps 3, 9 and 12 only):** `pnpm test:rls`, with the R3.7 item 5 prefix, in one shell invocation, under `scratch-demo/locks/test-rls.lock`. It runs the whole RLS suite, both RAG files included. The output must list `rag_audited_table_writes.rls.test.ts` and `rag_read_scope.rls.test.ts` as run; a skipped or missing file is not green. Each run adds permanent local ledger rows, so repeat one only after a fix, and give the number of runs in the hand-back.

1. Skills: `eventar-grant-guard-proof`, `eventar-static-gates`, `eventar-fixture-leak-cleanup`. (R2.3 also names `eventar-migration-replay-rollback`; no such skill exists. Use step 4.)
2. `ts1` = the date of the newest file in `supabase/migrations` (untracked files count) plus one day, time `100000`; `ts2` = same date, `110000`. On 2026-11-29 `ts1` is `20261126100000`. Write `<ts1>_rag_forms_schema.sql` and `<ts2>_rag_forms_definer_functions.sql`. Each holds a first line `-- B9-F1-A: schema.` or `-- B9-F1-A: definer functions.`, then, unchanged, every line after its `-- FILE:` marker in the spec up to the next marker or the end.
3. Fail first. Make the test edits of steps 7 and 8. Take `scratch-demo/locks/test-rls.lock` by the lock rule in MVP plan §4. Run `pnpm test:rls`. Expected failures before the migrations, in the two RAG files: direct writes `PGRST205`, function calls `PGRST202`, new fixtures `23514` (`documents_family_check`), and the new seed-parity test. Copy the name and message of any failure in another file into the hand-back.
4. Still under the lock, replay first: `(echo "begin;"; cat supabase/migrations/<ts1>_rag_forms_schema.sql supabase/migrations/<ts2>_rag_forms_definer_functions.sql; echo "rollback;") | /opt/homebrew/opt/libpq/bin/psql postgresql://postgres:postgres@127.0.0.1:54322/postgres -v ON_ERROR_STOP=1 -q`. Silence means success. Then `supabase migration up --local`, apply step 5, and do step 9. Release the lock. Never `db reset`, never `db push`.
5. Append to `seed.sql`, after the B9 block:

```sql
-- B9 forms. Mirror of the forms migration: no API role writes these tables directly.
revoke all on public.form_templates, public.form_fields, public.form_field_citations from anon;
revoke insert, update, delete on public.form_templates, public.form_fields, public.form_field_citations from authenticated;
revoke insert, update, delete on public.form_templates, public.form_fields, public.form_field_citations from service_role;
```

6. In `scripts/ci/replay-and-verify.sh`, add before the final `echo "REPLAY + TAMPER GATE: PASS"` line (do not run the script locally; this query was proven on 2026-11-29 inside a rolled-back transaction, empty without grants and non-empty after a test grant):

```bash
# 7) B9 forms: no API role writes the form tables directly (definer functions only)
HELD_FORMS=$(q "select coalesce(string_agg(r.role || ' ' || p.priv || ' ' || t.name, ', '), '') from (values ('anon'),('authenticated'),('service_role')) r(role)
 cross join (values ('INSERT'),('UPDATE'),('DELETE')) p(priv)
 cross join (values ('public.form_templates'),('public.form_fields'),('public.form_field_citations')) t(name)
 where case when p.priv = 'DELETE' then has_table_privilege(r.role, t.name, p.priv)
            else has_any_column_privilege(r.role, t.name, p.priv) end")
[ -z "$HELD_FORMS" ] || { echo "API roles hold DML on form tables: $HELD_FORMS"; exit 1; }
```

7. `rag_audited_table_writes.rls.test.ts` (this is the only B9 grant matrix; do not edit `audited_table_writes.rls.test.ts`):
   - Add `const FORM_TABLES = ['form_templates', 'form_fields', 'form_field_citations'] as const;`. Do **not** add them to `AUDITED`: the seed-parity test checks `AUDITED` against the first seed block. Run the existing direct-write loop over `[...AUDITED, ...FORM_TABLES]`, and beside each `42501` code assertion add one that the message contains `permission denied for table`.
   - Add the four functions to the existing `calls` array, each with all its non-default arguments (`BOGUS` for ids, `[]` for `p_fields`, `'x'` for free text, `'acroform'`, `1`, `'vr-1'`, `'staff'`, `'field'`, `'approved'` where the spec needs them). That loop asserts `42501` and a message containing `permission denied for function`.
   - New `describe` for the forms functions. Declare the two body ids in the outer `describe`. Create fixtures with `sqlSuperuserQuery`: bodies `B9S1A-F-<ts>` and `B9S1A-G-<ts>` with `organisation_id = DEFAULT_ORG` (other columns as `mkBody` in `rag_read_scope.rls.test.ts`); for each body one `body_rule_source` document (`global_authority`, that `body_id`, `storage_path rag/B9S1A/w-rule-<F|G>-<ts>`), version, parse run and one chunk with text `B9S1A rule text <F|G>`, inserted with `returning id` (columns as the read-scope test inserts them); approve each rule version with `rag_record_document_approval(version, 'approved', 'B9S1A fixture')`. Then one template document for body F, inserted directly (not with `mkDoc`): `global_authority`, `body_id` F, `owner_organisation_id` null, `family template_form`, `storage_path rag/B9S1A/w-tpl-<ts>`; plus its version, not yet approved.
   - Create arguments: `p_fill_method 'acroform'`, `p_page_count 1`, `p_extraction_tool_version 'fixture'`, `p_value_registry_version 'vr-1'`, and `p_fields` with two fields, `name` (`needs_citation true`) and `note` (`needs_citation false`), each `{field_key: <name>, pdf_field_name: <name>, page: 1, rect: null, label_text: <name>, field_type: 'text', required: true, condition: null, value_source: 'attendee_entered', needs_citation}`.
   - Round trip through `admin.rpc`, `p_actor` = the staff fixture's user id, `p_actor_role 'eventar_staff'`: create template → `rag_add_form_field_citation` on `name` quoting `B9S1A rule text F`, `p_proposed_by_kind 'staff'` → review both fields and the citation `approved` → approve the template's document version → approve the map. Read audit rows back with `auditTypes`: template id has `rag_form_template_created` and `rag_form_map_approved`; citation id has `rag_form_citation_added` and `rag_form_item_reviewed`; each field id has `rag_form_item_reviewed`.
   - Negative calls. Assert code `22023` **and** the message:

| Call | Setup | Message |
|---|---|---|
| add citation, quote not in the chunk | new template | `quote is not verbatim in the chunk` |
| add citation, chunk of body G | new template | `chunk is not an eligible source for this template` |
| add citation, chunk of body F | new template; `update public.document_versions set lifecycle_status='superseded'` on rule version F, restore `'draft'` after | `chunk is not an eligible source for this template` |
| approve map with a pending field | new template, after the round trip approved the template version | `every field must be approved` |
| approve map with `p_actor_role 'body_admin'` | any template | `approval needs an eventar_staff actor` |
| review a field after approval | the round-trip template | `template map is not a draft` |

   - Seed parity: change `block` to `seed.slice(seed.indexOf('-- B9 RAG.'), seed.indexOf('-- B9 forms.'))`, and add a test that the text from `-- B9 forms.` names all three `FORM_TABLES` in its `from anon`, `from authenticated` and `from service_role` statements.
   - Cleanup. First statement of the existing `afterAll` superuser block: `do $$ begin if to_regclass('public.form_templates') is not null then <delete form_field_citations, then form_fields, then form_templates, for versions of documents with storage_path like 'rag/B9S1A/w-%'> end if; end $$;`. The existing lines then remove chunks, parse runs, versions and documents. After that block, delete the two bodies with `mustDelete` (import it from the test helpers).
8. `rag_read_scope.rls.test.ts`: in `beforeAll`, after the X and Y fixtures, add per body one template document, inserted directly (`global_authority`, that `body_id`, `owner_organisation_id` null, `family template_form`, `storage_path rag/B9S1A/r-tpl-<X|Y>-<ts>`), version, one `form_templates` row, one `form_fields` row and one `form_field_citations` row citing that body's existing chunk, all with `sqlSuperuserQuery` (column names from the spec SQL). `eventar_staff` sees both of each; the X `body_admin` sees X only; the organiser admin, organiser member, auditor and suspended `body_admin` see none; anon gets `42501`. The existing `seenDocs` assertions filter on the ids in `doc`, so do not add the template documents to `doc`. In `afterAll`, delete the three form tables' rows first, inside the same `to_regclass` guard.
9. Mutation proof, under the lock, as three separate commands: `grant insert on public.form_templates to service_role`; then `pnpm test:rls`; then `revoke insert on public.form_templates from service_role`, whatever the test exit code. `has_table_privilege` then returns `f`. Expected: the run fails, and in the two RAG files the only failure is `form_templates: no API role writes directly > service_role INSERT is 42501`. This is also the first run after the migrations: fix any other RAG failure and repeat this step. Copy the name and message of any failure in another file into the hand-back. This is the only mutation proof the card requires. Run the grant, the revoke and every `has_table_privilege` check with `/opt/homebrew/opt/libpq/bin/psql postgresql://postgres:postgres@127.0.0.1:54322/postgres`, never through a Supabase MCP tool.
10. If an existing test lists tables or function grants by name and fails for that reason only, add the new names there and say so.
11. Regenerate the summary: `node scripts/db/schema-summary.mjs` (never hand-edit the file).
12. Gates, sequential, per R2.3 item 8 and R3.7 item 5: `tsc`, `eslint`, `vitest run` and `next build`; then take the lock again, run `pnpm test:rls`, and release it. This last run must pass; if it does not, report `STATUS: PARTIAL` with each failure message.

**Done when:** migrations applied; the step 12 `pnpm test:rls` run passes with both RAG files run, not skipped; the hand-back gives the number of `pnpm test:rls` runs and shows `has_table_privilege('service_role', t, 'insert')` = `f` for all three. **Stop** if a spec statement does not apply.

#### B9-F2-A — template extraction and staff command line (`python`)

**Needs:** B9-F1-A applied locally, including `20261126140000_rag_forms_revision_link.sql`, `20261126150000_rag_forms_revision_unlink.sql` and `20261126160000_rag_forms_map_retire.sql`; B9-S2-C DONE. Ivan's go for the Python packages (R3.9 item 3) in the dispatch message; without it, or if a package does not resolve, `STATUS: BLOCKED`. Skills: `eventar-static-gates`, `eventar-fixture-leak-cleanup`. In this card, a path that does not start with `docs/` is relative to `services/rag_api/`.

**Create or edit:** `src/rag_api/forms/extract.py`, `src/rag_api/forms/grid.py`; `src/rag_api/worker/__init__.py`, `src/rag_api/worker/forms.py`; `tests/test_forms_extract.py`, `tests/test_forms_cli.py`, `tests/test_forms_integration.py` (marked `integration`, skipped like `tests/test_two_org_isolation.py` without a service key); `pyproject.toml` and `uv.lock` (add `pypdf>=7.2,<8` to dependencies; add `reportlab` to group `dev`; add group `forms-tools` with `pypdfium2` and `pillow`); `README.md` (one section "Forms", commands written with `PYTHONPATH=src`); `docs/plans/rag/B9-F2-A.md`.

**`extract.py`**
- `class ExtractError(Exception)` with attribute `code`: `encrypted_pdf`, `unreadable_pdf` or `no_acroform_use_overlay`.
- `extract_acroform(pdf_bytes: bytes, filename: str) -> tuple[FieldMap, list[dict]]`:
  - Walk widget annotations in page order, then annotation order. Field name = the `/T` values from the root parent down, joined with `.`. Read `/FT`, `/Ff` (default 0) and `/TU` from the widget, else from the nearest parent that has it. A widget with no `/FT` or no name is skipped with warning `unsupported_field`.
  - `/FT /Tx` → `text`. `/FT /Btn` with neither the radio flag (`Ff & 32768`) nor the pushbutton flag (`Ff & 65536`) → `checkbox`. `/FT /Sig` → `signature`. Radio, pushbutton and `/Ch` are skipped with warning `unsupported_field`.
  - `required` = `Ff & 2`. `rect` from `/Rect`: `x = min x`, `y = min y`, `w`, `h`. If `w <= 0`, `h <= 0`, `x < 0` or `y < 0`: `rect = null`, warning `no_rect`.
  - `pdf_field_name` = field name. `label_text` = `/TU` if non-blank, else the field name.
  - A second widget with an emitted name is ignored, warning `repeated_widget`.
  - `field_key`: lower-case the name, replace each run of characters outside `[a-z0-9]` with `_`, strip `_`, cut to 60. Empty → `field_<n>`, n = count of emitted fields including this one. If the key is taken, add `_2`, `_3`, raising the number until it is unused.
  - Every field: `value_source = "attendee_entered"`, `needs_citation = true`, `condition = null`. Staff set `date` and `number`; the code never guesses them.
  - Map values: `template_sha256`, `template_filename = filename` (the CLI passes the base name of `--pdf`, for both fill methods), `page_count`, `fill_method "acroform"`, `value_registry_version "vr-1"`, `extraction_tool_version = "forms-extract-v1+pypdf-<version>"`.
  - A warning is `{"code": ..., "name": <field name or "">}`, at most one per name per code.
  - Encrypted file → `encrypted_pdf`. A file pypdf cannot read → `unreadable_pdf`. No supported field → `no_acroform_use_overlay`.
- `build_overlay_map(pdf_bytes: bytes, filename: str, spec_json: str) -> tuple[FieldMap, list]`: `spec_json` is a JSON list of `FieldSpec` objects. The code adds hash, file name and page count from the PDF, `fill_method "overlay"`, `vr-1`, `extraction_tool_version = "forms-overlay-v1+pypdf-<version>"`, and validates the `FieldMap`. The second element is always `[]`. Encrypted and unreadable files raise as above; a bad spec raises pydantic `ValidationError`.

**`grid.py`:** `PYTHONPATH=src uv run --group forms-tools python -m rag_api.forms.grid --pdf <file> --out <dir>`. Creates `<dir>`; writes `page-<n>.png` (n from 1) at 144 dpi with a line every 36 points, labelled in points from the lower-left corner of the crop box. A rotated page prints `{"code":"page_rotated","page":n}` on stderr. Exit `0`, or `1` for an unreadable file or bad arguments.

**`worker/forms.py`:** `main(argv: list[str]) -> int`; run with `PYTHONPATH=src uv run python -m rag_api.worker.forms <command>`.

| Command | Arguments | Action and standard output |
|---|---|---|
| `extract` | `--pdf --fill-method acroform\|overlay [--spec] --out` | no network. `--spec` is required for `overlay` and forbidden for `acroform`. Overwrites `--out` with the draft map JSON. Each warning is one JSON line on stderr. |
| `register` | `--map --pdf --body <short_name> --declared-version <text> [--supersedes <template-id>]` | see "Register steps"; `--supersedes` names the template of the form that this PDF replaces; prints only the template id |
| `approve-document` | `--template-id --basis <text>` | `GET /rest/v1/form_templates?id=eq.<id>&select=document_version_id` (no row: exit `1`), then `rpc/rag_record_document_approval` with `p_document_version_id`, `p_approval_status "approved"`, `p_approval_basis`, `p_actor`, `p_actor_role "eventar_staff"`; prints nothing |
| `show` | `--template-id` | `GET /rest/v1/form_templates?id=eq.<id>&select=id,map_status,document_versions(review_status,declared_version,documents(source_filename)),form_fields(id,ordinal,field_key,label_text,field_type,value_source,needs_citation,review_status,form_field_citations(id,chunk_id,quote,review_status))`; prints `{template_id, map_status, document_review_status, source_filename, declared_version, fields:[{id, ordinal, field_key, label_text, field_type, value_source, needs_citation, review_status, citations:[{id, chunk_id, quote, review_status}]}]}`, fields by `ordinal`, citations by `id` |
| `review` | `--item field\|citation --id --decision approved\|rejected` | `rpc/rag_review_form_item` with `p_item_kind`, `p_item_id`, `p_decision`, `p_actor`, `p_actor_role "eventar_staff"`; prints nothing |
| `unlink` | `--template-id <id that was passed to --supersedes> --reason <text>` | `rpc/rag_unlink_form_revision` with `p_superseded_template_id`, `p_reason`, `p_actor`, `p_actor_role "eventar_staff"`. If the first read returns no row, skip the other reads and call the rpc; if a read fails, exit `3` without the call. Before the call, read the links it will remove: the template's `document_versions(document_id)`, that document's version ids, then `GET /rest/v1/document_relationships?relationship_type=eq.supersedes&target_document_version_id=in.(<ids>)&select=id,new:document_versions!source_document_version_id(declared_version,documents(source_filename)),old:document_versions!target_document_version_id(declared_version,documents(source_filename))`. After success, print one stderr line for each returned id: `{"code":"unlinked","new_file","new_version","old_file","old_version"}`. Standard output stays empty |
| `retire` | `--template-id <id of the approved map to retire> --reason <text>` | Before the call, read `GET /rest/v1/form_templates?id=eq.<id>&select=document_versions(declared_version,documents(source_filename))`. Then `rpc/rag_retire_form_map` with `p_template_id`, `p_reason`, `p_actor`, `p_actor_role "eventar_staff"`. If the read returns no row, still call the rpc (it returns `template not found`); if the read fails, exit `3` and do not call it. A blank `--reason` reaches the function (exit `3`). `file` is `source_filename` and `version` is `declared_version`. After success, print one stderr line: `{"code":"retired","template_id","file","version"}`. Standard output stays empty |
| `approve` | `--template-id` | `rpc/rag_approve_form_map` with `p_template_id`, `p_actor`, `p_actor_role "eventar_staff"`; prints only the hex hash |

**Register steps**, in order, with `privileged_client()` (PostgREST):
1. Validate the map (`FieldMap`); the SHA-256 of `--pdf` must equal `template_sha256`, else exit `1`.
2. `GET /rest/v1/accrediting_bodies?short_name=eq.<name>&select=id`; not exactly one row: exit `1`.
3. `GET /rest/v1/documents?storage_path=eq.rag/templates/<sha>.pdf&select=id,body_id,family`. A row with another `body_id` or family: exit `1` (`template already registered for another body`). No row: `POST /rest/v1/documents` with `{"scope_type":"global_authority","body_id":"<id>","family":"template_form","source_filename":"<base name of --pdf>","source_mime":"application/pdf","source_sha256":"\\x<sha>","storage_path":"rag/templates/<sha>.pdf"}` and `Prefer: return=representation`.
4. `GET /rest/v1/document_versions?document_id=eq.<id>&declared_version=eq.<text>&select=id`. More than one row: exit `1`. No row: `POST` `{"document_id","declared_version","parser_policy_version":"forms-v1"}` with `Prefer: return=representation`.
5. Only with `--supersedes`: `POST /rest/v1/rpc/rag_link_form_revision` with `p_document_version_id` (the id from step 4), `p_superseded_template_id`, `p_actor`, `p_actor_role: "eventar_staff"`. On an error, exit `3` and create no template. On success, read the old form: `GET /rest/v1/form_templates?id=eq.<superseded id>&select=document_versions(document_id)`, then `GET /rest/v1/form_templates?map_status=eq.approved&select=id,document_versions!inner(document_id)&document_versions.document_id=eq.<document id>`. Print one stderr line `{"code":"superseded_form","document_id":"<document id>","approved_template_ids":[...]}`. A non-empty list means the old form stays in use until the new map is approved. Older forms further back in the chain are not listed. A second run returns the same link.
6. `POST /rest/v1/rpc/rag_create_form_template` with `p_document_version_id`, `p_fill_method`, `p_page_count`, `p_extraction_tool_version`, `p_value_registry_version`, `p_fields` (the map's `fields`), `p_actor`, `p_actor_role: "eventar_staff"`.

**Revised forms (`README.md`, section "Forms", says all of this):**
- A publisher's revised PDF is a new document. Register it with `--supersedes <template id of the old form>`. Without the flag the two forms are not linked, and both can hold an approved map.
- Before `register --supersedes`, run `show --template-id <old>` and check `source_filename` and `declared_version`.
- Record, for every `register` run: the PDF, its `--out` map file, the body short name, the declared version, the printed template id and the `--supersedes` id. No command exports a map or lists template ids or links.
- Every procedure below ends with `show` on each form: check which template is `approved`.
- A forgotten flag: run `register` again with it. This also creates one more draft map of the new form.
- A wrong link: (1) `unlink --template-id <the id that was passed to --supersedes> --reason <why>`; check the `unlinked` line names the two files you meant; (2) `register` the new PDF with `--supersedes <correct old template id>`; (3) restore the wrongly replaced form (below); (4) approve a draft of the new form.
- A link in the wrong direction: (1) `unlink` as above; (2) `register` the NEWER PDF with `--supersedes <template id of the OLDER form>`; (3) review and approve a draft of the newer form. The older form stays in use until step 3.
- Restore a retired map (run `unlink` first if a newer form replaced it): (1) `register` the same PDF and map with exactly the `declared_version` of the map that was approved; (2) review every field; (3) `approve`. Citations are not copied, and this card has no command that adds one: a map with a field that needs a citation cannot be restored, so stop and tell Ivan. If `approve` says `a newer revision of this form already has an approved map`, `unlink` is still missing (the map it names can be retired). If it says `template document version is not approved`, check that your version text matches exactly and register again with the exact text; if it already matches, stop and tell Ivan. Never run `approve-document` during a restore. On any other `approve` error, stop and tell Ivan. Never use another `declared_version` to get past a refusal.
- A withdrawn revision (the publisher withdraws the new PDF, so the old form must be in use). Before any change, run `show` on every template id you recorded for both PDFs. The old form NEEDS A RESTORE if none of its ids is `approved`. Stop, change nothing and tell Ivan if one of these is true: a later revision of the withdrawn form exists (check your records of every `register --supersedes` run); both PDFs are versions of one document; you may be missing a template id of the withdrawn PDF; the old form needs a restore and has a field with `needs_citation` true; the old form needs a restore and you lack its PDF, map file or body short name. Then: (1) `retire` the template of the withdrawn PDF that is `approved`, after checking its `source_filename` and `declared_version`; if none is approved, skip this step; (2) `unlink --template-id <the old form's id that was passed to --supersedes> --reason <why>`. Never before (1): `unlink` accepts that order, and both forms can end up approved; if you did, run (1) now. If `unlink` says `the form has no revision to unlink` and the id is the old form's, there is no link to remove; (3) only if the old form needs a restore, restore it (above). `show` prints no effective dates, so the restore can still be refused; then no form is approved: tell Ivan at once; (4) finish only when `show` says no template of the withdrawn PDF is `approved` and one template of the old form is `approved`; (5) tell Ivan: no command records the withdrawal, so a new map of the withdrawn PDF can still be approved. Never run `approve-document`, `approve` or `register --supersedes` for the withdrawn PDF again.
- `retire` cannot be undone. Before it, run `show` and check `source_filename`, `declared_version` and that `map_status` is `approved` (`template map is not approved` means it is a draft or already retired). A map retired by mistake is restored like any retired map; one with a field that needs a citation cannot be.
- A middle edition that arrives late (E1 replaced by E3, then E2 appears): (1) `unlink` with E1's id; (2) `register` E2 with `--supersedes <E1 template>`; (3) `register` E3 again with `--supersedes <E2 template>`. Approve nothing until step 3 succeeds. The E2 draft and the extra E3 draft are not for approval.
- Never register an altered copy of a PDF to get past a refusal.

**Order inside every command except `extract`:** (a) import `settings`, `auth` and `privileged` inside the handler, never at module top, so `extract` runs with no environment (a missing variable prints its name, exit `1`); (b) read `RAG_STAFF_JWT`, call `verify_token` and `resolve_staff`, require role `eventar_staff`, pass `claims["sub"]` as `p_actor` (missing token, `NotAuthorised` or another role: exit `2`; `AuthUnavailable`: exit `4`); (c) validate input; (d) call the database. Every database call in `worker/forms.py` uses `privileged_client()`.

**Exit codes:** `0` ok; `1` invalid input, including argument errors (override the `argparse` default of 2), `ExtractError`, validation errors, an id that is not a UUID, and an unknown template id in `show` and `approve-document` (`approve`, `review`, `retire`, `unlink` and the `--supersedes` link pass the function's own error through as `3`); `2` not authorised; `3` database or function error (print the response `message` field only; a transport error prints `database unreachable`); `4` auth service unavailable. Never print or log a token or an email.

**Tests.** `test_forms_extract.py`: PDFs built in the test with `reportlab` (text field, checkbox, required flag, `/TU`, radio skipped, duplicate name, no form, encrypted, overlay build). `test_forms_cli.py`: `verify_token`, `resolve_staff` and `privileged_client` are monkeypatched, no network; wrong role exits `2`; bad map exits `1`; hash mismatch exits `1`; an argument error exits `1`; a non-UUID `--supersedes` exits `1` with no database call; with `--supersedes` the calls run in the order version, link, template; a link error exits `3` and `rag_create_form_template` is not called; the `superseded_form` line appears on stderr with the approved template ids of the old document and standard output holds only the template id; `unlink` sends the four arguments to `rag_unlink_form_revision`, a non-UUID id or a missing `--reason` exits `1` with no database call, and a function error exits `3` and prints no `unlinked` line; success prints one `unlinked` line per returned id; `retire` sends the four arguments to `rag_retire_form_map`, a non-UUID id or a missing `--reason` exits `1` with no database call, a function error exits `3` and prints no `retired` line, and success prints one `retired` line. `test_forms_integration.py`: create an organisation, a body `B9F2A-<run>`, and an `eventar_staff` user the way `tests/test_two_org_isolation.py` does; get a token by password grant; set `RAG_STAFF_JWT`; run `extract` on a generated PDF, set every `needs_citation` to `false` (citations need Stage 3 chunks), then call `main(argv)` in process for `register` → `approve-document` → `show` → `review` each field → `approve`; then, for a second generated PDF with different bytes, `register --supersedes <first template id>` → `approve-document` → `review` each field → `approve`, and `show` of the first template prints `map_status` `superseded`; then `unlink --template-id <first template id> --reason test` exits `0`, a second run exits `3`, and `show` of the first template still prints `superseded`; then `retire --template-id <second template id> --reason test` exits `0`, a second run exits `3`, and `show` of the second template prints `superseded`. Teardown order: staff row over HTTP; then, as the one exception to R2.3 item 4 (teardown only, because the API role cannot delete the approval and form rows, and the other listed rows depend on them), local `psql` (`shutil.which("psql")`, else `/opt/homebrew/opt/libpq/bin/psql`, with `postgresql://postgres:postgres@127.0.0.1:54322/postgres -v ON_ERROR_STOP=1`, run from a `finally` block, selecting rows by the ids this run created) deletes this run's `form_field_citations`, `form_fields`, `form_templates`, `document_relationships`, `document_approvals`, `document_versions`, `documents`, `accrediting_bodies`, `organisations`; then the auth user over HTTP. Assert none remain (audit rows stay).

**Done when:** with the stack up, `uv run pytest -q` passes and its output shows the integration tests ran; the other R2.3 item 8 gates pass; the import-boundary and banned-algorithm tests still pass.

#### B9-F3-A — value resolvers and fill engine (`typescript`)

**Needs:** B9-F1-A applied locally. Ivan's go for the three npm packages (R3.9 item 3) in the dispatch message; without it, `STATUS: BLOCKED`.

**Create or edit, nothing else:** `lib/forms/valueSources.ts`, `lib/forms/resolveValues.ts`, `lib/forms/fillPdf.ts`; `lib/forms/valueSources.test.ts`, `lib/forms/resolveValues.test.ts`, `lib/forms/fillPdf.test.ts`; `tests/rls/form_value_resolvers.rls.test.ts`; `package.json` and `pnpm-lock.yaml`; `docs/plans/rag/B9-F3-A.md`. No file under `app/` or `components/`. No server action, route, migration or UI.

**Packages:** `pnpm add --save-exact @cantoo/pdf-lib@2.11.1 html-entities@2.6.0` and `pnpm add -D --save-exact pdfjs-dist@6.5.438`. `html-entities` is a peer dependency of the first. Do not add upstream `pdf-lib` (last release 2021) or a font package.

**Skills:** `eventar-static-gates`, `eventar-fixture-leak-cleanup`.

**`valueSources.ts`:**
- `VALUE_REGISTRY_VERSION = 'vr-1'`; `VALUE_SOURCES`: the 19 strings of the spec SQL check constraint, same order, `as const`.
- `FormMapSchema` (zod; every object `.strict()`): `template_sha256` (64 lower-case hex), `fill_method` (`acroform|overlay`), `page_count` (int ≥ 1), `value_registry_version` (literal `vr-1`), `fields` (at least 1) of `{field_key: /^[a-z0-9_]{1,64}$/, pdf_field_name: string|null, page: int ≥ 1, rect: {x ≥ 0, y ≥ 0, w > 0, h > 0}|null, field_type: 'text'|'date'|'number'|'checkbox'|'signature', required: boolean, condition: {field_key, equals}|null, value_source: z.enum(VALUE_SOURCES)}`. Refinements: unique `field_key`; no non-null `pdf_field_name` twice; `acroform` needs every `pdf_field_name`; `overlay` needs every `rect`; `page ≤ page_count`; a condition names another existing field; `signature` implies `attendee_entered`. Export type `FormMap`. A test strips the extra Python keys (`template_filename`, `extraction_tool_version`, `label_text`, `needs_citation`) before parsing a draft map.

**`resolveValues.ts`:** the source-to-column table in R3.4 is binding; read it first.

```ts
export async function resolveValues(
  clients: { self: SupabaseClient; eventReader: SupabaseClient },
  args: { map: FormMap; bodyId: string; registrationId: string | null; attendeeValues: Record<string, string> },
): Promise<Record<string, string | null>>   // keyed by field_key, one key per map field
```

- `self` is the attendee's own security-rule client (`supabaseAnonServer()` in the app; never `supabaseServer()`, which has a service-role review bypass). The user id and email come from `self.auth.getUser()`. An error or no user throws `Error('not_signed_in')`. `practitioner.email` is null unless `email_confirmed_at` is set.
- `eventReader` is used for one query only: the `events` row whose id came from the caller's own registration row. In the app the caller passes `supabaseAdmin()`: a service-role lookup like those in `app/account/actions.ts`, narrowed here to one id, not deleted, status `published` or `completed`, because an attendee can read only `published` events. Tests pass the test `admin` client.
- Queries (spell each row type; run a query only if some field needs it; any query error throws `Error('query_failed')`):
  1. `users`: `first_name,last_name,full_name,salutation,phone,phone_country_code`, `.eq('id', uid).maybeSingle()`.
  2. `professional_profiles`: `workplace_text,department_text`, `.eq('user_id', uid).maybeSingle()`.
  3. `practitioner_licences`: `licence_number,licence_type,track,cycle_started_on`, `.eq('user_id', uid).eq('body_id', bodyId).eq('status','verified').order('is_primary',{ascending:false}).order('verified_at',{ascending:false,nullsFirst:false}).order('id').limit(1).maybeSingle()`.
  4. `registrations` (self): `event_id,check_in_at,status`, `.eq('id', registrationId).eq('user_id', uid).maybeSingle()`. `registrationId` null, no row, or status `cancelled`: every `event.*` and `attendance.*` value is null.
  5. `events` (eventReader): `title,venue_name,organized_by,start_time,end_time,timezone`, `.eq('id', event_id).is('deleted_at', null).in('status', ['published','completed']).maybeSingle()`.
- `practitioner.full_name` is null when `first_name` or `last_name` is blank (the sign-up default is the email prefix, rewritten only when both names are saved).
- `event.organiser_name`: the non-blank `name` strings in the `organized_by` array, joined with `, `; none → null.
- Dates: timestamps through `Intl.DateTimeFormat('en-GB', {day:'2-digit', month:'2-digit', year:'numeric', timeZone: events.timezone})`; `cycle_started_on` by reversing its `YYYY-MM-DD` parts. `attendance.check_in_date` is null when the event row is null.
- Every value is trimmed; an empty string is null.
- Typed input is read only for `attendee_entered` fields, and only when `Object.hasOwn(attendeeValues, field_key)`. It must be a string of at most 500 characters, measured before trimming, else throw `Error('invalid_attendee_value')`. Every other key is ignored: typed input never replaces a record value. Build the result with `Object.fromEntries`.

**`fillPdf.ts`:**

```ts
export const FILL_ENGINE_VERSION = 'fill-v1';
export type UnfilledReason = 'missing_value'|'condition_not_met'|'unsupported_characters'|'field_not_found'|'too_long'|'invalid_value'|'signature_not_filled';
export class FormFillError extends Error {
  constructor(readonly code: 'template_mismatch'|'unreadable_template'|'unsupported_template') { super(code) }
}
export async function fillForm(templateBytes: Uint8Array, map: FormMap, values: Record<string,string|null>,
  opts: { draft: boolean }): Promise<{ pdf: Uint8Array; unfilled: { field_key: string; reason: UnfilledReason }[] }>
```

`fillForm` does not check approval. Put that in a comment on the function and in the hand-back: the F6 caller builds `map` and `bodyId` on the server from one approved `form_templates` row, never from client input.

**Order before the loop:** SHA-256 of the bytes equals `map.template_sha256` (`template_mismatch`) → load (`unreadable_template` on failure, which includes encryption) → page count equals `map.page_count` (`template_mismatch`) → the AcroForm dictionary has no `/XFA` key, checked before `getForm()` (`unsupported_template`) → in `overlay` mode: the PDF has no form field, every page used has rotation 0 and a crop box starting at (0,0), and every `rect` lies inside that box (points, origin lower-left), else `unsupported_template` (`ponytail:` comment: add the transform when a real template needs it) → embed Helvetica → in `acroform` mode clear every text field, dropdown, option list and radio group, uncheck every checkbox, and delete `/DV` and `/RV` from every field, so no selected or typed value in the template survives; and remove every signature field, in draft and final (each still reports `signature_not_filled`).

**Loop:** fields in map order; `values` is read only through `Object.hasOwn` (a missing key is null); each field ends as filled or with the **first** matching reason:

1. `signature` → `signature_not_filled`.
2. `condition` set and the normalised `values[condition.field_key]` differs from `condition.equals` → `condition_not_met`. One level only; no chaining.
3. Normalise: replace each run of `\r`, `\n`, `\t` with one space; trim.
4. Value null or empty → `missing_value`.
5. Any code point not in `font.getCharacterSet()` → `unsupported_characters` (this includes Chinese until R3.9 item 6).
6. `acroform`: find the field in `form.getFields()` whose name equals `pdf_field_name`. `text`, `date` and `number` need a `PDFTextField`; `checkbox` needs a `PDFCheckBox`; absent or another class → `field_not_found`.
7. `checkbox`: `true` ticks; `false` counts as filled and stays unticked; anything else → `invalid_value`. In `overlay` mode a ticked box is an `X`, size `min(rect.w, rect.h) * 0.8`, centred in the rectangle.
8. No format check on `date` or `number`.
9. `acroform` text → `too_long` if longer than the field's maximum length, or, for a single-line field, if the Helvetica width at the field's size exceeds any of its widget widths minus 2. The size is the number before `Tf` in the widget's `/DA`, else the field's, else the form's; absent or 0 means 6. Multiline overflow is not checked: mark it with a `ponytail:` comment and say so in the hand-back.
10. `overlay` text: start `size = min(10, rect.h * 0.7)`; while the text is wider than `rect.w - 2` and `size - 0.5 >= 6`, subtract 0.5; if `size < 6` or still too wide → `too_long`. Draw at `x = rect.x + 1`, `y = rect.y + (rect.h - size * 0.7) / 2`.

After the loop: `acroform` calls `form.updateFieldAppearances(font)`. `draft: true` draws `DRAFT: not reviewed` on every page (size 48, grey, opacity 0.3, rotated 45 degrees, centred) and does not flatten. `draft: false` draws no mark and, in `acroform` mode, calls `form.flatten()`; the final PDF is signed on paper or with an image, and the hand-back says so. Nothing is logged; no value appears in an error message.

**Tests (write first).** Templates are generated inside the test with `@cantoo/pdf-lib`; no PDF file is committed. Text is read back with `pdfjs-dist/legacy/build/pdf.mjs`.
1. `acroform` draft: reopen with the library; each text and checkbox value equals the input; the page text contains `DRAFT: not reviewed`; a value typed or selected in the template beforehand (a text field, a dropdown and a radio group), with no resolved value, comes out empty, no field dictionary keeps it in `/DV` or `/RV`, and no signature field remains. No stream in the saved draft or final bytes, decompressed, contains the pre-typed text-field value as literal or hex text; if one does, delete the old widget `/AP` objects before clearing, and report `STATUS: BLOCKED` if the library cannot.
2. `acroform` final: no form field remains (a signature field included); the page text contains each **text** value; no draft text.
3. `overlay`, `draft: false`: for each filled field, the text items whose origin lies inside its rectangle, joined left to right, equal the expected value: the normalised value for text, `X` for a `true` checkbox, empty for a `false` one. This is `fill_exact_match`; it must be 1.0.
4. One test per `UnfilledReason` and per `FormFillError` code. A Chinese name gives `unsupported_characters`.
5. `valueSources.test.ts`: `VALUE_SOURCES` equals the quoted strings in the `value_source` list of `docs/plans/rag/B9-F1-A-schema-spec.sql`.
6. `resolveValues.test.ts` (fake clients): query error throws; cancelled registration blanks event values; typed input cannot replace a record value; a blank first or last name gives a null full name; an unconfirmed email gives null; date formats in `Asia/Hong_Kong` and `America/New_York` for an instant where the dates differ.
7. `form_value_resolvers.rls.test.ts` (real local database), **entirely inside `describe.skipIf(!process.env.RLS_TESTS)`**, hooks included, so a plain `vitest run` writes nothing anywhere: user A gets A's own values; A passing B's registration id gets null event values; a `completed` event resolves its title; a soft-deleted event does not; no verified licence gives null licence values; a signed-out client throws `not_signed_in`. Reuse the seeded `HKCP` and `PTB` bodies; create one staff fixture and users with prefix `b9f3a-`; licence fixtures use `sqlSuperuser`; delete licences, registrations, events, staff and users with `mustDelete` or `deleteTestUser`; after cleanup, a count of the rows this file created, selected by their recorded ids and by the `b9f3a-` email prefix, is 0 in each of those tables and in `auth.users` (global counts move while other files run).

**Stop** and report `STATUS: BLOCKED` if the library cannot do a behaviour that tests 1 to 4 require.

**Gate environment:** R3.7 item 5. `package.json` may already hold uncommitted edits: record `git diff -- package.json pnpm-lock.yaml` before editing and list which hunks are yours.

**Done when:** the new tests pass; `pnpm exec tsc --noEmit`, `pnpm exec eslint .`, `pnpm exec vitest run`, `pnpm exec next build` and `pnpm test:rls` (under `scratch-demo/locks/test-rls.lock`) run in that order with results in the hand-back. The new database test runs only inside `pnpm test:rls`, so that output must list `form_value_resolvers.rls.test.ts` as run, not skipped.

### R3.8 What "no hard-coded rule packs" requires (P2; not a build card)

A rule pack stays versioned code (`CONTEXT.md`, unchanged). When the first pack is built (Q26 and Milestone C gated), each value in it carries `{source_chunk_id, quote, digest_claim_id | null, approved_by, approved_at}`:

- `source_chunk_id` has an `approved` row in `pack_source_passages` for that pack version.
- `quote` is at most 240 characters and copied character for character from that chunk's `text`.
- A check in the pack's test suite fails when a quote no longer resolves.
- B9 never writes a pack.

The tables `pack_versions`, `pack_sources` and `pack_source_passages` already exist. R3 adds no pack table.

### R3.9 What Ivan still has to decide or supply (recommendation first)

| # | Item | Recommendation | Blocks |
|---|---|---|---|
| 1 | Files | Put rules in `scratch-demo/rag-corpus/` (HKCP, MCHK, Allied Health) and at least three templates in `scratch-demo/rag-forms/` (one fillable PDF, one flat PDF, one DOCX with its PDF copy) | B9-S2-B, B9-S2-D |
| 2 | Allied Health bodies | Only `PTB` has a body row. Add a row for each further board you supply; without one its rules cannot be cited | F4 |
| 3 | New packages (veto-able; each needs your go in the card's dispatch message) | npm: `@cantoo/pdf-lib` (maintained MIT fork), `html-entities`, and `pdfjs-dist` for tests. Upstream `pdf-lib` has had no release since 2021. Python: `pypdf`, `python-docx` (rule text), `reportlab` (tests), `pypdfium2` and `pillow` (grid pictures) | B9-F2-A, B9-S2-D, B9-F3-A |
| 4 | Stage 3 go | Yes: field citations (F4) need lexical retrieval | F4 |
| 5 | Event facts (veto-able) | Keep a narrow service-role lookup like the account history's. Alternative: a new read rule for attendees (a migration) | F6 wiring |
| 6 | Chinese text | Supply Noto Sans HK Regular (about 5.7 MB OTF), or allow its download. A follow-up card adds it, proven by a rendered page, not by text extraction alone | Chinese values |
| 7 | `lib/forms/` placement | Admitted with B9 as a read-only consumer of the map; final placement decided with `form_submissions` at F6 | none now |
| 8 | At F6 | Decide: a narrow E2 exception so attendees read approved `form_*` rows; the block that owns `form_submissions`; where template files are stored; whether a blank record value may be typed over; what happens when a cited rule is superseded **after** a map is approved (nothing re-checks it today; recommend the screen refuses such a map) | F6 |
| 9 | Earlier items | R2.8 items 3 to 8 are unchanged | as R2 |
| 10 | R3 files are not committed | Say "commit" before the cards are handed out. Until then each card runs in the shared checkout. The spec SQL must be committed no later than the S2-C and F3-A tests, which read it | card dispatch from a worktree |
| 11 | Pre-typed template values (veto-able) | Clear every field value (text, checkbox, dropdown, list, radio) before filling, so a sample value cannot reach a submission. Cost: a read-only field holding printed text is cleared too | B9-F3-A |
| 12 | Full name (veto-able) | Leave it blank when the first or last name is blank, rather than risk printing the email prefix the sign-up default stores | B9-F3-A |
| 13 | Other `.env.local` values during gates (veto-able) | Accept, as the MVP §4 recipe does: the three local Supabase values override. Alternative: run gates in a copy without `.env*` | none |

## Revision R4 — Stage 3 cards (2026-12-08)

R4 writes the Stage 3 cards that R3.6 deferred to the S2 hand-back. It changes one R2.6 value (the first format) and nothing else in R2 or R3.

### R4.1 Rulings (Ivan, 2026-12-08)

1. "stage 3 go".
2. **First format: PDF, parsed with `pypdf`** ("PDF via pypdf (Recommended)").
   - Why: only one of the 24 approved cases (dev-0012) uses the corpus's one DOCX, so a DOCX-only Stage 3 could not run the "one meaningful evaluation" that the Stage 3 dependencies require. The four PDFs hold 19 of the 20 answerable cases.
   - This amends the R2.6 row "First format". The DOCX parser moves to Stage 5 with the other formats.
   - `pypdf` is already a main dependency, and no card adds a package. Uploads use a raw `application/pdf` body, not multipart, so `python-multipart` is not needed.
3. "Approve all" on the card split below and on six defaults:
   1. **Gate step 4 for FTS-only:** it passes when at least one document version readable by the caller, in a requested family, has an active chunk set. `pipeline_versions.embedding_index` is null. The real index check arrives with the Stage 4 index registry.
   2. **Trace write:** a new definer, `rag_record_retrieval_trace`, granted to `authenticated` only. It sets `caller_id` and `resolved_organisation_scope` from the caller's own staff row. The retrieve path never imports `rag_api.privileged`, directly or through another module (R4.2, `api.py`).
   3. **File store:** the bytes go to `<RAG_STORE_DIR>/<sha256>.pdf`, which defaults to the gitignored `scratch-demo/rag-store/`. `documents.storage_path` is `local:<sha256>`. A Supabase Storage bucket waits for Stage 9.
   4. **Parse-run approval:** automatic when the deterministic QC passes. The QC result goes to `parse_runs.quality_results`.
   5. **Plan edit:** this section, plus marks on R2.6 and R3.6.
   6. **Expected result:** dev-0012 fails by design until Stage 5. `false_pass_rate` above 0 is reported, not tuned (R2.6).
4. Case review done: Ivan approved all 24 development cases and the corpus manifest metadata (`ce24c21`, `9fe22f2`).

### R4.2 Stage 3 constants, paths and shared rules

In every card, a path that does not start with `docs/`, `supabase/`, `tests/rls/` or `scripts/` is relative to `services/rag_api/`.

`src/rag_api/versions.py` (created by B9-S3-B, imported by every later card):

```python
PARSER_NAME = "pypdf"
PARSER_POLICY_VERSION = "pdf-pypdf-v1"
CHUNK_VERSION = "hier-v1+hk-regulator-v1"
WORKER_VERSION = "ingest-1"
RETRIEVER_VERSION = "fts-v1"
GATE_VERSION = "gate-v0-uncalibrated"
```

- **Canonical text of a parse run.** The `text` of its elements in `ordinal` order, joined with `"\n"`. Offsets are Python `str` indexes (code points). Every chunk obeys `chunk.text == canonical[character_start:character_end]`.
- **Hashes.** `content_sha256` (elements and chunks) is the SHA-256 of `text` encoded as UTF-8. It is written to PostgREST as `"\\x" + hexdigest`. **Every SHA-256 that leaves the API** (`content_sha256`, `source_sha256`) is 64 lower-case hex characters, with PostgREST's `\x` prefix stripped. A sha in a PostgREST filter is written `eq.\x<hex>`.
- **Store.** `settings.RAG_STORE_DIR = Path(os.environ.get("RAG_STORE_DIR", str(REPO_ROOT / "scratch-demo" / "rag-store")))`, with `REPO_ROOT = Path(__file__).resolve().parents[4]`. `store.py` reads `settings.RAG_STORE_DIR` at call time, so tests can monkeypatch the attribute.
- **Eligible version.** `review_status = 'approved'` and `lifecycle_status not in ('superseded','withdrawn','archived')`. This is the forms definers' test (`20261203100000…:90`).
- **`src/rag_api/api.py`** (created by B9-S3-C). It holds:
  - `ApiError`, moved from `main.py`;
  - `current_staff`, moved from `main.py`, which keeps serving `/whoami`;
  - the new `current_caller -> Caller`, where `Caller = (token: str, claims: dict, staff: Staff)` is a frozen dataclass;
  - the FastAPI handler that turns `RequestValidationError` into HTTP 400 `INVALID_REQUEST`.

  `api.py` never imports `rag_api.privileged`. `main.py` imports from `api.py` and includes the routers. `actor` in a definer call means `p_actor = caller.claims["sub"]` and `p_actor_role = caller.staff.role`.
- **PostgREST errors.** On any non-2xx response, the SQLSTATE is `response.json()["code"]`; PostgREST returns HTTP 500 for `55000` and `P0002`, so the status is not used. Mapping:
  - `55000` is a state error.
  - `P0002` is not found.
  - `23505` is a unique violation.
  - `22023` and every `23***` other than `23505` are invalid input.
  - `42501` is not authorised.
  - Retriable, and only these: `httpx.TransportError`, codes `08***` or `53***`, or a 5xx whose body has no `code`.
- **Worker error codes**, sent to `rag_fail_processing_job`:
  - non-retriable: `SOURCE_MISSING`, `SOURCE_HASH_MISMATCH`, `PARSE_ERROR`, `INTERNAL_ERROR` (any other exception);
  - retriable: `DB_UNAVAILABLE`;
  - QC codes, which end the job in `qc_failed`: `QC_NO_TEXT`, `QC_OCR_REQUIRED`, `QC_CHUNK_INVARIANT`.
- **Shared stack.** Tests and tools claim only their own job (`p_document_version_id` on `rag_claim_processing_job`; `--version` on the worker). Python integration tests follow `tests/test_forms_integration.py`:
  - Fixture prefix `B9S3<letter>-<run>`, with `run = uuid4().hex[:8]`. Tokens come from a password grant.
  - Teardown runs in `finally` blocks, in the order of `tests/test_forms_integration.py:273-276`:
    1. Delete the staff rows over HTTP. `staff.organisation_id` has no cascade, so the staff rows go before their organisations.
    2. One local `psql` block (the B9-F2-A exception) deletes, in this order:
       1. `retrieval_traces` whose `resolved_organisation_scope` is one of this run's organisations;
       2. set `active_parse_run_id` and `active_chunk_set_id` to null;
       3. `chunks`, then `parsed_elements`, then `parse_runs`;
       4. `processing_jobs`, then `document_approvals`;
       5. `document_versions`, then `documents`, then `accrediting_bodies`, then `organisations`.
       The block selects rows by the ids this run created.
    3. Delete the auth users over HTTP.
  - Assert 0 rows remain; audit rows stay.
  - Each test deletes the store files it wrote.
- **Gates** for every card follow R2.3 item 8, with the R3.7 item 5 env prefix. `pnpm test:rls` runs only in B9-S3-A, under the `scratch-demo/locks/test-rls.lock` lock (MVP plan §4, Locks).

### R4.3 Stage map

| Card | Lane | Needs | Content |
|---|---|---|---|
| **B9-S3-A** | sql | Stage 1 applied locally | lexical index, lexical search, trace definer, 9 job definers |
| **B9-S3-B** | python | none (no database) | PDF parser adapter, chunker, parse and chunk QC |
| **B9-S3-C** | python | S3-A applied, S3-B DONE | `api.py`, registration and job routes, worker |
| **B9-S3-D** | python | S3-C DONE | `POST /retrieve`, retriever, gate, trace, `scripts/rag/query.sh` |
| **B9-S3-E** | python | S3-D DONE | corpus ingestion tool, live evaluation pipeline, case loader, first numbers |
| F4 | | Stage 3 DONE | written at the S3-E hand-back (R3.6) |

S3-A and S3-B may run in parallel. The others run in order.

#### B9-S3-A — lexical index, search, trace and job definers (`sql`)

**Create:**
- `supabase/migrations/20261208100000_rag_stage3_lexical_and_jobs.sql`, a byte copy of `docs/plans/rag/B9-S3-A-schema-spec.sql`. The spec is proven: on 2026-12-08 it was applied inside `BEGIN … ROLLBACK` on the local stack. Every one of its 11 functions was called, every refusal gave the expected SQLSTATE, and the database was clean afterwards (17 `rag_%` functions, 53 public tables, no `fts` column).
- `tests/rls/rag_stage3.rls.test.ts`.
- `docs/plans/rag/B9-S3-A.md`.

**Apply, in this order:**
1. Take the `test-rls.lock`.
2. Replay inside a transaction that rolls back:
   ```bash
   ( echo 'begin;'; cat supabase/migrations/20261208100000_rag_stage3_lexical_and_jobs.sql; echo 'rollback;' ) | /opt/homebrew/opt/libpq/bin/psql postgresql://postgres:postgres@127.0.0.1:54322/postgres -v ON_ERROR_STOP=1 -q
   ```
   It must exit 0.
3. Run `supabase migration up --local`. Never `db reset`.

**Test file.** Use the `run = fixtureCode('B9S3A')` helper (`tests/helpers/clients.ts:141`) and `sqlSuperuser` / `sqlSuperuserQuery`, as in `tests/rls/rag_audited_table_writes.rls.test.ts`.

Fixtures:
- **Organisation:** one, inserted with the admin client.
- **Users:** one `eventar_staff` user, and one confirmed user with no staff row.
- **Rows inserted with `sqlSuperuserQuery`:**
  1. One document `{scope_type:'global_authority', body_id:<HKCP body of a seeded organisation, looked up by short_name 'HKCP' with limit 1>, family:'body_rule_source', storage_path:'rag/B9S3A/<run>'}`.
  2. One version `{review_status:'approved', lifecycle_status:'active', parser_policy_version:'pdf-pypdf-v1'}`.
  3. One parse run with `status:'approved'`.
  4. A parent chunk and a child chunk, sharing one `chunk_set_id`:
     - parent: `text = 'Journal reading'`, `text_for_embedding = E'HKCP | proof | v1 | effective n/a\n5\n\nJournal reading'`, `parent_chunk_id` null;
     - child: `text = 'Journal reading earns 5 points per year.'`, `text_for_embedding = E'HKCP | proof | v1 | effective n/a\n5\n\nJournal reading earns 5 points per year.'`, `parent_chunk_id` = the parent.
  5. Set the version's `active_chunk_set_id` to that set. Leave `active_parse_run_id` null.

Test, in this order:
1. **Execute grants:**
   - Each of the 9 job functions as `anon` and as `authenticated` gives `42501`.
   - `rag_lexical_search` as `anon` and as `service_role` gives `42501`.
   - `rag_record_retrieval_trace` as `anon` and as `service_role` gives `42501`.
2. **Search.** Call `rag_lexical_search('journal reading', ['body_rule_source'])` as the staff user. Only the rows whose `document_version_id` is the fixture version are asserted, because other ingested documents, such as the S3-E corpus baseline, may match too. Among them is exactly the child chunk, with `rank > 0`, `review_status = 'approved'` and `scope_type = 'global_authority'`. The parent matches the words too, but its id is absent. The same call with `['accreditation_letter']` returns no row for the fixture version. The user with no staff row gets 0 rows in total.
3. **Trace.** Call `rag_record_retrieval_trace(<uuid>, 'journal reading', 'rule_lookup', [child id], {"<child id>":1}, 'pass', [], {"gate":"gate-v0-uncalibrated"}, {})`.
   - As the user with no staff row: `42501`.
   - As the staff user: it returns the uuid. The row, read with `sqlSuperuserQuery`, has `caller_id` = the user's auth id, `resolved_organisation_scope` = that staff row's organisation, `original_query` null, `resolved_query_class = 'requirement'` and `classification_source = 'default'`.
4. **Jobs, as `service_role`.** Every claim passes `p_document_version_id` = the fixture version.
   1. `rag_enqueue_processing_job(version,'ingest','B9S3A-<run>-1')` returns an id. A second call with key `-2` gives `23505`.
   2. The claim returns that job with `attempt_count = 1`. A second claim returns no row.
   3. A heartbeat by `'w2'` gives `55000`. `rag_advance_processing_job(job,'w1','chunked')` gives `55000`.
   4. Advance through `parsed`, `chunking` and `chunked`, then complete. The row reads `indexed` and `index`, with `completed_at` set.
   5. Enqueue with key `-3` and claim it. `rag_fail_processing_job(job,'w1','PARSE_ERROR','x',true)` returns `queued`, with `next_attempt_at` 60 s ± 5 s ahead.
   6. Set `next_attempt_at = now()` with `sqlSuperuser`, then claim again: `attempt_count = 2`.
   7. Fail with `('QC_EMPTY','x',false)`: it returns `qc_failed`.
   8. `rag_retry_processing_job(job, null, 'system')` brings it to `queued`; a second retry gives `55000`.
   9. `rag_request_job_cancel` on the queued job returns `cancelled`. Retry, then claim.
   10. `rag_request_job_cancel` returns `parsing`, and a heartbeat now returns true. `rag_finish_cancelled_job` makes it `cancelled`.
   11. Retry, then claim with `p_lease_seconds = 10`. Set `lease_expires_at` into the past with `sqlSuperuser`. `rag_requeue_expired_jobs()` returns at least 1, and the job reads `queued` with `error_code = 'LEASE_EXPIRED'`.
5. **Direct writes.** A direct `update` of `processing_jobs` as `service_role` gives `42501`.

**Teardown** uses `sqlSuperuser`, in this order:
1. traces with this run's query ids;
2. jobs with key prefix `B9S3A-<run>-`;
3. set the version's `active_chunk_set_id` to null;
4. chunks (children first);
5. parse runs, versions, documents;
6. staff rows and auth users;
7. the organisation.

Then assert 0 rows remain for each.

**Done when:**
- the migration is applied locally;
- `pnpm test:rls` passes, run under the lock, including `rag_stage3.rls.test.ts`;
- the R2.3 item 8 gates pass;
- the hand-back states the `credit_ledger` count before and after `pnpm test:rls`, and nothing is deleted from it.

#### B9-S3-B — PDF parser, chunker and QC (`python`, no database)

**Create:**
- `src/rag_api/versions.py` (R4.2).
- `src/rag_api/parsers/__init__.py` and `src/rag_api/parsers/pdf.py`.
- `src/rag_api/chunkers/__init__.py` and `src/rag_api/chunkers/hierarchical.py`.
- `tests/test_parser_pdf.py` and `tests/test_chunker.py`.
- `docs/plans/rag/B9-S3-B.md`.

**Edit:** `pyproject.toml`: add the pytest marker `"corpus: needs PDFs in scratch-demo/rag-corpus/"`.

**Tables:** `pypdf` gives no table structure, so `is_table` is always False in Stage 3. The R2.6 table rules start in Stage 5.

**Types** (frozen dataclasses in `parsers/pdf.py`):
- `Element(ordinal: int, element_type: str, text: str, page: int, line_start: int, line_end: int, level: int | None, number: str | None)`.
  - `ordinal` starts at 0.
  - `element_type` is `"heading"`, `"paragraph"` or `"list_item"`.
- `ParseResult(elements: list[Element], warnings: list[dict], page_count: int, empty_pages: list[int])`.

**`parse_pdf(data: bytes) -> ParseResult`.** It raises `ParseError` (its own class) when `pypdf` raises or `reader.is_encrypted`. Steps, per page `p` (1-based):
1. **Lines.** Split `page.extract_text()` on `"\n"` and `strip()` each line. Drop blank lines. Number the remaining lines from 1 per page; these numbers are `line_start` and `line_end` and stay fixed through the removals.
2. **Page numbers.** Drop a line that matches `^(page\s+)?\d+(\s*(of|/)\s*\d+)?$` (case-insensitive). Record one warning `{"code":"page_number_removed","count":n}`. Known limit: a lone number in a flattened table is dropped too.
3. **Running lines.** The key of a line is its text with every digit run replaced by `#`. A key that appears among the first 2 or the last 2 lines left on at least 3 pages, and on at least half the pages, is a running line. Drop it at those positions. Record one warning per key: `{"code":"running_line_removed","sha256":<hex of the key>,"count":n}`.
4. **Contents.** A line matching `^(table of )?contents$|^目錄$` (case-insensitive) is dropped, together with the following lines that match `\.{3,}\s*\d+$` or `\t\d+$`. The run stops at the first line that matches neither, or after 200 lines; it may cross pages. Record `{"code":"toc_removed","count":n,"first_page":a,"last_page":b}`.
5. **Start lines.** A line that matches a heading regex row (R2.6, levels 1 to 9) is a *start line* only if one of these holds:
   - it is the first line left on its page;
   - the previous line left ends in one of `. ! ? ; : 。 ！ ？ ； ：`;
   - the previous line left is a heading candidate (see 6).

   Otherwise the line is plain text. This guard stops wrapped lines such as "90 points are…" from becoming headings.
6. **Heading candidates.** A start line at regex level 1 to 7 is a heading candidate when all of these hold:
   - It has 12 words or fewer. Words are `line.split()`, with the number included. For a line where more than half the non-space characters are in `[一-鿿]`, the limit is 30 characters or fewer.
   - It does not end in `.`, `;`, `:`, `,`, `。`, `；`, `：` or `，`.
   - The next line left is a start line, begins with an upper-case letter or a digit, is on another page, or does not exist. Wrapped clause text usually begins lower-case.
7. **Blocks.** A block begins at each start line, at each line after a line that ends in a sentence end (the step 5 set), and at the first line left on a page. It takes the following lines until the next block begin, a heading candidate, or the page end. A heading candidate is always a one-line block. Block text is the lines joined with one space. No block spans two pages.
8. **Elements.** One element per block, numbered `ordinal` 0… in order:
   - a heading candidate is a `heading`, with `level` = its regex level;
   - a start line at level 8 or 9 is a `list_item`, with `level` 8 or 9;
   - a start line at level 1 to 7 that is not a heading candidate is a clause: a `paragraph` with `level` and `number` set;
   - any other block is a `paragraph` with `level` and `number` None.
9. **Levels and numbers.**
   - Dotted row: `level = 2 + len(group(1).split("."))`, so `5` and `5.` give 3 and `5.2.1` gives 5; `number = group(1)`.
   - Levels 8 and 9: `number = "(" + group(1) + ")"`.
   - Every other row: `number = group(0).strip()`.
   - `(i)` rule: `(i)`, `(v)` and `(x)` are level 8 when the last `list_item` since the last heading or clause has number `(h)`, `(u)` or `(w)`. Otherwise they are level 9.
10. **Empty pages.** `empty_pages` lists the pages with no line left after steps 2 to 4.

**`qc_parse(result) -> tuple[bool, str | None, dict, list[dict]]`** returns `(ok, code, quality, warnings)`:
- `QC_NO_TEXT` when there are no elements.
- `QC_OCR_REQUIRED` when more than half the pages are empty.
- Otherwise ok.
- `warnings` gains `{"code":"empty_page","page":p}` per empty page.
- `quality = {"page_count":…, "empty_pages":[…], "element_count":…, "heading_count":…}`.

**`chunkers/hierarchical.py`** exports:
- `canonical_text(elements) -> str`.
- `section_paths(elements) -> list[list[str]]`: per element, the heading stack in force at that element, including the element itself when it is a heading. The worker writes it to `parsed_elements.section_path`.
- `chunk(elements, *, body_short_name: str | None, source_title: str, declared_version: str, effective_from: str | None) -> list[Chunk]`. The caller passes `source_title = Path(source_filename).stem` and `effective_from` as `YYYY-MM-DD` or None.

**`Chunk`** is a frozen dataclass. Its fields are `key: int`, `parent_key: int | None`, `ordinal: int`, `section_path: list[str]`, `page_start: int`, `page_end: int`, `text: str`, `text_for_embedding: str`, `character_start: int`, `character_end: int`, `token_count: int` and `element_ordinals: list[int]`. `key` is the index of the chunk in the returned list and equals `ordinal`.

**Chunking steps, in this order:**
1. **Sections.** Walk the elements with a heading stack. A heading of level L pops every entry of level ≥ L, then pushes itself. A section is one heading (or the document start) plus the non-heading elements up to the next heading of any level. A section's `section_path` is the stack's heading texts after its own heading is pushed; it is `[]` before the first heading. A section with no non-heading element emits nothing.
2. **Leaves.** Each non-heading element is a leaf. Its `section_path` is the section path, plus its `number` when it is a clause or list item.
3. **Split.** A leaf over 512 tokens is cut so that each piece has ≤ 512 tokens. Cut after the last sentence end (the R2.6 set) that is followed by whitespace, with the cut at or before token 512. If there is none, cut at the last whitespace before token 512. The next piece starts at the first non-whitespace character after the cut. Repeat on the rest. The R2.6 "target 350" is not used in Stage 3.
4. **Merge,** within one section, one left-to-right pass:
   - Walk the pieces. While the current piece is under 64 tokens and a next piece exists in the same section, merge the current piece into the next when the result has ≤ 512 tokens. The merged result becomes the current piece and is tested again.
   - When the last piece of a section is still under 64 tokens, it merges into the previous piece when the result has ≤ 512 tokens.
   - A merged chunk takes its first piece's `section_path`. Its text is the canonical slice from the first piece's start to the last piece's end.
   - Worked example, one section: paragraph 45 tokens, clause 22, `(a)` 10, `(b)` 10. Paragraph and clause give 67 tokens, which stops the run. Then `(a)` and `(b)` give 20, which is the last piece, so it merges into the 67 and gives 87. The result is one child.
5. **Parents.** A section's parent text is the canonical slice from the section's first element (its heading, if any) to its last element. Over 2,000 tokens, it is cut into consecutive parts at child boundaries. Each part ends at a child's end and holds as many whole children as fit in ≤ 2,000 tokens. The first part starts at the section's first element, and later parts start at their first child's start. A single child over 2,000 tokens gets a part of its own. Parts share the section's `section_path`. Each child's `parent_key` is its part.
6. **Fields.**
   - Ordinals: number every chunk 0… in document order, each parent part before its children.
   - Pages: `page_start` and `page_end` are the min and max of the covered elements' pages.
   - `token_count` uses the R2.6 regex.
   - `text_for_embedding` is `f"{body_short_name or 'n/a'} | {source_title} | {declared_version} | effective {effective_from or 'n/a'}\n{' > '.join(section_path)}\n\n{text}"`. Worked example: `HKCP | HKCP_Guidelines_on_CME_CPD_2026-2028 | 2026-2028 | effective n/a\n5. Requirements > 5.2.1\n\n5.2.1 A Fellow shall …`.

**`qc_chunks(chunks, canonical) -> tuple[bool, str | None]`** returns `QC_CHUNK_INVARIANT` unless all of these hold:
- every chunk is a canonical slice;
- every child has ≤ 512 tokens and a parent;
- there is at least 1 child.

**Tests.**
- `test_parser_pdf.py` builds PDFs with `reportlab` in the test. It checks:
  - page-number removal and running-line removal, with their warnings;
  - contents removal across a page;
  - each regex row;
  - the 12 and 13 word heading cases;
  - the start-line guard ("90 points are" after a line with no sentence end stays plain text);
  - the upper-case next-line rule;
  - the `(i)` rule after `(h)`;
  - no element across a page break;
  - `QC_NO_TEXT` on a blank PDF;
  - `QC_OCR_REQUIRED` with 2 of 3 pages blank;
  - `ParseError` on an encrypted PDF.
- `test_chunker.py` builds `Element` lists directly. It checks:
  - a skipped heading level (R1);
  - the split at a sentence end and the whitespace fallback;
  - the merge worked example above, including the over-512 no-merge case;
  - a parent cut above 2,000 tokens;
  - the exact `text_for_embedding` worked example;
  - the canonical-slice invariant on every chunk;
  - `QC_CHUNK_INVARIANT` after a one-character change.
- One test marked `corpus` (skipped when `<repo root>/scratch-demo/rag-corpus/` has no PDF) parses and chunks the four corpus PDFs. Their metadata comes from `evaluation/corpus_manifest.json`; a null `declared_version` is passed as `"unversioned"`. It asserts that QC passes and prints the counts. Run it with `uv run pytest -q -s -m corpus tests/test_chunker.py`.

**Done when:**
- `uv run pytest -q` passes;
- the corpus run above passes;
- the R2.3 item 8 gates pass.

The hand-back lists the per-file element, parent and child counts and every warning code seen on the corpus.

#### B9-S3-C — `api.py`, registration, job routes and worker (`python`)

**Create:**
- `src/rag_api/api.py` (R4.2).
- `src/rag_api/routers/__init__.py` and `src/rag_api/routers/documents.py`.
- `src/rag_api/worker/ingest.py` and `src/rag_api/store.py`.
- `tests/test_documents_api.py`, `tests/test_worker_ingest.py` and `tests/test_ingest_integration.py`.
- `docs/plans/rag/B9-S3-C.md`.

**Edit:**
- `settings.py`: the `RAG_STORE_DIR` line.
- `main.py`: import `ApiError` and `current_staff` from `api.py`, register its 400 handler, and `include_router(documents.router)`.

Also edit `tests/test_api.py`: its `monkeypatch.setattr(main, "verify_token", …)` and `monkeypatch.setattr(main, "resolve_staff", …)` calls retarget to `rag_api.api`, where `current_staff` now looks the names up. The `caplog` logger name stays `"rag_api"`.

**`store.py`:**
- `put(data: bytes) -> str` writes `<sha>.pdf` through a temporary file in the same folder, then an atomic rename, and returns the sha. An existing file whose hash matches is left as it is; a mismatch raises.
- `get(sha) -> bytes` raises `FileNotFoundError` when the file is absent.

**Routes.** Every route depends on `current_caller`. Writes use `privileged_client()` and pass the `actor` (R4.2). Every route except GET needs `staff.role == "eventar_staff"`; otherwise 403 `NOT_AUTHORISED`. Errors map as follows:
- 400 `INVALID_REQUEST`: invalid input (R4.2) and request validation, including a malformed path UUID;
- 404 `NOT_FOUND`: not found;
- 409 `JOB_STATE`: state error;
- 409 `JOB_ALREADY_ACTIVE`: `23505` on the enqueue and retry routes;
- 409 `CONFLICT`: `23505` on any other route.

1. **`POST /documents`.**
   - Body: the raw PDF, `Content-Type: application/pdf`.
   - Query parameters, all required except `effective_from`:
     - `filename`: kept as `Path(filename).name`; it must end `.pdf`.
     - `body_short_name`.
     - `family`: `body_rule_source` or `accreditation_letter`.
     - `declared_version`: non-blank after strip.
     - `effective_from`: an ISO date.
   - A request body over 25 MiB, or one that does not start `%PDF-`, gives 400 `INVALID_FILE`. `body_short_name` must match exactly one `accrediting_bodies` row across all organisations (locally HKCP, MCHK and HKAM each have one, in the `default` organisation); zero or several give 400 `UNKNOWN_BODY`. Test fixture bodies use the short name `B9S3<letter>-<run>`, so they never collide.
   - Steps:
     1. `sha = store.put(body)`.
     2. Find the document by `storage_path = 'local:<sha>'`. If it exists and its `family` differs, give 409 `FAMILY_MISMATCH`; if its `body_id` differs, give 409 `BODY_MISMATCH`. If it does not exist, insert `{scope_type:"global_authority", body_id, family, source_filename, source_mime:"application/pdf", source_sha256:"\\x"+sha, storage_path, created_by: sub}`.
     3. Find the version by `declared_version`. If it exists and has a different non-null `effective_from`, give 409 `VERSION_MISMATCH`. If it does not exist, insert `{document_id, declared_version, parser_policy_version: PARSER_POLICY_VERSION, effective_from}`.
   - Response: 201 when the version is new, 200 when it is reused. Body: `{document_id, document_version_id, source_sha256 (hex), storage_path}`.
2. **`POST /document_versions/{id}/approve`.**
   - Body: `{approval_basis: str}`, non-blank.
   - Pre-check: a GET of the version through `privileged_client()`; none gives 404 `NOT_FOUND`.
   - Calls `rag_record_document_approval(id, 'approved', basis, actor…)`.
   - Response: 200 `{document_version_id, review_status:"approved"}`.
3. **`POST /documents/{document_version_id}/processing_jobs`.** The path is the one guideline §9.1 names; the id is a version id.
   - Pre-check: a missing version gives 404 `NOT_FOUND`; a version whose `review_status` is not `approved` gives 409 `NOT_APPROVED`.
   - Optional header `Idempotency-Key`. Default key: `ingest:<version id>:<PARSER_POLICY_VERSION>:<CHUNK_VERSION>`.
   - Calls `rag_enqueue_processing_job(version, 'ingest', key, actor…)`, then reads the job.
   - Response: 202 `{job_id, processing_status, status_url:"/processing_jobs/<id>"}`.
4. **`GET /processing_jobs/{id}`.**
   - Reads through `user_client(caller.token)`, so RLS applies. A job the caller cannot see gives 404 `NOT_FOUND`.
   - Response: 200 `{job_id, document_version_id, processing_status, current_stage, attempt_count, maximum_attempts, error_code, next_attempt_at, completed_at, cancel_requested}`. The redacted detail is not returned (§11.4 waits for the diagnostic surface).
5. **`POST /processing_jobs/{id}/retry`.** Calls `rag_retry_processing_job`. Response: 200 `{job_id, processing_status:"queued"}`.
6. **`POST /processing_jobs/{id}/cancel`.** Calls `rag_request_job_cancel`. Response: 200 `{job_id, processing_status:<returned value>, cancel_requested:true}`.

**Worker:** `PYTHONPATH=src uv run python -m rag_api.worker.ingest [--once] [--version <uuid>]`, entry `main(argv) -> int`.
- The worker id is `ingest-<hostname>-<pid>`.
- Each loop:
  1. Call `rag_requeue_expired_jobs()`.
  2. Claim with `rag_claim_processing_job(worker_id, WORKER_VERSION, PARSER_POLICY_VERSION, CHUNK_VERSION, 'ingest', 120, <--version or null>)`.
  3. With no job: sleep 5 s and repeat. With `--once`, return after one claim attempt.
- Exit codes:
  - `0` when the claim was attempted, whatever the job's result;
  - `3` when the database was unreachable at requeue or claim;
  - `1` on bad arguments.
- **Heartbeat.** While a job runs, a daemon thread with its own `privileged_client()` calls `rag_heartbeat_processing_job` every 30 s. It sets a `cancel` flag when the call returns true, and a `lost` flag on `55000`. A `55000` from any other job call also sets `lost`. `lost` stops the job with no further writes.
- **Cancel checkpoints.** `cancel` is checked before steps 2, 3, 4 and 5 below, never after step 5 starts. On cancel: `cleanup_candidates(db, job_id)`, then `rag_finish_cancelled_job`, then set the version's `processing_status` to `cancelled`.
- **`cleanup_candidates(db, job_id)`** acts on the `parse_runs` rows of this job with status `candidate` or `qc_passed`, never the version's `active_parse_run_id`. For each: delete its `chunks` (children first), then its `parsed_elements`, then set the run `rejected` with `{"code":"attempt_cleanup"}` appended to its warnings.

Steps for one job:
1. **Start.** Set the version's `processing_status` to `parsing`, then run `cleanup_candidates`.
2. **Source.** Read the version and its document. The sha is `storage_path` without `local:`. `store.get` on a missing file gives `SOURCE_MISSING`. A file sha not equal to the document's `source_sha256` (hex) gives `SOURCE_HASH_MISMATCH`.
3. **Parse.**
   1. `parse_pdf`; a `ParseError` gives `PARSE_ERROR`.
   2. `qc_parse`.
   3. Insert `parse_runs {document_version_id, processing_job_id, parser_name: PARSER_NAME, parser_version: pypdf.__version__, parser_policy_version, status, warnings: parse warnings + QC warnings, quality_results: quality}`. `status` is `rejected` on a QC failure, else `candidate`.
   4. On a QC failure, insert no elements. On `QC_OCR_REQUIRED`, also set the version's `ocr_status` to `suspected`. Then fail with the code.
   5. On success, bulk-insert `parsed_elements`, with ids generated client-side (`uuid4`) and one row per element:
      - `{id, document_version_id, parse_run_id, ordinal, element_type, section_path}`, where `section_path` comes from `section_paths()`;
      - `page_start = page_end = page`;
      - `location = {"page":p,"line_start":a,"line_end":b}`;
      - `text`, `content_sha256`, `parser_name`, `parser_version`.
   6. Set the run to `qc_passed`. Advance to `parsed`, then to `chunking`.
4. **Chunk.**
   1. Call `chunk(...)` with the document body's `short_name`, `Path(source_filename).stem`, `declared_version` and `effective_from`. Use `chunk_set_id = uuid4()`, and generate chunk ids client-side.
   2. Insert the parents in one request, then the children in a second, each row with:
      - `document_version_id`, `parse_run_id`, `chunk_set_id`, `chunk_version: CHUNK_VERSION`, `parent_chunk_id` (from `parent_key`);
      - `ordinal`, `section_path`, `page_start`, `page_end`, `location {"page_start","page_end"}`;
      - `text`, `text_for_embedding`, `content_sha256`, `character_start`, `character_end`, `token_count`;
      - `language: "en"`, `content_type: "text"`, `parse_element_ids` (the ids of `element_ordinals`), `is_table: false`.
   3. Run `qc_chunks`; a failure gives `QC_CHUNK_INVARIANT`.
   4. Advance to `chunked`.
5. **Activate,** in this order:
   1. Set `superseded` on every other `approved` run of this version.
   2. Set this run `approved` (`approved_at` now, `approved_by` null).
   3. Patch the version `{active_parse_run_id, active_chunk_set_id, processing_status:"indexed"}`.
   4. Call `rag_complete_processing_job`.

   A crash between these writes leaves the old chunk set active, and the next attempt repeats steps 1 to 5.

**On any failure:**
- Call `rag_fail_processing_job(job, worker_id, code, detail, retriable)`. `detail` is the exception class name only, never file text.
- When it returns a terminal status, set the version's `processing_status` to that status.
- When the fail call itself fails, log `{"code":"fail_unrecorded","job_id":…}` to stderr and leave the job for lease expiry.

`document_versions.processing_status` is advisory; the job row is the record. Only the worker writes it, at the points named above.

**Tests.**
- **`test_documents_api.py`** (TestClient, mocked PostgREST, no network) covers:
  - each route's success path and every error code above;
  - 403 for `body_admin`;
  - the default idempotency key;
  - a `55000` delivered with HTTP 500 mapping to 409 `JOB_STATE`.
- **`test_worker_ingest.py`** (mocked) covers:
  - the step order;
  - the error-code mapping, including `55000` → `lost` and `INTERNAL_ERROR`;
  - cancel at each checkpoint;
  - `cleanup_candidates` sparing the active run.
- **`test_ingest_integration.py`** runs on the local stack with prefix `B9S3C`:
  - It monkeypatches `settings.RAG_STORE_DIR` to `tmp_path`, runs the worker in-process with `ingest.main(["--once","--version",id])`, and uses a 3-page PDF with headings, clauses and list items built with `reportlab`.
  - Each test registers its own version (`declared_version` `v1` to `v4`) and asserts that each claim returns the expected job id.

  The tests:
  1. **Happy path.** Register v1, approve it, enqueue it. `--once` brings the job to `indexed`, the chunks exist, and the version points at the new chunk set.
  2. **Idempotency.** Enqueue v1 again with the default key: the same job id comes back. Retry it: 409 `JOB_STATE`.
  3. **Cancel.** Register v2, approve it, enqueue it. Claim it with `p_worker_id='B9S3C-test'`. Insert a `candidate` parse run for this job, with one element and one chunk. Request cancel, run `cleanup_candidates`, then call `rag_finish_cancelled_job(job,'B9S3C-test')`. The job is `cancelled` and the run is `rejected`, with no element or chunk.
  4. **Recovery.** Register v3, approve it, enqueue it. Claim it with `p_worker_id='B9S3C-dead'` and `p_lease_seconds=10`, insert a candidate run with one element and one chunk, then wait 11 s. `--once` requeues and completes the job:
     - the job reads `indexed` with `attempt_count = 2`;
     - the candidate run is `rejected` and has no rows;
     - every chunk of v3 that remains carries the active `chunk_set_id`.
  5. **Concurrent claims.** Register v4, approve it, enqueue it. Two threads call the claim with `p_document_version_id` = v4 at once. Exactly one gets the job.
  6. **Unapproved version.** Enqueue on an unapproved version: 409 `NOT_APPROVED`.

**Done when:**
- `uv run pytest -q` passes, including the integration test on the local stack;
- the R2.3 item 8 gates pass.

#### B9-S3-D — `POST /retrieve`, retriever and gate (`python`)

**Create:**
- `src/rag_api/routers/retrieve.py`.
- `src/rag_api/retrievers/__init__.py` and `src/rag_api/retrievers/fts.py`.
- `src/rag_api/gate.py` and `src/rag_api/redact.py`.
- `scripts/rag/query.sh` (repo root).
- `tests/test_gate.py`, `tests/test_redact.py`, `tests/test_retrieve_api.py` and `tests/test_retrieve_integration.py`.
- `docs/plans/rag/B9-S3-D.md`.

**Edit:** `main.py` (include the router).

Boundary: `retrieve.py`, `retrievers/` and `gate.py` never import `rag_api.privileged`, directly or through another module. They may import `rag_api.api`, `rag_api.auth`, `rag_api.user_scoped`, `rag_api.versions`, `rag_api.settings`, `rag_api.retrievers`, `rag_api.gate` and `rag_api.redact`, none of which imports `privileged`. They use only `user_client(caller.token)`. `tests/test_import_boundary.py` must still pass.

**Request** (pydantic, `extra="forbid"`; validation errors give 400 `INVALID_REQUEST`, R4.2):
- `query`: str, 1 to 500 characters after strip.
- `use_case`: one of the four in `authorise.py`.
- `document_families`: a non-empty list, unique, of `body_rule_source` or `accreditation_letter`.
- `client_context`: `{rule_pack_version_id: UUID | None = None, relevant_date: date | None = None}`, default empty.
- `response_mode`: `"production"` or `"evaluation"`, default `"production"`. Evaluation needs `eventar_staff`; otherwise 403 `NOT_AUTHORISED`.

**Reason codes Stage 3 can emit (13):**
- HTTP errors, raised by `current_caller` and the router: `AUTH_FAILED` (401) and `NOT_AUTHORISED` (403). They come with no trace.
- Gate codes, raised by `gate.py` with HTTP 200: `SCOPE_UNRESOLVED`, `NO_ACTIVE_INDEX`, `CROSS_ORG_CANDIDATE`, `NO_ELIGIBLE_SOURCE`, `SUPERSEDED_ONLY`, `MISSING_SOURCE_LOCATION`, `EVIDENCE_REQUIREMENT_UNMET`, `LOW_CONFIDENCE`, `UNAPPROVED_SOURCE`, `OCR_REQUIRED` and `EVIDENCE_TEXT_MISMATCH`.

`MIXED_INDEXES` cannot occur in Stage 3 and is not checked.

**Gate** (`gate.py`). Every step is a pure function of data the router fetched, unit-tested alone. Steps run in §10.1 order and stop at the first failure.
1. **Token.** The token is valid. Otherwise 401 `AUTH_FAILED`.
2. **Staff and use case.** The caller is active staff and `authorise(role, use_case)` holds. Otherwise 403 `NOT_AUTHORISED`.
3. **Scope.** `staff.organisation_id` is set; otherwise `SCOPE_UNRESOLVED`. The column is NOT NULL, so this is unit-tested only.
4. **Active index.** `GET /rest/v1/document_versions?select=id,documents!inner(family)&active_chunk_set_id=not.is.null&documents.family=in.(<families>)&limit=1` returns a row. Otherwise `NO_ACTIVE_INDEX`.
5. **Candidates.** `fts.search(client, query, families)` calls `rag_lexical_search(query, families, 100)`.
   1. Any candidate with `scope_type = 'organisation_private'` and `owner_organisation_id ≠ staff.organisation_id` gives `CROSS_ORG_CANDIDATE`.
   2. Drop the ineligible candidates (R4.2).
   3. Zero candidates in total gives `NO_ELIGIBLE_SOURCE`.
   4. Candidates but none eligible: `SUPERSEDED_ONLY` when every dropped candidate is approved and superseded, otherwise `NO_ELIGIBLE_SOURCE`.
6. **Results and source location.**
   - Take the top 5 eligible candidates by rank, then by chunk id; take 20 in evaluation mode.
   - Fetch them with `GET /rest/v1/chunks?id=in.(…)&select=id,text,content_sha256,character_start,character_end,page_start,page_end,section_path,document_version_id,document_versions(declared_version,effective_from,effective_to,review_status,lifecycle_status,ocr_status,documents(source_filename,family,source_sha256))`.
   - `source_location = {"page_start","page_end","section_path"}`. A result whose `page_start` is null gives `MISSING_SOURCE_LOCATION`.
7. **Evidence requirement.** Every query is `requirement`. Every result's version must have a non-blank `declared_version`; otherwise `EVIDENCE_REQUIREMENT_UNMET`. §10.2's "effective date resolved" is deferred to the Stage 6 gate calibration, because the corpus carries no `effective_from`.
8. **Confidence.** At least one eligible candidate has `rank > 0`. Otherwise `LOW_CONFIDENCE`.
9. **Hard fails,** in this order:
   1. Any result whose fetched version fails the eligibility test gives `UNAPPROVED_SOURCE`; it re-checks step 5 against the second read.
   2. Any result with `ocr_status` in (`suspected`, `required`) gives `OCR_REQUIRED`.
   3. **Verbatim check.** For each result, the hex `sha256(text)` must equal the stripped `content_sha256`, and `len(text)` must equal `character_end - character_start`. Any mismatch gives `EVIDENCE_TEXT_MISMATCH`.

Live tests cannot reach `SCOPE_UNRESOLVED`, `SUPERSEDED_ONLY` (nothing sets `superseded` in Stage 3), `MISSING_SOURCE_LOCATION`, `EVIDENCE_REQUIREMENT_UNMET`, `LOW_CONFIDENCE`, `OCR_REQUIRED` or `EVIDENCE_TEXT_MISMATCH`. Each is covered by `test_gate.py` only.

**Response (HTTP 200 for steps 3 to 9)** follows the §11.2 shape:
- `resolved_scope.temporal_basis = "current"`.
- `source_title = Path(source_filename).stem`; `source_type` = family.
- Every sha is hex (R4.2).
- `pipeline_versions = {parser_policy, chunker, embedding_index: null, retriever, reranker: null, gate}`.
- On `fail`, `results` is `[]`.
- Evaluation mode adds:
  - `source_sha256` on each result;
  - a top-level `stored_text_matches`: the per-result verbatim booleans on `pass`, and `[]` on `fail`;
  - a top-level `lexical_ranks`: `{chunk_id: 1-based position}` over every candidate.

**Trace.** After steps 3 to 9, call `rag_record_retrieval_trace` through `user_client(caller.token)` with:
- `p_query_id = uuid4()` (returned as `query_id`);
- `p_redacted_query = redact.redact(query)`;
- `p_use_case` from the request;
- `p_candidate_chunk_ids` = every candidate that `rag_lexical_search` returned, and `p_lexical_ranks` (computed in both modes);
- the status and reasons;
- `pipeline_versions`;
- `p_latency_by_stage = {"retrieve_ms":…, "gate_ms":…}`.

A trace failure gives 503 `TRACE_UNAVAILABLE`: a retrieval with no trace is never returned.

**`redact.redact(q)`** replaces, in this order:
1. `[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+` with `[email]`;
2. `[A-Z]{1,2}\d{6}\(?[0-9A]\)?` with `[hkid]`;
3. `\d{6,}` with `[number]`.

**`scripts/rag/query.sh "<query>" [use_case]`.** It POSTs to `${RAG_API_URL:-http://127.0.0.1:8100}/retrieve` with `Authorization: Bearer $RAG_STAFF_JWT`, `document_families: ["body_rule_source"]` and use case default `rule_lookup`, then prints the JSON. It exits 1 when `RAG_STAFF_JWT` is unset.

**Tests.**
- **`test_gate.py`:** one test per gate code, the step order, a one-character text change giving `EVIDENCE_TEXT_MISMATCH`, and zero candidates giving `NO_ELIGIBLE_SOURCE` (never `SUPERSEDED_ONLY`).
- **`test_redact.py`:** each pattern.
- **`test_retrieve_api.py`** (mocked): request validation as 400, evaluation refused for `body_admin`, the 503 on trace failure, and `stored_text_matches == []` on fail.
- **`test_retrieve_integration.py`** (local stack, prefix `B9S3D`). Documents are registered, approved and ingested through the B9-S3-C routes and `ingest.main(["--once","--version",id])`, with `settings.RAG_STORE_DIR` monkeypatched to `tmp_path`. Cases:
  1. **Pass.** The staff user's query returns the expected chunk, and a trace row reads `gate_status = 'pass'`.
  2. **Two organisations.**
     - Insert an `organisation_private` document owned by organisation B, plus its version, through `privileged_client()` (the route registers global documents only). Write its bytes with `store.put` and set `storage_path = 'local:<sha>'`. Approve it through the route and ingest it.
     - Its text holds the term `zebrafinch`, which no other fixture holds. The query `zebrafinch` gives `pass` for an `eventar_staff` user of organisation B, and `CROSS_ORG_CANDIDATE` for an `eventar_staff` user of organisation A.
     - Organisation C holds one fixture body with no document, and a `body_admin` staff row in C. The global fixture document's body lives in organisation A, because `rag_can_read_document` scopes a `body_admin` by the body's organisation. The `body_admin` gets `NO_ACTIVE_INDEX`.
  3. **Unapproved.** A registered, ingested but unapproved version: its only term gives `NO_ELIGIBLE_SOURCE`. It is ingested through a direct enqueue with `privileged_client()`, because the route refuses an unapproved version.
  4. **Fail shape.** Each fail writes a trace, and the response's `results` is empty.

**Done when:**
- `uv run pytest -q` passes, including the integration test;
- the boundary test passes;
- the R2.3 item 8 gates pass.

#### B9-S3-E — corpus ingestion, live evaluation, case loader (`python`)

**Create:**
- `evaluation/tools/ingest_corpus.py` and `evaluation/tools/load_cases.py`.
- `tests/test_live_pipeline.py`.
- `docs/plans/rag/B9-S3-E.md`.

**Edit:**
- `evaluation/pipelines.py`: add `LivePipeline`.
- `evaluation/runner.py`: `--pipeline` choices `["stub","live"]`; `--traces` is required only for `stub`; add `run_live`, which skips `rejected` cases as `run_stub` does.
- `evaluation/schema.py`: add `gate_reason_codes: list[str] = []` to `CaseOutcome`, and `per_stratum: dict[str, float | None] = {}` (passage recall at k = 5 per stratum) to `Report`.

**Pre-check** (in `ingest_corpus` and `run_live`): count the active `organisation_private` `body_rule_source` versions readable by the token. Above 0, print them and exit 1: an `eventar_staff` token would turn their matches into `CROSS_ORG_CANDIDATE`.

**`ingest_corpus.py`.** Run it with `PYTHONPATH=src uv run python -m evaluation.tools.ingest_corpus`.
- It uses `RAG_STAFF_JWT` and `RAG_API_URL` (default `http://127.0.0.1:8100`).
- It reads `<repo root>/scratch-demo/rag-corpus/` and `evaluation/corpus_manifest.json`. For each `pdf` entry whose file exists and whose `metadata_review` is `approved`:
  1. `POST /documents?filename=…&body_short_name=…&family=…&declared_version=…`. A null version is sent as `"unversioned"`.
  2. `POST /document_versions/{id}/approve` with basis `"B9-S2-B manifest, approved by Ivan 2026-12-08"`.
  3. Enqueue.
- Then, per version, it runs `ingest.main(["--once","--version",id])` in-process until the job is terminal. It waits 70 s between rounds while a job is `queued` with a future `next_attempt_at`, for at most 5 rounds.
- It prints one line per file: `<filename> <job status> <child chunk count>`. The count is the number of child chunks in the active set, read through `user_client(RAG_STAFF_JWT)`.
- For a DOCX it prints `<filename> skipped (DOCX until Stage 5)`.
- It exits 1 when any job ends in a status other than `indexed`.

**`LivePipeline(base_url, token)`.**
- The runner builds it from `RAG_API_URL` and `RAG_STAFF_JWT`; with `--pipeline live` and no token, it prints an error and exits 1.
- It posts `{query: case.question, use_case: case.use_case, document_families: ["body_rule_source"], response_mode: "evaluation"}`.
- It maps the response to `Trace`:
  - `case_id` is the case's;
  - `gate_status` comes from `status`;
  - `gate_reason_codes` comes from `gate_reason_codes`;
  - `results` are reduced to `{chunk_id, source_sha256, text, source_location, content_sha256}`;
  - `stored_text_matches` comes from the response.
- `run_live` copies `gate_reason_codes` into `CaseOutcome`. It writes `Report.pipeline_versions = {"pipeline": "live", **{k: v for k, v in response.pipeline_versions.items() if v is not None}}`, taken from the first response.

**`load_cases.py`.** Run it with `PYTHONPATH=src uv run python -m evaluation.tools.load_cases --partition development`. Through `privileged_client()`, it upserts `evaluation_cases` on `(dataset_version, case_id)` (`Prefer: resolution=merge-duplicates`). Column map:
- Copied from the `Case` field of the same name: `case_id`, `question`, `use_case`, `expected_query_class`, `answerability`, `dataset_partition`, `dataset_version`, `reviewer`, `review_status`.
- `organisation_scope`: null.
- `expected_source_version_ids`: the versions with `active_chunk_set_id` not null that pass the eligibility test and whose document has an expected sha.
- `expected_passages`: a JSON array of `{source_sha256, quote, chunk_ids}`. `chunk_ids` are the child chunks (`parent_chunk_id` not null) of the version's active set whose whitespace-normalised `text` contains the whitespace-normalised quote.
- `strata`, `unanswerable_basis` and `expected_sources` stay in the JSON files; the table has no column for them.

A quote that resolves to no chunk prints `unresolved <case_id>` and keeps `chunk_ids: []`. The tool exits 0 and prints the counts. The runner does not read this table in Stage 3; the table serves F4 and later stages.

**Run and report.**
1. Start the API: `PYTHONPATH=src uv run uvicorn rag_api.main:app --port 8100`.
2. Run `ingest_corpus`, then `load_cases`.
3. Run `PYTHONPATH=src uv run python -m evaluation.runner --partition development --pipeline live`.

The hand-back gives:
- every metric at k = 5, 10 and 20;
- `false_pass_rate`;
- `per_stratum`;
- each failing case id with its `gate_reason_codes`;
- the `unresolved` lines;
- the count of answerable cases whose expected chunk the lexical query does not match. This number is measured evidence for any later R2.6 change.

dev-0012 is expected to fail (DOCX).

The staff token comes from a local password grant for a `B9S3E` fixture user. After the run, delete the run's `retrieval_traces` (scoped to the `B9S3E` organisation), then the staff row, the organisation and the auth user, in the R4.2 teardown order (`eventar-fixture-leak-cleanup`). The ingested corpus documents stay as the local Stage 3 baseline, and the hand-back lists them.

**Tests:** `test_live_pipeline.py` (mocked HTTP) covers:
- the full response-to-`Trace` mapping;
- a `fail` response with no results and `stored_text_matches == []`;
- `--pipeline live` without a token exiting 1;
- the `pipeline_versions` filter.

**Done when:**
- the runner exits 0;
- `source_location_present` and `citation_exact_match` are 1.0, or `null` because no case passed (report which);
- `uv run pytest -q` passes;
- the R2.3 item 8 gates pass.

The S3-E hand-back also writes card F4 (R3.6), or states what blocks it.

---

## Revision R5 — Stage 4 cards (2026-12-10)

R5 writes the Stage 4 cards. It changes two things that R2.6 and the Stage 4 section fixed: the embedding tables come from one migration per index with a fixed index id (R5.1 item 2), and there is no worker `embedding` stage in Stage 4 (R5.2, "No worker stage"). Nothing in R3 or R4 changes.

### R5.1 Rulings (Ivan, 2026-12-10)

1. "pick up the RAG building": the Stage 4 go, cards first ("Cards, then your approval"), the same flow as R4.
2. **One migration per embedding index** ("Migration per index"). Guideline §7.10 says the per-index table is "managed only by controlled migration code". The Stage 1 definer `rag_create_embedding_index` picks the index id at run time, so no migration could know its table name. Each Stage 4 migration therefore inserts its own `embedding_indexes` row with a fixed id, then creates `emb_<first 8 hex of the id>`, its grants, RLS and search function. `rag_create_embedding_index` stays and is not used in Stage 4.
3. **No open assignment means lexical only** ("Lexical only"). A request whose families have no open index assignment runs the Stage 3 path unchanged, with `pipeline_versions.embedding_index` null.
4. **Download go for both models** ("Yes, both models"):
   - `BAAI/bge-m3` at revision `5617a9f61b028005a4858fdac845db406aefb181`: MIT, `pytorch_model.bin`, 2.27 GB, a pickle file, loaded with `weights_only` (torch 2.6 or later). `main` has no safetensors file.
   - `Qwen/Qwen3-Embedding-0.6B` at revision `97b0c614be4d77ee51c0cef4e5f07c00f9eb65b3`: Apache-2.0, `model.safetensors`, 1.19 GB.
   - Python packages `sentence-transformers` and `torch` (CPU) go into a new dependency group `embed`. CI does not install it.
   - Licences and sizes were read from the Hugging Face API on 2026-12-10. B9-S4-D confirms both against the model cards at the pinned revisions.
5. **"Approve all"** (Ivan, 2026-12-10) on the R5 cards, R5.4 and the seven defaults: the mock index from its own migration; no worker embedding stage; the global assignment closed after the bake-off; gate step 8 accepted as never firing on hybrid until Stage 6; 503 instead of a silent fallback; CPU torch on Linux; weights-only download.

### R5.2 Stage 4 constants and shared rules

R4.2 holds for every card (paths, hashes, PostgREST error mapping, shared stack, gates). R5 adds:

**`src/rag_api/versions.py`** gains `HYBRID_RETRIEVER_VERSION = "hybrid-rrf-v1"`. `RETRIEVER_VERSION` stays `"fts-v1"` and names the lexical-only path.

**The three indexes** (B9-S4-A creates them; ids are fixed):

| id | name | provider | model | embedding_version | table |
|---|---|---|---|---|---|
| `0b6e00f0-0000-4000-8000-000000000000` | `mock-hash-1024` | `test` | `mock/hash-1024` | `mock/hash-1024@1` | `emb_0b6e00f0` |
| `0b6e0001-0000-4000-8000-000000000000` | `bge-m3@5617a9f6` | `local` | `BAAI/bge-m3` | `BAAI/bge-m3@5617a9f61b028005a4858fdac845db406aefb181` | `emb_0b6e0001` |
| `0b6e0002-0000-4000-8000-000000000000` | `qwen3-embedding-0.6b@97b0c614` | `local` | `Qwen/Qwen3-Embedding-0.6B` | `Qwen/Qwen3-Embedding-0.6B@97b0c614be4d77ee51c0cef4e5f07c00f9eb65b3` | `emb_0b6e0002` |

All three: dimension 1024, `cosine`, `chunk_version = 'hier-v1+hk-regulator-v1'`, `index_method = 'none'`. The mock index is for tests only and is never assigned to `global_authority` (the `indexes assign` command refuses it, B9-S4-C).

**Embedder registry** (`src/rag_api/embedders/__init__.py`, B9-S4-B), keyed by `embedding_version`:

| embedding_version | loader | document prompt | query prompt |
|---|---|---|---|
| `mock/hash-1024@1` | `embedders.mock` | none | none |
| `BAAI/bge-m3@5617a9f6…` | `SentenceTransformer("BAAI/bge-m3", revision=<sha>, device="cpu", local_files_only=True)` | none | none |
| `Qwen/Qwen3-Embedding-0.6B@97b0c614…` | `SentenceTransformer("Qwen/Qwen3-Embedding-0.6B", revision=<sha>, device="cpu", local_files_only=True)` | none | `prompt_name="query"` |

- `get(embedding_version) -> Embedder` is cached per process (`functools.cache`). `Embedder.embed_documents(texts) -> list[list[float]]` and `Embedder.embed_query(text) -> list[float]`.
- Every vector is L2-normalised (`normalize_embeddings=True`) and has 1024 floats. A vector of another length raises `EmbedderError("EMBEDDER_UNAVAILABLE")`.
- `sentence_transformers` is imported inside the loader, never at module top. An `embedding_version` missing from the registry, a missing package, or weights not in the local cache all raise `EmbedderError("EMBEDDER_UNAVAILABLE")`.
- Batch size 16 for documents. Documents embed `chunks.text_for_embedding` (R2.6 header included). Queries embed the stripped request query.
- B9-S4-D confirms that the Qwen model's `config_sentence_transformers.json` at the pinned revision defines prompt `query` and no `default_prompt_name`, and that bge-m3's defines no prompts. If either differs, it stops and reports. It does not adapt the code.

**Mock embedder** (`src/rag_api/embedders/mock.py`). Tokens are `re.findall(r"[a-z0-9]+|[一-鿿]", text.lower())`. For each token, `h = hashlib.sha256(token.encode()).digest()`, `i = int.from_bytes(h[:4], "big") % 1024`, and `v[i] += 1.0 if h[4] % 2 == 0 else -1.0`. Then divide by the L2 norm. A text with no tokens gives the zero vector, unnormalised.

**Zero query vector.** When the query vector's norm is 0, the vector leg is skipped: `vector_ranks` is `{}`, and fusion runs on the lexical leg alone. pgvector returns NaN for a cosine distance to the zero vector.

**Fusion** (`src/rag_api/retrievers/fusion.py`): `rrf(legs: list[list[dict]], k=60, keep=100) -> list[dict]`. Each leg is a candidate list in its database order. A chunk's score is the sum, over the legs that hold it, of `1 / (60 + rank)`, where rank is its 1-based position in that leg. Sort by score descending, then chunk id ascending (as `str`). Keep the first 100. Each fused candidate carries the eligibility columns from its first leg that holds it, and `rank` becomes the fused score.

Worked example: lexical `[A, B, C]`, vector `[B, D]`.
- A = 1/61 = 0.016393
- B = 1/62 + 1/61 = 0.032522
- C = 1/63 = 0.015873
- D = 1/62 = 0.016129

Fused order: B, A, D, C.

**Index resolution in `/retrieve`** (B9-S4-C). The router calls `rag_resolve_embedding_index(p_families, p_index_id)` with the caller's own token, after gate step 3:
- No rows and no override: lexical only. `embedding_index` is null and `retriever` is `fts-v1`.
- Rows for only some of the requested families, or rows naming more than one index: `GateFail("MIXED_INDEXES")`.
- Otherwise, hybrid on that one index. `embedding_index` is the index `name` and `retriever` is `hybrid-rrf-v1`.
- The storage table must match `^emb_[0-9a-f]{8}$`; otherwise `ApiError(500, "INDEX_MISCONFIGURED")`. The search function name is `"rag_vector_search_" + storage_table.removeprefix("emb_")`. It is never built from request input.
- SQLSTATE `22023` from the resolver gives `ApiError(400, "INDEX_NOT_USABLE")`. `42501` keeps the R4.2 mapping (403 `NOT_AUTHORISED`).
- `EmbedderError` gives `ApiError(503, "EMBEDDER_UNAVAILABLE")`. The API never falls back to lexical-only silently.

**No worker stage in Stage 4.** Embeddings are written by the `embed build` command (B9-S4-B), not by the ingest worker. A version ingested after an index is assigned has no vectors until `embed build` runs again. Its chunks still reach results through the lexical leg, and `embed check` reports them as missing. The worker `embedding` stage and the widened processing identity wait for Stage 9. The R4 note in `20261208100000…` line 19 ("Stage 4 widens it") moves to Stage 9.

**Command lines** (B9-S4-B and B9-S4-C). They follow `src/rag_api/worker/forms.py`:
- They use its `session()` for the staff token and actor, require role `eventar_staff`, and write through `privileged_client()`.
- `p_actor` is the session's `sub` and `p_actor_role` is `'eventar_staff'`.

Exit codes:

| Code | Meaning |
|---|---|
| 0 | ok |
| 1 | invalid input, or the mock index named for `global_authority` |
| 2 | not signed in or not `eventar_staff` |
| 3 | not found (`P0002`, unknown index id) |
| 4 | database unavailable |
| 5 | wrong state (`22023` or `55000` from a definer, or an index status the command refuses) |
| 6 | reconciliation failed (`embed check`) |
| 7 | `EMBEDDER_UNAVAILABLE` |

**Shared stack additions to R4.2.**
- Fixture prefix `B9S4<letter>-<run>`.
- Tests assign the mock index only to their own run's organisation (`organisation_private`). They never touch a `global_authority` assignment.
- Before a test assigns the mock index, it brings the index to `approved` or `active` through `rag_set_embedding_index_status`, one step at a time from its current status. The helper is idempotent: it skips steps that are already done, and the index stays `active` across runs.
- The teardown `psql` block (R4.2, step 2) gains one step before the `organisations` delete: delete `retrieval_index_assignments` where `organisation_id` is one of the run's organisations. The `emb_*` rows go with their chunks (`on delete cascade`). Audit rows stay.
- `embed build` in a test always passes `--version` with the test's own version id.

### R5.3 Stage map

| Card | Lane | Needs | Content |
|---|---|---|---|
| **B9-S4-A** | sql | Stage 3 applied locally | four migrations: resolver, closing an assignment, trace v2, three index tables with search functions; grant tests |
| **B9-S4-B** | python | S4-A applied | embedder registry, mock embedder, `embed fetch / build / check`, `embed` dependency group |
| **B9-S4-C** | python | S4-B DONE | hybrid `/retrieve`, fusion, `indexes` command line, runner `--embedding-index` |
| **B9-S4-D** | python + content | S4-C DONE | weights download, build both indexes, bake-off, winner activation, rollback backtest |

All four run in order. **Every card reads R5.4 first; its items override the card text.**

### R5.4 Corrections after the cold read (2026-12-10; they bind every Stage 4 card)

Two read-only probes cold-read B9-S4-A to B9-S4-D against the code and found 44 points that needed a choice. Each item below fixes one or more of them. **Where an item and a card disagree, the item wins.** Verified by execution on 2026-12-10, inside `BEGIN … ROLLBACK`: PostgREST's insert conversion (`json_populate_recordset`) turns the string `"[1e-05,0.5,…]"` into a `vector(1024)`, and its RPC conversion (`json_to_record`) turns a JSON array into `real[]`.

**Shared (all cards)**

1. **Command lines.** Run as `PYTHONPATH=src uv run [--group embed] python -m rag_api.worker.<embed|indexes>` from `services/rag_api/`. Reuse from `forms.py`:
   - `Exit` and `Parser`;
   - `session()`, which returns `(actor, factory, token)`, and its role check, which requires `eventar_staff`.

   Do not reuse `forms.Db`: it discards the SQLSTATE. Write a small `Db` on `postgrest.send` and `PgError`, as `ingest.Db` does (`ingest.py:53-71`). Writes go through `privileged_client()`. Each command passes `p_actor` and `p_actor_role='eventar_staff'` itself.
2. **Exit codes (replaces the R5.2 table).** These extend the forms table, so `session()`'s codes keep their meaning.

   | Code | Meaning |
   |---|---|
   | 0 | ok |
   | 1 | invalid input, including the mock index named for `global_authority` and `--embedding-index` misuse |
   | 2 | not signed in, not `eventar_staff`, or `42501` |
   | 3 | any other database error: `23***`, `08***`, `53***`, a 5xx with no code, a transport error |
   | 4 | auth service unavailable (from `session()`) |
   | 5 | wrong state: `22023`, `55000` or `P0002` from a definer, or an index status the command refuses |
   | 6 | reconciliation failed |
   | 7 | embedder unavailable, or a download failed |
   | 8 | not found: the command reads the `embedding_indexes` row by id first, or the `--version` row, and gets no row |

   Any other exception prints `internal error: <ExceptionType>` and exits 9. Every command reads the index row before calling a definer, because the definers raise `22023`, not `P0002`, for an unknown id.
3. **`EmbedderError`.** It has one attribute, `code`, always `"EMBEDDER_UNAVAILABLE"`. The loader turns `ImportError`, `OSError`, `ValueError` and a wrong vector length into it. Vectors are returned as `list[float]`, converted with `.tolist()`. `huggingface_hub` and `sentence_transformers` are imported only inside the functions that use them.
4. **Paging.** Every PostgREST read that can pass 1,000 rows uses `order=id` (`order=chunk_id` on an `emb_*` table, which has no `id`), `limit=1000` and `offset` in a loop until a page is shorter than 1,000. That is the `MAX_ROWS` rule of `evaluation/tools/ingest_corpus.py:29`. A filter `id=in.(…)` or `chunk_id=in.(…)` carries at most 100 ids per request.
5. **Mock index helper**, one copy in Python (`tests/helpers_stage4.py`) and one in TypeScript (inside `tests/rls/rag_stage4.rls.test.ts`).
   - It walks the mock index through `building`, `evaluating`, `approved`, reading the status before each step and skipping steps already done.
   - A `22023` on a step makes it read the status again, because a parallel run may have moved it. It goes on if the status is now at or beyond the target, and fails otherwise.
   - It never moves the bge-m3 or Qwen index.
6. **Shared-stack invariants.**
   - Every Stage 3 and Stage 4 test assumes that no `global_authority` assignment is open. B9-S4-D ends with none open (item 19).
   - Every Stage 4 fixture document is `global_authority`, under an accrediting body of the run's own organisation. That is what `register` already does (`tests/test_retrieve_integration.py:50-55`, `:127`).
     - A `body_admin` sees only its own organisation's bodies (`20261117160000_rag_grants_rls.sql:18-24`).
     - No Stage 4 test ever writes an `organisation_private` chunk into `emb_0b6e00f0`, so an `eventar_staff` evaluation query cannot meet `CROSS_ORG_CANDIDATE` there.
     - Production-mode queries come from the run organisation's `body_admin`.
   - A test that needs a trace field reads the trace row with local `psql`, by `query_id`.
7. **Fixtures.** Python tests copy the builders from `tests/test_retrieve_integration.py`: `pdf(term)` at `:30`, the `ctx` fixture at `:36-75`, `register` at `:127`, `approve_and_ingest` at `:135`, and `teardown` at `:77`. Each run uses its own term, `B9S4<letter><run>`, so every source sha is unique. There is no S3-E fixture builder; that card text is wrong.
8. **Known limit, accepted.** Gate step 8 (`rank > 0`) never fires on the hybrid path, because every fused score is above 0. The vector function has no similarity floor. Both are recorded and left for Stage 6 (R2.6, "Known limit of Stage 3"). The README row for `NO_ELIGIBLE_SOURCE` ("No passage matched any word") gains "(lexical-only path)".
9. **Hashes.** `emb_*.content_sha256` is the chunk's `content_sha256`, the hash of `text`. Chunk rows are never updated: a re-ingest writes a new chunk set. So `text_for_embedding` cannot change under an existing row, and the hash check proves that a row belongs to the chunk it names.

**B9-S4-A**

10. **Files 3 and 4.** Only the comment lines may differ from the mock file. Replace its header comment with `-- Index <name> (<model> at <revision>), bake-off candidate (R5.1).` File 1 keeps the spec's four-file header.
11. **Seed mirror.** Append to `supabase/seed.sql`, after the B9 block, for `emb_0b6e00f0`, `emb_0b6e0001` and `emb_0b6e0002`:
    - `revoke all … from anon;`
    - `revoke insert, update, delete … from authenticated;`
    - `revoke update … from service_role;`

    Placement, all inside the `-- B9 RAG.` block (`seed.sql:235-253`), because the check reads only the text between `-- B9 RAG.` and `-- B9 forms.`:
    - add the three names to the existing `anon` statement and the existing `authenticated` statement;
    - add a new statement after the existing `service_role` one: `revoke update on public.emb_0b6e00f0, public.emb_0b6e0001, public.emb_0b6e0002 from service_role;`. Do not add them to the existing `service_role` statement, which also revokes insert and delete.

    In `tests/rls/rag_audited_table_writes.rls.test.ts`, inside `describe('seed.sql mirrors the migration grants')` (`:1287`), add one `it` per `emb_*` name. It asserts `has(stmt('anon'), t)` and `has(stmt('authenticated'), t)`, and that the block contains `revoke update on` … `public.<t>` … `from service_role`. Do not add the names to `ALL_TABLES`, which other tests in that file use. This amends the card's "do not change" line for that file, for this check only.
12. **TypeScript test rules.**
    - Fixture code: the `fixtureCode` helper (`tests/helpers/clients.ts:141`), prefix `B9S4A`.
    - Two organisations. Organisation 1 has an `eventar_staff` and a `body_admin`; organisation 2 has a `body_admin`. Create them as `rag_stage3.rls.test.ts:96-115` creates its users, adding the `body_admin` rows.
    - The document is built by raw SQL as in `rag_stage3.rls.test.ts:116-156`: `global_authority` under the HKCP body, as there, with `active_chunk_set_id` set, one parent chunk and one child chunk.
    - The grant round-trip (insert, then delete) uses the parent chunk's id. The search test uses the child chunk and keeps its `emb_0b6e00f0` row until teardown, so the two never meet on the `chunk_id` key. It calls with `p_families = ['body_rule_source']` and asserts that the fixture chunk is the first row with `rank` `toBeCloseTo(1, 5)`.
    - Teardown adds a `sqlSuperuserQuery` that deletes the run organisations' `retrieval_index_assignments`, before the organisations.
    - Resolver tests use family `accreditation_letter`, which no card assigns to `global_authority`.
      - Assign the mock index to organisation 1 for `accreditation_letter`. Organisation 1's `body_admin` gets 1 row and organisation 2's `body_admin` gets 0 rows: that is the isolation proof.
      - Before the assignment, organisation 1 gets 0 rows.
    - The override refusal uses a random uuid (`22023`), not the bge-m3 index.
13. **The "Stage 4 widens it" note** is at line 19 of `20261208100000…`. That migration is applied, and no card edits it. R5.2 records the move to Stage 9.

**B9-S4-B**

14. **`embed` group, CPU torch.** Add to `pyproject.toml`:
    - `[[tool.uv.index]] name = "pytorch-cpu", url = "https://download.pytorch.org/whl/cpu", explicit = true`
    - `[tool.uv.sources] torch = [{ index = "pytorch-cpu", marker = "sys_platform == 'linux'" }]`

    Then run `uv add --group embed sentence-transformers "torch>=2.6"`. If the lock cannot resolve torch for Python 3.14, stop and report; do not narrow `requires-python`. Check `uv.lock`: no `nvidia-*` package.
15. **`build` scope and output.**
    - Chunks to embed: `chunk_version` equal to the index's `chunk_version`, every family, every review and lifecycle state.
    - Insert batches of 64 rows with `Prefer: return=minimal,resolution=ignore-duplicates`, so a concurrent build is not an error.
    - Exits:
      - a `--version` with no row exits 8;
      - a version with no active chunk set embeds 0 rows and exits 0;
      - a failed follow-up check exits 6 and leaves the status unchanged.
    - Output: `build` prints the `embedded …` line, then the `check` JSON line.
16. **`fetch`.**
    - It needs sign-in (it reads the index row).
    - It downloads only the approved weights plus the small files. Pass `allow_patterns=["*.json", "*.txt", "*.model", "1_Pooling/*", <weights>]`, where `<weights>` is `"pytorch_model.bin"` for bge-m3 and `"model.safetensors"` for Qwen. The bge-m3 repo also holds `onnx/model.onnx_data` (2.27 GB), which is not approved.
    - After the download it prints each file and its size, and fails with exit 7 if the total is more than 100 MB above the approved weight size.
    - For the mock index it exits 0 with `nothing to fetch`.
    - A download error exits 7.
17. **Tests that kill the two S4-B mutants.**
    - The integration test ingests two versions, V1 and V2, and builds with `--version V1`. It then asserts `check --version V2` exits 6 with `missing` equal to V2's child-chunk count.
    - It re-ingests V1, so the old chunk set's `emb` rows are left stale. `rag_retry_processing_job` refuses an indexed job (`55000`), so the test enqueues again with a new `Idempotency-Key` header (`routers/documents.py:156-158`) and runs `ingest.main(["--once", "--version", V1])`. It asserts that `check --version V1` exits 6, then 0 after `build --version V1`. The stale rows do not count as `present`.

**B9-S4-C**

18. **Files and router details.** Added files: `src/rag_api/versions.py`, `README.md`, and `tests/test_retrieve_api.py`. In that test, add a resolver route returning `[]` to `happy()` and every other route set, and change the latency assertion at `:90` to `{"retrieve_ms", "embed_ms", "gate_ms"}`.
    - **Pipeline versions.** The module constant `PIPELINE` stays as the lexical-only value. A request uses `dict(PIPELINE, embedding_index=<name>, retriever=HYBRID_RETRIEVER_VERSION)` on the hybrid path. A `MIXED_INDEXES` fail is traced with the module `PIPELINE`.
    - **Database calls.** The resolver and `vector.search` go through `read()`, so they count in `db_ms`. `read()` turns every `PgError` into `db_error`, so the resolver is wrapped in a small function, passed to `read()`, that catches `PgError` with code `22023` itself and raises `ApiError(400, "INDEX_NOT_USABLE")`. Other codes re-raise and reach `db_error`.
    - **Latency.** `embed_ms` is measured around `embed_query` alone. `gate_ms = total_ms - db_ms - embed_ms`.
    - **Errors.** `INDEX_MISCONFIGURED`, `INDEX_NOT_USABLE` and `EMBEDDER_UNAVAILABLE` are HTTP errors with no trace row, like the Stage 3 database errors. The README sentence "Every call that reaches the gate writes one row" gains "(HTTP errors write none)".
    - **Ranks.**
      - `lexical_ranks` and `vector_ranks` cover each full leg, up to 100 each.
      - `candidate_chunk_ids` and `fused_ranks` cover the kept fused list.
      - On a zero query vector, the request stays hybrid: `retriever` is `hybrid-rrf-v1`, and the fused list is the lexical leg alone.
    - **README.** Update the "Retrieval" section with:
      - the new field;
      - the 4 new codes;
      - the evaluation-response keys;
      - `uv run --group embed` for an API that serves an assigned index;
      - the `indexes` commands.

      Add one line in the Forms section: `suggest` answers `retrieve failed: HTTP 503 EMBEDDER_UNAVAILABLE` when an index is assigned and the API runs without the `embed` group.
19. **`indexes status`.** `--to failed` and `--to retired` require `--yes`, because the definers have no way back. Without `--yes`, the command exits 1 with `this status cannot be undone; add --yes`.
20. **Runner.**
    - `--embedding-index` with `--validate-only`, with no `--pipeline`, or with `--pipeline stub` exits 1. The check runs before the `--validate-only` return.
    - The id goes in as `run_live(cases, embedding_index_id=None)` and then to `LivePipeline(base_url, token, embedding_index_id=None)`.
    - The `LivePipeline` timeout becomes 120 s.
    - Before case 1 it sends one warm-up request (`{"query": "warm up", …}`) and ignores the result.
    - It raises `ValueError` when a response's `embedding_index` (null included) differs from the first response's.
    - The report stores the requested id as `pipeline_versions["requested_embedding_index_id"]` when one is set.

**B9-S4-D**

21. **Before step 3:**
    - `indexes list` must show no open assignment. If one shows, stop and report.
    - The runner's existing private-version check must pass. It refuses to run when indexed private `body_rule_source` versions are readable by the token.
22. **Step 3 retry.** If `check` exits 6 because another session ingested or deleted fixtures between `build` and `check`, run `build` again, up to 3 times in all, then stop and report.
23. **Step 4.**
    - The baseline report must have no `embedding_index` key in `pipeline_versions`.
    - Latency means come from local `psql` over `retrieval_traces`, filtered by `caller_id = <bake-off user>` and `created_at` between the run's start and end. Exclude the warm-up row (`redacted_query = 'warm up'`).
24. **Step 7 backtest.**
    - Take the lock `scratch-demo/locks/rag-global-assign.lock` (same pattern as `test-rls.lock`, R4.2) for the whole of step 7, and check `ListAgents` first. Stage 3 and Stage 4 suites and forms `suggest` must not run while a `global_authority` assignment is open. State this in the hand-back.
    - Retrievals use `scripts/rag/query.sh` in production mode with the questions of `dev-0001` to `dev-0005`, as the bake-off `eventar_staff` user. That user's organisation must have no open `organisation_private` assignment (`indexes list`).
    - Trace checks use local `psql`, filtered by `caller_id` and `created_at >= <group start>`, not "the 5 newest".
    - **Final state (replaces step 7's last bullet):** after the backtest, `indexes close --family body_rule_source`. No `global_authority` assignment stays open. Local retrieval returns to lexical only, so the Stage 3 and Stage 4 suites and forms `suggest` keep working without the `embed` group. Both real indexes stay `active` with no open assignment. Turning hybrid on for staff is a separate go from Ivan.
25. **Step 5 winner rule (unchanged).** It also reports `false_pass_rate` for the baseline and both indexes next to each other, because the gate cannot abstain on the hybrid path (item 8).

#### B9-S4-A — index functions, three index tables, grant tests (`sql`)

**Files.** Four migrations, copied from `docs/plans/rag/B9-S4-A-schema-spec.sql` with no design change:
- `supabase/migrations/20261211100000_rag_stage4_index_functions.sql`: the spec from its top to the `FILE: 20261211110000` line.
- `supabase/migrations/20261211110000_rag_emb_0b6e00f0_mock.sql`: the `FILE: 20261211110000` section, up to the `FILE 3 header row` comment.
- `…120000_rag_emb_0b6e0001_bge_m3.sql` and `…130000_rag_emb_0b6e0002_qwen3.sql`: the mock file with each `0b6e00f0` replaced by `0b6e0001` or `0b6e0002`. Then replace the `values (…)` row and the audit payload's `'model'` value with the "FILE 3 header row" and "FILE 4 header row" given at the end of the spec.

Proven 2026-12-10: all four files applied inside `BEGIN … ROLLBACK` on the local stack, with smoke results:
- 3 tables, RLS on each;
- `42501` for an `authenticated` insert, a `service_role` update and truncate, an `anon` select, and `service_role` executing the search;
- a wrong vector length raises `expected 1024 dimensions`;
- the resolver returns 0 rows with no assignment, 1 row for the assigned organisation and 0 for another organisation;
- the override is refused for a `draft` index (`22023`) and for `body_admin` (`42501`);
- closing an assignment writes `rag_index_assignment_closed`;
- the old-argument trace call still works;
- deleting a chunk removes its `emb_0b6e00f0` row;
- after `ROLLBACK`, 0 `emb_` tables, 0 index rows and 0 new functions.

If a later migration lands before these timestamps, rename to the next free timestamps and say so in the hand-back.

**Test.** New file `tests/rls/rag_stage4.rls.test.ts`, following `tests/rls/rag_stage3.rls.test.ts` (users, organisations, teardown). One test per bullet:
- For each of `emb_0b6e00f0`, `emb_0b6e0001` and `emb_0b6e0002`: `authenticated` insert gives `42501`, `anon` select gives `42501`, `service_role` update gives `42501`, `service_role` insert then delete round-trips. Use a chunk of a fixture version, and the vector `[1, 0, …, 0]`.
- `rag_vector_search_0b6e00f0` as `eventar_staff` returns the fixture chunk with rank 1.0; `anon` and `service_role` get `42501`.
- `rag_resolve_embedding_index`:
  - no assignment gives 0 rows;
  - after `rag_assign_retrieval_index('organisation_private', <run org>, 'body_rule_source', mock)` it gives one row, `storage_table = 'emb_0b6e00f0'`;
  - a `body_admin` of a second run organisation gets 0 rows;
  - an override as `body_admin` gives `42501`;
  - an override naming `0b6e0001` while that index is `draft` gives `22023`.
- `rag_close_retrieval_index_assignment` as `service_role` closes it; a second call gives `P0002`; `authenticated` gets `42501`.
- `rag_record_retrieval_trace` stores `vector_ranks` and `fused_ranks`.

Do not change `tests/rls/rag_audited_table_writes.rls.test.ts`. The `emb_*` tables are not audited, so Hard Rule 11 does not apply, as for `chunks`.

**Gates.** `supabase migration up --local`; `pnpm test:rls` under the lock (R4.2). Report the counts. Check by query that `has_table_privilege('service_role','public.emb_0b6e0001','update')` is false. No TypeScript app code changes, so tsc, eslint and build are not run unless the test file needs them (tsc runs on the test file).

#### B9-S4-B — embedders and the `embed` command line (`python`)

**Files.**
- `pyproject.toml`: new dependency group `embed`, made with `uv add --group embed sentence-transformers "torch>=2.6"`. Record the resolved versions in the hand-back. `uv.lock` is updated, and CI's `uv sync --frozen` must still pass without the group.
- `src/rag_api/embedders/__init__.py`: registry, `get`, `Embedder` protocol, `EmbedderError` (R5.2).
- `src/rag_api/embedders/mock.py`: R5.2 algorithm.
- `src/rag_api/embedders/local.py`: the sentence-transformers loader (R5.2 table).
- `src/rag_api/worker/embed.py`: the command line, run as `python -m rag_api.worker.embed`.
- `tests/test_embedders.py` (unit) and `tests/test_embed_integration.py` (`integration` marker).

**Commands.**
- `fetch --index <uuid>`. This is the only command that uses the network.
  - It reads the index row.
  - For the mock index, it prints `nothing to fetch` and exits 0.
  - Otherwise it calls `huggingface_hub.snapshot_download(repo_id=model, revision=<sha from embedding_version>)` and then loads the model once through `embedders.get` to prove offline loading works.
- `build --index <uuid> [--version <uuid>]`.
  - Index status `draft`: set `building` first (`rag_set_embedding_index_status`).
  - `building`, `evaluating`, `approved` and `active` are filled as they are.
  - `retired` and `failed` exit 5.
  - Rows to embed: child chunks (`parent_chunk_id` not null) of every `document_versions` row with `active_chunk_set_id` not null, or only `--version`. Read the versions, then each version's chunks with `chunk_set_id=eq.<active_chunk_set_id>` and `parent_chunk_id=not.is.null`, then the ids already in the index table. Embed only the missing ones.
  - Insert through PostgREST in batches of 64 rows: `{chunk_id, embedding, content_sha256}`.
    - `embedding` is the string `"[" + ",".join(f"{x:.8g}" for x in v) + "]"`.
    - `content_sha256` is the chunk's value as read (`\x…`).
  - Then run `check` with the same arguments. If it passes and the status is `building`, set `evaluating`.
  - Print one line: `embedded <n> chunks into <name>; status <status>`.
- `check --index <uuid> [--version <uuid>]`.
  - Print JSON `{"index": name, "expected": e, "present": p, "missing": m, "hash_mismatch": h}`.
  - `expected` counts the child chunks of active chunk sets in scope; `present` counts those with a row; `missing = expected - present`; `hash_mismatch` counts rows whose `content_sha256` differs from the chunk's.
  - Exit 0 when `missing = 0` and `hash_mismatch = 0`; otherwise exit 6.

**Tests (unit).**
- Mock: the same text gives the same vector; norm is 1.0 ± 1e-6; `"cpd points"` against itself gives cosine 1.0; `"alpha"` against `"beta"` gives a cosine whose absolute value is below 0.1; the empty text gives the zero vector.
- Registry: an unknown version raises `EmbedderError`; importing `rag_api.embedders` does not import `sentence_transformers` (check `sys.modules`).
- Argument parsing: exit 1 on a bad uuid.

**Tests (integration).**
- One run organisation, one ingested fixture PDF (reuse the S3-E fixture builder), the mock index.
- `build --version` gives `missing 0`.
- Delete one `emb_0b6e00f0` row by `service_role`: `check` exits 6 with `missing 1`. `build` refills it, and `check` exits 0.
- A not-signed-in run exits 2.
- Teardown per R5.2.

**Gates.** `uv run pytest -q` on the local stack, and `uv run pytest -q -m "not integration"` without the `embed` group installed (`uv sync --frozen` first). Mutants, 3 or more: drop the normalisation; skip the `--version` filter; count `present` over every row instead of the active set. Each must fail a test.

#### B9-S4-C — hybrid `/retrieve`, fusion, `indexes` command line (`python`)

**Files.**
- `src/rag_api/retrievers/fusion.py` (R5.2).
- `src/rag_api/retrievers/vector.py`: `search(client, function_name, embedding, families) -> list[dict]`. It calls `/rest/v1/rpc/<function_name>` with `{"p_embedding": embedding, "p_families": families, "p_limit": 100}`.
- `src/rag_api/routers/retrieve.py` (changed).
- `src/rag_api/worker/indexes.py`, run as `python -m rag_api.worker.indexes`.
- `evaluation/pipelines.py` and `evaluation/runner.py` (changed).
- `tests/test_fusion.py`, `tests/test_retrieve_hybrid.py` (unit, fake client) and `tests/test_hybrid_integration.py`.

**`/retrieve` changes.**
1. Add `evaluation_embedding_index_id: UUID | None = None` to `RetrieveRequest`. A model validator gives 400 `INVALID_REQUEST` when it is set and `response_mode` is not `evaluation`.
2. After `check_scope`, call the resolver (R5.2) with `p_index_id` set to the override or null. Then run the existing step 4 query.
3. Lexical leg as today.
4. Hybrid only:
   - embed the query with the index's embedder (`embedders.get(embedding_version).embed_query`);
   - skip the vector leg on a zero vector;
   - otherwise run `vector.search`;
   - then `candidates = fusion.rrf([lexical, vector])`.
   Lexical only: `candidates` is the lexical list, as today.
5. `check_candidates`, `pick` and `check_results` are unchanged. `pick` sorts by `-rank`, which is the fused score.
6. `PIPELINE` becomes per request: a copy with `embedding_index` and `retriever` set (R5.2).
7. Trace:
   - `p_candidate_chunk_ids` is the fused order;
   - `p_lexical_ranks` and `p_vector_ranks` map each chunk id to its 1-based leg position;
   - `p_fused_ranks` maps each chunk id to its 1-based fused position (`{}` on the lexical-only path);
   - `latency_by_stage` gains `embed_ms` (0 on the lexical-only path).
8. The evaluation response gains `vector_ranks` and `fused_ranks`.

**`indexes` commands.**
- `list`: one line per index (`id name status model`), then each open assignment (`scope family organisation index-name since`).
- `status --index <uuid> --to <status>`: calls `rag_set_embedding_index_status`.
- `assign --index <uuid> --family <family> [--organisation <uuid>]`:
  - scope is `organisation_private` with `--organisation`, otherwise `global_authority`;
  - the mock index with `global_authority` exits 1;
  - it reads the current open assignment first and prints `assigned <name> to <scope> <family>; previous <name or none>`;
  - a rollback is `assign` with the previous index.
- `close --family <family> [--organisation <uuid>]`: calls `rag_close_retrieval_index_assignment` and prints `closed <scope> <family>; now lexical only`.

**Runner.** `--embedding-index <uuid>` is allowed only with `--pipeline live`; otherwise it exits 1. `LivePipeline(base_url, token, embedding_index_id=None)` sends `evaluation_embedding_index_id` when it is set. The report's `pipeline_versions` already records `embedding_index`.

**Tests (unit).**
- RRF worked example (R5.2); tie on score broken by chunk id; a chunk in one leg only; `keep=100` cuts at 100.
- Router with a fake client:
  - no resolver rows gives lexical only, with `embedding_index` null;
  - rows for one of two families gives `MIXED_INDEXES`;
  - two different index ids give `MIXED_INDEXES`;
  - a bad `storage_table` gives 500 `INDEX_MISCONFIGURED`;
  - `22023` from the resolver gives 400 `INDEX_NOT_USABLE`;
  - `EmbedderError` gives 503;
  - an override in production mode gives 400;
  - a zero query vector gives an empty `vector_ranks` and still passes.

**Tests (integration).** One run organisation with a `body_admin` and an `eventar_staff`, one ingested approved fixture version, mock index built with `--version` and assigned to the run organisation.
- `/retrieve` returns `pipeline_versions.embedding_index = "mock-hash-1024"` and `retriever = "hybrid-rrf-v1"`, and the trace row has non-empty `vector_ranks` and `fused_ranks`.
- The query `the and of` passes through the vector leg alone, with an empty `lexical_ranks`. The `english` configuration drops all three words as stop words, so the lexical leg is empty, while the mock embedder keeps them.
- `indexes close` brings the next response back to `embedding_index` null.
- The evaluation override from `eventar_staff` works with no assignment.

**Gates.** pytest on the local stack, plus the CI command. Mutants, 3 or more: RRF `k=0`; ties broken by chunk id descending; the override allowed in production mode. Each must fail a test.

#### B9-S4-D — bake-off, activation, rollback backtest (`python` + `content`)

Needs: S4-C DONE, the local corpus ingested (`evaluation/tools/ingest_corpus.py`, S3-E), and the 24 development cases loaded.

1. `uv sync --group embed`. Confirm `torch>=2.6` in `uv.lock`.
2. `embed fetch --index 0b6e0001-…` and `embed fetch --index 0b6e0002-…`. Record the downloaded file list and sizes.
   - Confirm each licence on the model card at the pinned revision: bge-m3 MIT, Qwen3 Apache-2.0.
   - Confirm the prompt configuration (R5.2).
   - On any mismatch, stop and report.
3. `embed build` then `embed check` for both indexes, with no `--version`. Both must exit 0. Record the time each build took and the chunk count.
4. Start the API with `uv run --group embed` on port 8100. Run the runner on the development partition three times:
   - no override (lexical baseline; no assignment exists yet);
   - `--embedding-index 0b6e0001-…`;
   - `--embedding-index 0b6e0002-…`.
5. **Winner** (R2.6): the higher `passage_recall_at_k` at k = 10. Within 0.01 of each other, `bge-m3` wins.
   - Report k = 5 / 10 / 20 recall, `false_pass_rate`, `abstention_specificity`, `citation_exact_match`, and the mean `embed_ms` and `retrieve_ms` for all three runs.
   - If neither index beats the lexical baseline at k = 10, stop: do not activate, and report to Ivan.
6. `indexes status` → `approved` for both, so both can be assigned in the backtest.
7. **Rollback backtest** (Stage 4 tests), with `--family body_rule_source`, `global_authority`, on the local stack only:
   1. assign the loser (A), run 5 retrievals;
   2. assign the winner (B), run 5;
   3. assign A again, run 5;
   4. `close`, run 5.
   - For each group, read the 5 newest `retrieval_traces` and check `pipeline_versions.embedding_index`: A, B, A, then null.
   - Then assign the winner again.
   - Final local state: the winner active for `global_authority` `body_rule_source`; the loser `active` with no open assignment (`rag_assign_retrieval_index` set it active in step 1).
8. Hand-back `docs/plans/rag/B9-S4-D.md`:
   - the R2.6 Decisions Log entry text for the embedding model, naming the winner, its revision and the numbers (next free Q number, `eventar-decision-doc-alignment` step 3);
   - the vendor register update.
   - Seoul gets the four migrations only on Ivan's go. Hosted tables stay empty until Stage 9.

**Gates.** The runner reports as files under `scratch-demo/rag-eval/`; the pytest suites on the local stack; dev and user lenses on the Stage 4 diff (phase-completion protocol).

## Total sequencing view

R3: this diagram predates R2 and R3. Use R3.6.

```
Pre-work (1d Ivan)
    ↓
Stage 1 security+schema (7–10d)
    ↓
Stage 2 evaluation scaffold (3–5d) — case authoring is separate
    ↓
Stage 3 one format e2e — DOCX (10–15d)
    ↓
Stage 4 embeddings+hybrid (5–7d + 1–2wk bake-off)
    ↓
Stage 5 remaining formats (5–8d × 3 = 15–24d)
    ↓
Stage 6 gate calibration (7–10d)
    ↓
Stage 7 reranker eval (0 or 5–10d)
    ↓
Stage 8 observability eval (0 or 3–7d)
    ↓
Stage 9 production release (3–5d)
```

**R1 changes to this view**: Stage 3 is 12–18d. Stage 7 is planned at 5–10d, not 0. D2 is accepted, so the order after Stage 5 is 7 → 6 → 8 → 9 (the diagram below still shows the old order). Net effect on the ballpark below: about +1 to +2 weeks, less the second calibration pass that D2 avoids.

Wall-clock ballpark, assuming solo build with normal Eventar interruptions: **~10–14 weeks** for a real Stage-9 release, longer if the embedding bake-off or corpus availability drags.

Stages 1–3 are the minimum viable slice: after those, retrieval works over one format with FTS-only, gated, RLS-scoped. That is a valid stopping point if priorities change.

## Handing stages to subagents

Per Eventar's phase-completion protocol, **every "shipped" claim runs three separate agents**. Suggested dispatches:

- **Dev-lens agent** per stage: `feature-dev:code-reviewer` or `superpowers:code-reviewer`. Prompt: "Review the diff for stage N of the RAG build against `docs/plans/2026-08-29-rag-guideline-v0.5.2.md`. Verify Hard Rule 11 grant matrix + 42501 tests on every audited table. Verify no B3 write. Verify import-boundary test present. Verify audit-insert-last on any processing_jobs transition that writes audit_events."
- **User-lens agent** per stage: `general-purpose` with an explicit user-role brief. Prompt: "You are an organiser (or body_admin / eventar_staff — pick per the stage). Walk the shipped surface. Look for misleading copy, dead ends, dependencies I have to discover. Read every error message in context."
- **Backtest** per stage: driven from the main session via curl + Supabase MCP + `pytest -q`. Not delegated.

Every stage's plan file (created at kick-off) records which agent ran which lens, what they found, and what was fixed.

## What is deliberately NOT in this plan

- **A rule-pack editor UI.** Rule packs are code. The RAG surface for authors is a lookup + citation-copy workbench, dev-only until a real end-user role exists (guideline §4.3).
- **`participation_evidence` ingestion.** Personal data, outside Phase 1 (guideline §2.6).
- **Live web crawling.** Deferred (guideline §2.6).
- **OCR execution.** Detection required, execution deferred (guideline §2.6).
- **Any write to `credit_ledger` or another B3 table.** Permanent boundary (guideline §1.2).

## Kickoff readiness

- [ ] Q41 pasted into vault `02 — Decisions Log.md`
- [ ] Vault notes updated per [vault-updates-2026-08-29.md](vault-updates-2026-08-29.md)
- [ ] Container host account provisioned
- [ ] pg_cron + pgvector confirmed available on target Supabase project
- [ ] Grant-MVP week (Stage 10.4/10.9) closed
- [ ] Q26 / doctrine D.1 fork resolved OR explicit go-ahead to proceed in parallel

When all six ticks land, Stage 1 can start.

**R1**: one more tick before Stage 3 (not Stage 1): P6 corpus language count done, which settles D5. D1–D4 were ruled 2026-11-16.

**R2: the checklist above is superseded.** Stages 1 and 2 may start now (ruling E4). Start conditions for every stage are in "Revision R2 → R2.2". Ivan's remaining items are in R2.8.

## R1 evidence (2026-11-16)

Verified = the source page or file was read this session. Everything else is marked.

- **e-means**: arXiv 2611.09501 and the faiss `contrib/e_means` README (verified). In `faiss-cpu` 1.16.0 per release notes (verified); wheel contents not opened. No independent replication found.
- **ragflow**: Apache-2.0 (verified, LICENSE). Patterns read at tag v0.20.5 (Python: `rag/nlp/__init__.py`, `rag/app/laws.py`, `manual.py`, `table.py`, `rag/nlp/search.py`, `rag/raptor.py`, `deepdoc/parser/pdf_parser.py`) and v1.0.0 (Go: `internal/ingestion/component/knowledge_compiler/tree/`). Its only k-means is a 1-D column detector in the Go PDF layout code. Not read: `task_executor.py`, DeepDoc model licences, the Go evaluation entity.
- **Contextual retrieval and reranking**: Anthropic, 2024-09-19 (verified). ViDoRe V3, arXiv 2601.08620 (verified).
- **Structure methods**: HippoRAG 2, arXiv 2502.14802, Table 2 (verified). RAPTOR's own ablation figure is from a search snippet, not the paper.
- **Parsing**: OmniDocBench v1.6 table (verified; scores largely self-reported by model authors). Docling's ParseBench figure is a snippet from a vendor benchmark.
- **pgvector limits and exact search**: pgvector README (verified).
- **Not verified**: live embedding leaderboard order; Traditional Chinese quality of any embedder or reranker; which BM25 extensions hosted Supabase offers; evaluation gold-set size guidance (practitioner sources only).
