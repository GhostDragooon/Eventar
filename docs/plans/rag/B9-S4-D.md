# B9-S4-D hand-back — bake-off, activation, rollback backtest (2026-12-10)

Card: `docs/plans/2026-08-29-rag-execution-plan.md`, Revision R5, B9-S4-D, with R5.4 items 21–25. Status: **bake-off, activation and rollback backtest run on the local stack. The Stage 4 reviews found two loader defects: the fixes are in this change (Review fixes), and the Qwen index was rebuilt and the bake-off re-run in float32. Committed (dd597542) and pushed on Ivan's go.**

**Result: `Qwen/Qwen3-Embedding-0.6B` at `97b0c614` wins.** Passage recall at k = 10 is 0.85, against 0.825 for bge-m3 and 0.775 for the lexical baseline. The float32 re-run (section 4b) gave the same quality numbers.

## Steps and evidence

### 1. `embed` group
`uv.lock`: `torch 2.15.0` (PyPI, macOS) and `2.15.0+cpu` (pytorch-cpu index, Linux). The specifier is `>=2.6`. The lock has 0 `nvidia-*` packages.

### 2. Weights, licences and prompts
`embed fetch` for both indexes exited 0. The download took 292 s for bge-m3 and 194 s for Qwen.

| Index | Weights | Total downloaded | Above weights |
|---|---|---|---|
| bge-m3 | `pytorch_model.bin` 2,271,145,830 B | 2,315,470,508 B (15 files) | 44 MB (tokenizers, plus small `onnx/*.json` and `onnx/*.model` files that match the allow patterns; no `onnx/model.onnx_data`) |
| Qwen | `model.safetensors` 1,191,586,416 B | 1,207,470,234 B (10 files) | 16 MB |

The licences and prompt files were read on 2026-12-10 from the Hugging Face API and the raw files at the pinned revisions:
- **bge-m3** at `5617a9f61b028005a4858fdac845db406aefb181`:
  - licence `mit` (card metadata and README front matter);
  - `config_sentence_transformers.json` holds only `__version__`, so it defines no prompts. This matches R5.2.
- **Qwen3-Embedding-0.6B** at `97b0c614be4d77ee51c0cef4e5f07c00f9eb65b3`:
  - licence `apache-2.0`;
  - the prompts are `query` (`"Instruct: Given a web search query, retrieve relevant passages that answer the query\nQuery:"`) and `document` (`""`);
  - `default_prompt_name` is `null`. This matches R5.2.
  - The empty `document` prompt is not named in R5.2. It adds nothing, because the code passes no prompt name for documents and the default is null. Recorded, not changed.

### 3. Build and check
Before the build, `indexes list` printed `0 open assignments`. The runner's private-version check passed on all three runs (R5.4 item 21).

| Index | Chunks | `build` wall time | `check` |
|---|---|---|---|
| bge-m3 | 121 | 65 s | exit 0: `expected 121, present 121, missing 0, hash_mismatch 0` |
| Qwen | 121 | 263 s (824 s CPU) | exit 0: same counts |

No retry was needed (R5.4 item 22). Both indexes moved to `evaluating`.

### 4. Bake-off
The API ran with `uv run --group embed` on :8100. The runner used the development partition (24 cases). The reports are in `scratch-demo/rag-eval/s4d-{baseline,bge,qwen}.json`. The baseline report has no `embedding_index` key (R5.4 item 23).

| Metric | Lexical baseline (`fts-v1`) | bge-m3 (`hybrid-rrf-v1`) | Qwen (`hybrid-rrf-v1`) |
|---|---|---|---|
| passage recall @5 | 0.75 | 0.775 | 0.75 |
| **passage recall @10** | **0.775** | **0.825** | **0.85** |
| passage recall @20 | 0.90 | 0.925 | 0.925 |
| reciprocal rank @10 | 0.569 | 0.645 | 0.672 |
| document recall @10 | 0.95 | 0.95 | 0.95 |
| false_pass_rate | 0.208 | 0.208 | 0.208 |
| abstention_specificity | 1.0 | 1.0 | 1.0 |
| abstention_sensitivity | 0.0 | 0.0 | 0.0 |
| citation_exact_match | 1.0 | 1.0 | 1.0 |
| mean `embed_ms` | 0.0 | 1,605.7 | 513.3 |
| mean `retrieve_ms` | 81.5 | 210.4 | 212.9 |

The latency means come from local `psql` over `retrieval_traces`. Each mean covers 24 rows, filtered by the bake-off user's `caller_id` and the run window, with the `warm up` row excluded.

### 4b. Re-run in float32 (after the dev-lens review)
The first run loaded Qwen in bfloat16 and bge-m3 in float32 (Review fixes, item 1). The fix pins float32 for both models. Then:
- the 121 bfloat16 rows of `emb_0b6e0002` were deleted (local stack);
- `embed build` rebuilt Qwen: 121 chunks, 435 s, with no bfloat16 or Hugging Face network warning;
- `check` exited 0;
- the three runs were repeated. Reports: `scratch-demo/rag-eval/s4d-{baseline,bge,qwen}-fp32.json`.

**Quality is identical to the first run, to every digit:** passage recall @5/@10/@20, reciprocal rank, document recall, false pass rate, abstention and citation.

**The API latencies in this re-run are not valid.** This machine has 8 GB of RAM and had 13.5 GB of swap in use, and the API held both float32 models at once. The trace means were 5,527 ms (bge-m3) and 36,108 ms (Qwen) per query embedding. Measured instead with one model loaded at a time, 24 development questions after a warm-up, swap still 12.9 GB:

| Model (float32) | Mean query embedding |
|---|---|
| bge-m3 | 3,525 ms |
| Qwen | 694 ms |

Treat these as indicative only. The latencies in the table in section 4 were also taken with both models loaded, so no latency figure in this hand-back is a clean benchmark. The winner rule uses recall only.

**Memory for Stage 9.** Each float32 model needs about 2.3 to 2.4 GB of RAM. Size the host for the one assigned model, not both.

### 5. Winner
The rule is R2.6: the higher recall at k = 10 wins, and bge-m3 wins a tie within 0.01. Qwen scores 0.85 and bge-m3 0.825. The gap is 0.025, more than 0.01, so **Qwen wins**. Both indexes beat the lexical baseline (0.775), so activation went ahead.

The gate cannot abstain on the hybrid path (R5.4 item 8), so it is measured, not assumed:
- `false_pass_rate` is 0.208 for all three runs, unchanged from Stage 3;
- `abstention_sensitivity` stays 0.0.

Stage 6 calibration still owns both.

### 6. Approval
`indexes status --to approved` was run for both indexes. Each went from `evaluating` to `approved` and exited 0.

### 7. Rollback backtest
- **Lock.** `scratch-demo/locks/rag-global-assign.lock` was held for the whole step, and `ListAgents` was checked first. The only peer was idle on frontend work. Stage 3 and Stage 4 suites and forms `suggest` must not run while a `global_authority` assignment is open; none ran.
- **Retrievals.** Each group ran `scripts/rag/query.sh` in production mode with dev-0001 to dev-0005, as the bake-off `eventar_staff` user. Its organisation had no open assignment.
- **Trace check.** Local `psql`, filtered by `caller_id` and `created_at >=` the group start.

| Group | Command | Answers | Traces `pipeline_versions.embedding_index` |
|---|---|---|---|
| 1 | assign bge-m3 (A) | 5 × `pass` | `bge-m3@5617a9f6` × 5 |
| 2 | assign Qwen (B) | 5 × `pass` | `qwen3-embedding-0.6b@97b0c614` × 5 |
| 3 | assign bge-m3 (A) | 5 × `pass` | `bge-m3@5617a9f6` × 5 |
| 4 | close | 5 × `pass` | null × 5 |

Then, as the card asks, the winner was assigned again. Per R5.4 item 24, `indexes close --family body_rule_source` followed.

The backtest ran before the float32 rebuild, while the Qwen vectors were still bfloat16. It tests which index serves, not the vector values, so it was not repeated.

**Final local state:**
- 0 open assignments;
- bge-m3, Qwen and the mock index all `active`;
- local retrieval is lexical only.

**Turning hybrid on for staff is a separate go from Ivan.**

**One wrong turn.** The first backtest script stopped after group 1's retrievals, because `P` was not exported to the child shell. That left the bge-m3 assignment open for a few seconds after the lock was released. The second run took the lock again and assigned bge-m3 over the open assignment (`previous bge-m3@5617a9f6`), then completed. Each group's trace check filters by its own start time, so the 5 stray traces were not counted.

## Fixture teardown
- The bake-off fixture, run `273349ce`, was one organisation, one `eventar_staff` staff row and one auth user.
- Deleted, in this order: its 100 `retrieval_traces` (3 × 24 runner rows, 3 warm-up rows and 25 backtest rows), the staff row, the organisation, the auth user. 0 left.
- The float32 re-run used a second fixture, run `468a4b00`: 75 traces, then the same deletion order. 0 left.
- `credit_ledger` was 1,901 before and after.
- **Kept, as the record:** 5 closed `retrieval_index_assignments` rows and 13 `audit_events` (6 `rag_embedding_index_status_changed`, 5 `rag_index_assigned`, 2 `rag_index_assignment_closed`). Their actor is the deleted fixture user; no foreign key ties them to `auth.users`.
- The `emb_0b6e0001` and `emb_0b6e0002` rows (121 each) stay: they are the built indexes.

## Review fixes (Ivan: "Fix and re-run", 2026-12-10)
Both review lenses ran on the Stage 4 diff (`d2b35f53^..c921639c`). Fixed in this change, all under `services/rag_api/`:
1. **Qwen loaded in bfloat16.** Dev lens, verified by execution. transformers 5 takes the model config's dtype when none is given. `embedders/local.py` now passes `model_kwargs={"dtype": torch.float32}`. A probe shows both models load as `torch.float32`.
2. **bge-m3 called the Hugging Face Hub on every load.** Dev lens, verified with a socket guard. transformers asks for a safetensors conversion of `pytorch_model.bin`, and `local_files_only` does not stop that. `local.py` now sets `HF_HUB_OFFLINE=1` (`setdefault`) before the import. The same probe now shows 0 connections for both models. `embed fetch` imports `huggingface_hub` first, so its download is not affected.
3. **A `RuntimeError` from torch gave a 500.** It is now `EMBEDDER_UNAVAILABLE` at load and at encode time.
4. **Two cold requests could load a model twice.** `embedders.get` now takes a lock around the cached loader.
5. **`build --version` could move a `draft` index to `evaluating`** after covering one version only. Now only a build without `--version` promotes.
6. **The database's reason was dropped.** User lens. `PgError` now keeps the PostgREST `message`, and the command lines print it, for example `database error: 22023: index still has an open assignment`.
7. **`--help` cut off after the first paragraph.** User lens. `embed` and `indexes` now print the whole docstring (as `forms` does), and `--index`, `--version` and `--organisation` have help text.
8. **README.** User lens:
   - `--group embed` without brackets;
   - `fetch` is the only network command (about 2.3 and 1.2 GB into `~/.cache/huggingface`);
   - index ids come from `indexes list`;
   - the status lifecycle as the definer allows it, `approved` against `active`, and closing before retiring;
   - which index serves;
   - exit 5 names the reason;
   - Evaluation step 1 needs `--group embed` for `--embedding-index`;
   - the two section headings now read "Stages 3 and 4".

Tests: 5 new tests in `tests/test_embedders.py` (float32 and offline at load, `RuntimeError` at load and encode, one load under 4 threads, the database reason end to end, promotion with and without `--version`). 4 mutants, one per fix, were each killed by 1 failing test and restored.

**Not fixed, for Ivan:**
- **The audit event is not the last statement in the three `emb_*` migrations** (dev lens, confidence 50). It is written inside the DO block, before the DDL and the self-check. The migrations are applied locally and the lock is held only at deploy time. Moving the block changes applied migrations, so it is left for a ruling before Seoul.
- **`scripts/rag/query.sh` exits 0 on an HTTP error.** This is documented behaviour. Changing it changes the script's contract.
- **The runner reads only `RAG_STAFF_JWT`** (about 1 hour), while `embed` and `indexes` also accept the `login` session. Documented.

## Decisions Log entry text (next free number: Q57)

> ## Q57: Embedding model for B9 retrieval is Qwen3-Embedding-0.6B, run locally (2026-12-10)
>
> **Decision.** B9 hybrid retrieval uses `Qwen/Qwen3-Embedding-0.6B` at revision `97b0c614be4d77ee51c0cef4e5f07c00f9eb65b3` (Apache-2.0), run in-process on CPU in float32 through sentence-transformers. It is index `qwen3-embedding-0.6b@97b0c614` (`emb_0b6e0002`, 1024 dimensions, cosine). The query prompt is `query`; documents use no prompt.
>
> **Evidence** (B9-S4-D bake-off, 24 development cases, local corpus of 4 indexed PDFs and 121 chunks):
> - passage recall @10: Qwen 0.85, bge-m3 0.825, lexical 0.775;
> - recall @5 / @20: Qwen 0.75 / 0.925, bge-m3 0.775 / 0.925;
> - reciprocal rank @10: Qwen 0.672, bge-m3 0.645;
> - mean query embedding, one model loaded, float32 (indicative; the 8 GB test machine was swapping): Qwen 694 ms, bge-m3 3,525 ms.
>
> Quality is the same in bfloat16 and float32 for Qwen; float32 is pinned so that the vectors do not depend on a library default.
>
> The R2.6 rule (higher recall @10; bge-m3 wins a tie within 0.01) picks Qwen by 0.025.
>
> **Runner-up.** `BAAI/bge-m3` at `5617a9f61b028005a4858fdac845db406aefb181` (MIT) stays built and `active` as the rollback index. The rollback backtest switched A → B → A → lexical with no restart.
>
> **Data boundary.** No external processor. Weights are downloaded once from Hugging Face, and chunk and query text never leave the environment.
>
> **Not decided here.** Turning hybrid on for staff (a `global_authority` assignment) is a separate go. Gate abstention on the hybrid path is Stage 6 (false pass rate 0.208, unchanged from lexical). Hosted tables stay empty until Stage 9.

## External processor register update (guideline §6.7, row "Embedding provider (TBD)")

| Service | Purpose | Data | Approval |
| --- | --- | --- | --- |
| None: Qwen3-Embedding-0.6B (Apache-2.0), self-hosted in the FastAPI process and worker; weights from Hugging Face at a pinned revision | Vector generation | Chunk text and query text, processed locally; nothing is sent out | Q57 (2026-12-10) |

The Decisions Log entry and the register row are written here as text only. Each lands in the vault or the guideline when Ivan approves.

## Gates
| Gate | Result |
|---|---|
| G1 `embed` group, torch ≥ 2.6, no `nvidia-*` | met |
| G2 fetch for both indexes, sizes within 100 MB | met (44 MB, 16 MB) |
| G3 licences and prompts at the pinned revisions | met |
| G4 0 open assignments, private-version check | met |
| G5 build and check for both indexes | met (121 / 121, exit 0) |
| G6 three runner reports with the metrics and latencies | met |
| G7 winner, and both beat the baseline | met: Qwen |
| G8 both `approved` | met |
| G9 rollback backtest A, B, A, null; then closed; 0 open | met |
| G10 fixture deleted; `credit_ledger` unchanged | met |
| `uv run --group embed pytest -q`, local stack | **769 passed, 3 skipped** (764 before; +5) |
| Mutants on the review fixes | 4 of 4 killed (offline flag, `--version` promotion, lock, database message) |
| `ponytail:ponytail-review` over the fix diff | Lean already: net -0 lines |
| Qwen rebuilt in float32, bake-off re-run | met: same quality, winner unchanged |
| Dev and user lenses on the Stage 4 diff | ran; see Review fixes |


## Seoul
Seoul gets the four Stage 4 migrations only on Ivan's go. The hosted tables stay empty until Stage 9.
