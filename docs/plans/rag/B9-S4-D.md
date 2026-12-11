# B9-S4-D hand-back — bake-off, activation, rollback backtest (2026-12-10)

Card: `docs/plans/2026-08-29-rag-execution-plan.md`, Revision R5, B9-S4-D, with R5.4 items 21–25. Status: **bake-off, activation and rollback backtest run on the local stack. The Stage 4 reviews found two loader defects: the fixes are in this change (Review fixes), and the Qwen index was rebuilt and the bake-off re-run in float32. Committed (dd597542) and pushed on Ivan's go. The 2026-12-11 work (extra candidates, P6, P3, the six review items) is not committed.**

**2026-12-10 (R2.6 bake-off, historical): `Qwen/Qwen3-Embedding-0.6B` at `97b0c614` won.** Passage recall at k = 10 is 0.85, against 0.825 for bge-m3 and 0.775 for the lexical baseline. The float32 re-run (section 4b) gave the same quality numbers.

**Update 2026-12-11, latest (Ivan's second ruling): nothing is locked.** No default is selected. Qwen3-Embedding-0.6B, e5-large-instruct and Harrier-OSS-v1 0.6B are open candidates, and no model is the incumbent. The Qwen working assignment is closed, so retrieval is lexical only. No index was approved. See "Ivan's second ruling" below.

**Superseded (Ivan's first ruling): Qwen3-Embedding-0.6B is the working default and is assigned on the local stack; e5 and Harrier stay `evaluating`; nothing is final. No further candidates are added before the 200-case frozen set exists. Harrier-OSS-v1 0.6B was added as evidence: it equals Qwen at k = 10 (17 / 20) and has the highest k = 1 count, 11 / 20, one case ahead of Qwen (dev-0008), and the highest rr@10 sum (14.08 / 20). Both leads are directional only. EmbeddingGemma was dropped. The Q57 re-evaluation rule is recorded below, before any rerun. Not committed.**

**Update 2026-12-11 (superseded by the latest update above): `intfloat/multilingual-e5-large-instruct` leads (recall @10 0.925; paired 95 % interval against Qwen [+0.000, +0.200], so directional). Q57 is rewritten for e5 as the leading candidate, adoption conditional on a 200-case eval and swap-free latency; the index stays `evaluating`. Arctic-L v2 ties Qwen at 0.85. Qwen3-Embedding-4B is deferred to a larger host. The RAG infra guide cross-check is below. Not committed.**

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
*Historical (2026-12-10). The R2.6 winner rule is replaced by Q57: no default is selected.*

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

## Extra candidates: Arctic-L v2 and e5-large-instruct (Ivan, 2026-12-11)

Ivan asked for three more candidates before ruling on Q57: `Snowflake/snowflake-arctic-embed-l-v2.0`, `intfloat/multilingual-e5-large-instruct` and `Qwen/Qwen3-Embedding-4B`.

**Qwen3-Embedding-4B is deferred (Ivan's choice).** Its weights are 8 GB in bfloat16, 16 GB in float32, and it outputs 2560 dimensions. The test machine has 8 GB of RAM with its swap nearly full. It needs a host with 32 GB or more (Stage 8), and a decision on 2560 dimensions or truncation to 1024. Nothing was downloaded for it.

### Registration
| Index | id | Model at pinned revision | Licence | Query prompt |
|---|---|---|---|---|
| Arctic-L v2 | `0b6e0003-…` (`emb_0b6e0003`) | `Snowflake/snowflake-arctic-embed-l-v2.0@ac6544c8a46e00af67e330e85a9028c66b8cfd9a` | Apache-2.0 | `query: ` (from its config) |
| e5-large-instruct | `0b6e0004-…` (`emb_0b6e0004`) | `intfloat/multilingual-e5-large-instruct@274baa43b0e13e37fafa6428dbc7938e62e5c439` | MIT | `Instruct: Given a web search query, retrieve relevant passages that answer the query\nQuery: ` |

- e5 ships no prompt in its config: the instruction comes from its model card and is passed in `embedders.PROMPTS`. Documents get no prompt, as the card says.
- Migrations `20261212010000` and `20261212020000` copy the Qwen template. `seed.sql` and both RLS guard lists name the new tables.
- Both are 1024 dimensions. e5 reads at most 512 tokens. The longest child chunk is 304 tokens, so nothing is cut.

### Fetch and build
| Index | Download | Fetch | Build (121 chunks) | `check` |
|---|---|---|---|---|
| Arctic-L v2 | 2,293,220,551 B (weights 2,271,064,456) | 166 s | 56 s | exit 0, 121 / 121, 0 missing, 0 mismatch |
| e5-large-instruct | 1,164,135,840 B (weights 1,119,825,680, fp16 on disk, loaded float32) | 95 s | 64 s | same |

Both models loaded offline after the fetch, in float32.

### Bake-off (24 development cases, the same corpus: 20 answerable, scored for recall; 4 unanswerable, scored only for the gate)
The lexical baseline was re-run and matches S4-D exactly, so the corpus did not change. Reports: `scratch-demo/rag-eval/s4e-{baseline,arctic,e5}.json`. bge-m3 and Qwen come from the S4-D float32 reports.

| Metric | Lexical | bge-m3 | Qwen3-0.6B | Arctic-L v2 | **e5-large-instruct** |
|---|---|---|---|---|---|
| passage recall @5 | 0.75 | 0.775 | 0.75 | 0.80 | 0.80 |
| **passage recall @10** | 0.775 | 0.825 | 0.85 | 0.85 | **0.925** |
| passage recall @20 | 0.90 | 0.925 | 0.925 | 0.925 | 0.925 |
| reciprocal rank @10 | 0.569 | 0.645 | 0.672 | 0.652 | 0.657 |
| document recall @10 | 0.95 | 0.95 | 0.95 | 0.95 | 0.95 |
| false_pass_rate | 0.208 | 0.208 | 0.208 | 0.208 | 0.208 |
| abstention specificity / sensitivity | 1.0 / 0.0 | same | same | same | same |
| citation_exact_match | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 |
| query embed, one model loaded (ms) | none | 67 | 752 | 132 | 168 |

- Cases that differ at recall @10: dev-0014 (only e5 finds it), dev-0018 (bge-m3 0.5, the rest 1.0), dev-0019 (bge-m3 and Qwen 0.5, Arctic and e5 1.0), dev-0020 (Arctic 0.5, the rest 1.0). e5 is never below another model on any case.
- The e5 lead over Qwen: 2 of the 20 scored cases differ, worth 1.5 / 20. The development set is small, so treat the gap as a signal, not a proof.
- Latency is indicative only. Each model was timed alone, 24 queries after a warm-up, with swap 97 % full. The API run, with both models in one process, read 198 ms for e5 and 2,191 ms for Arctic.
- By R2.6 (higher recall @10 wins), **e5-large-instruct leads by 0.075**. Both new indexes stay `evaluating`: nothing was approved or assigned. Activation, and whether Q57 names e5 instead of Qwen, is Ivan's call.

### Checks
| Gate | Result |
|---|---|
| Licences and pinned revisions from the Hugging Face API | met |
| Migrations applied locally, self-checks passed, both in `draft` | met |
| Fetch within weights + 100 MB, offline load | met (22 MB, 44 MB over the weights) |
| e5 longest chunk ≤ 512 tokens | met (304) |
| Build and check, 121 / 121 | met |
| Runner reports for baseline, Arctic, e5 | met |
| Isolated latency per model | met, indicative |
| `uv run --group embed pytest -q`, local stack | 770 passed, 3 skipped (+1: e5 prompt test; the mutant that drops `prompts=` fails it) |
| `pnpm test:rls`, local stack | 67 files, 807 tests passed |
| Fixture teardown | 75 traces deleted; 0 fixture rows; 0 open assignments; `credit_ledger` 1,901 after the bake-off (the RLS suite then added its usual 3 local rows) |
| `ponytail:ponytail-review` | Lean already: net -0 lines |
| Dev and user lenses | dev: no blockers. user: three wording problems, all from before this change (below) |

**11 of 11 gates met** (`GATES-S4E`, G1–G11). Qwen3-Embedding-4B was never a gate: Ivan scoped it out before the gates were written.

Not fixed, from the user lens. All three predate this change:
- The missing-variable message says to export from `supabase status -o env`, which prints `API_URL`, not `SUPABASE_URL`. It also names one missing variable per run.
- `embed --help` lists raw SQLSTATE codes for exits 2 and 5. The README already words them plainly.
- README line 158, "Index ids come from the migrations, not from a command", reads as if it contradicts "copy the id from `indexes list`".

## Cross-check against the RAG infra guide (vault `40 - RAG infra guide`, 4 notes, read 2026-12-11)

Notes read: `01_claude_rag_cookbook`, `02_anthropic_contextual_retrieval`, `03_nirdiamant_rag_techniques`, `04_ragas_context_recall`. Each guide recommendation is compared with what is built, and the gap is named. Applied here means changed in this change. Proposed means it waits for Ivan, because it changes a fixed parameter (R2.6) or a later stage's scope.

### By slice (guide 01 §3, 04 §6.3: "report by slice, not just a global mean")
Passage recall at **k = 5** per stratum, from the runner's `per_stratum` (the runner reports strata at k = 5 only). Case counts in brackets; `multi_section` is 4 cases:

| Stratum (cases) | Lexical | bge-m3 | Qwen3-0.6B | Arctic-L v2 | e5 |
|---|---|---|---|---|---|
| narrative (12) | 0.833 | 0.917 | 0.833 | 0.833 | 0.833 |
| multi_section (4) | 0.50 | **0.375** | 0.50 | 0.75 | 0.75 |
| table_lookup (4) | 0.75 | 0.75 | 0.75 | 0.75 | 0.75 |
| unanswerable (4) | none | none | none | none | none |

- e5's gain over Qwen is in `multi_section`: recall @5 over 4 cases, 0.75 against 0.50. It falls below the lexical baseline on no slice.
- bge-m3 falls below lexical on `multi_section`. Guide 01 §6 asks that a candidate match the baseline on critical slices before release.

### Recommendation against build

| # | Guide recommendation | Build today | Status |
|---|---|---|---|
| 1 | Paired comparison with confidence intervals or bootstrap (02 §10) | The bake-off compared means only | **Applied** to Q57: paired bootstrap, e5 against Qwen [+0.000, +0.200]. **Proposed P1:** the runner writes a paired bootstrap against a named baseline report. R2.6 then needs the interval to exclude 0, or the tie rule applies. This changes R2.6, so it is Ivan's call. |
| 2 | A larger, sliced eval set before trusting a winner (01 §3, 04 §6.3) | 24 development cases, 20 scored for recall | **Applied** as Q57 condition 1 (Stage 6 frozen set, 200 or more cases). The slice list in the guides adds exact-ID lookup, conflicting versions, role-restricted and multilingual cases. Today's strata are narrative, multi_section, table_lookup and unanswerable. **Proposed P2:** add the guide's slices to the Stage 6 frozen set. |
| 3 | Recall at k = 1, 3, 5, 10, 20, to tell "missing" from "ranked too low" (04 §6.4) | k = 5, 10, 20 | **Proposed P3:** add k = 1 and 3 to the runner. This matters for the Stage 7 reranker decision. |
| 4 | p50 / p95 latency by stage (04 §7) | Traces store `latency_by_stage`; bake-offs report means | **Applied** as Q57 condition 2 (p50 / p95 on a host without swap). **Proposed P4:** the runner or a query script reports p50 / p95 from traces. |
| 5 | Context precision, and the duplicate or superseded-source rate (01 §6, 04 §7) | Not measured. Superseded sources are blocked by the gate (`SUPERSEDED_ONLY`), not scored | **Proposed P5:** Stage 6 metric set. |
| 6 | Check the embedded text fits the model's input limit (02 §6) | Checked by hand for e5: 304 tokens, limit 512 | **Proposed P6:** a standing bake-off gate. For every candidate, longest `text_for_embedding` in tokens ≤ the model's `max_seq_length`. |
| 7 | Weighted rank fusion, weights fitted to the corpus (02 §7: 80 / 20 default) | Unweighted RRF, k = 60, 100 per leg (R2.6 fixed) | **Proposed P7:** a fusion-weight sweep in Stage 7, on the same set. Not changed now; R2.6 fixes it. |
| 8 | Hybrid lexical + vector (02, 03 #21) | Postgres FTS (`ts_rank_cd`, not BM25) + vector | Aligned. BM25 against `ts_rank_cd` is not measured; only if Stage 6 shows exact-ID misses. |
| 9 | Contextual chunk headers (02 §3, 03 #10) | Deterministic header: body, title, version, effective date, heading chain (R1-a) | Aligned. LLM-written context stays "not now" (D1); re-open only on Stage 6 evidence. |
| 10 | Permissions before retrieval; leakage tested separately (01 §6, 04 §5) | `security invoker` search functions under RLS; grant guards; `test:rls` | Aligned. Leakage is tested, not scored as a rate. |
| 11 | Rerank only after broad retrieval (01 §5, 02 §8, 03 #23) | Stage 7: local reranker over the top 100, keeping 5 | Aligned. |
| 12 | Retrieve small, read large: parent or neighbour expansion (03 #11, #15) | Parent chunks are stored; `/retrieve` returns child text only | Not in scope for B9 retrieval: no generation step reads context yet. Note for the answer stage. |
| 13 | Summary indexing, RAPTOR (01 §4, 03 #16) | C2 summary tree, deferred with a trigger | Aligned. |
| 14 | Retrieval and answer evaluated separately (01 §3) | Retrieval and gate only; no answer generation in B9 | Aligned for now. |
| 15 | NirDiamant licence is non-commercial (03) | No code from that repository in Eventar (grep: 0 hits) | Aligned. Keep it to concepts only. |

The proposals change no code here. Each needs Ivan's go and a stage card.

## Ivan's six review items (2026-12-11)

Asked by Ivan on 2026-12-11 after the extra-candidate run. Nothing is committed. All numbers below come from a full re-run of the 5 pipelines on the local stack (reports `scratch-demo/rag-eval/s4f-{baseline,bge,qwen,arctic,e5}.json`), with one API process per model.

### 1. Number corrections
- The scored sample is **20 cases**: the 24 development cases minus the 4 `unanswerable` ones, which are scored only for the gate (false pass, abstention). Every recall figure has 20 as its denominator.
- **11 of 11** extra-candidate gates are met (section "Checks"). Qwen3-Embedding-4B was never a gate.
- The `multi_section` figure (e5 and Arctic 0.75 against Qwen 0.50) is **passage recall at k = 5 over that stratum's 4 cases**, not recall at k = 10.

### 2. P6: `embed build` refuses a chunk the model would cut
- Before any insert, `build` counts every chunk to embed with the model's own tokenizer. The count covers the whole `text_for_embedding` (context header and section path included), the tokenizer's special tokens, and any default prompt the model prepends to documents (none of the 5 registered models has one today). Any chunk over the model's `max_seq_length` stops the build: exit 1, `invalid input: N chunk(s) longer than <index> reads, nothing embedded: <chunk id> (<tokens> of <limit> tokens), ...`, up to 5 ids. Nothing is inserted.
- Code: `LocalEmbedder.over_limit` (`embedders/local.py`), a no-limit `MockEmbedder.over_limit`, the call in `worker/embed.py` `cmd_build`, and a README line.
- Tests (`tests/test_embedders.py`), with the real pinned tokenizers loaded, not a fake: a 513-token chunk is refused by e5 (`[(1, 513, 512)]`) and passes bge-m3 (limit 8,192); a 512-token chunk passes both. A build-level test: exit 1, the chunk id and `513 of 512 tokens` in the message, 0 rows inserted.
- Mutants, each killed by a failing test: the check removed; `>` changed to `>=` (off by one at the limit).
- Today's corpus: the longest chunk is 304 e5 tokens, so all 5 indexes still build.

### 3. The e5 variant
Confirmed from the model card and configs at the pinned revision `274baa43b0e13e37fafa6428dbc7938e62e5c439`:

| Question | Answer | Source |
|---|---|---|
| Exact variant | `intfloat/multilingual-e5-large-instruct`: the instruction-tuned large model, not `multilingual-e5-large` or `-base`/`-small`. 24 layers, 1024 dimensions, `XLMRobertaModel`, vocabulary 250,002. | card ("24 layers and the embedding size is 1024"); `config.json` |
| Maximum input | **512 tokens**, special tokens included. Longer input is cut. | card, Limitations; `sentence_xlm-roberta_config.json` `max_seq_length: 512`; `max_position_embeddings: 514` |
| Multilingual | **Yes.** Initialised from `xlm-roberta-large`; the card lists 94 language tags, `zh` included, and says it "supports 100 languages from xlm-roberta" with weaker results on low-resource languages. | card, "Supported Languages" |
| Licence | MIT | card metadata |

Not confirmed: Traditional Chinese quality. The card tags `zh` without a script, and today's corpus is 121 English child chunks, so the bake-off says nothing about Chinese.

### 4. P3: recall at k = 1, 3 and the Stage 7 pool, with counts
- The evaluation response now returns the whole fused pool (`fusion.KEEP` = 100, the Stage 7 reranker's input) instead of 20. Production stays at 5.
- The runner scores k = 1, 3, 5, 10, 20 and 100. Metrics without k (citation match, source location, false pass, abstention) still read the top 20, so their meaning is unchanged; a test pins that.
- Every metric in the report now has its `[count, denominator]` under `counts` (and `per_stratum_counts`).
- **Scoring rule for a case with more than one expected passage.** Each answerable case scores found passages divided by expected passages within the top k: a case with 2 passages and 1 found scores 0.5. Recall is the mean of those case scores over the 20 answerable cases, so a count can end in .5. A passage counts as found when a returned chunk from the same source contains its quote (whitespace normalised).
- Re-run check: every value at k = 5, 10 and 20, the false pass rate, citation match and the per-stratum numbers are identical to the earlier reports for lexical, bge-m3, Arctic and e5. **Qwen differs in one place:** dev-0019's first hit moved from rank 10 to rank 9, so its rr@10 went 0.6717 to 0.6722. No recall value changed. Likely cause, not proven: a near-tie in RRF from Qwen's CPU float32 output varying between runs.

Passage recall, count of 20 answerable cases:

| k | Lexical | bge-m3 | Qwen 0.6B | Arctic-L v2 | e5-large-instruct |
|---|---|---|---|---|---|
| 1 | 8.5 / 20 | 9.5 / 20 | 10 / 20 | 9.5 / 20 | 9.5 / 20 |
| 3 | 12.5 / 20 | 13.5 / 20 | 14.5 / 20 | 15 / 20 | 14.5 / 20 |
| 5 | 15 / 20 | 15.5 / 20 | 15 / 20 | 16 / 20 | 16 / 20 |
| 10 | 15.5 / 20 | 16.5 / 20 | 17 / 20 | 17 / 20 | **18.5 / 20** |
| 20 | 18 / 20 | 18.5 / 20 | 18.5 / 20 | 18.5 / 20 | 18.5 / 20 |
| 100 | 18.5 / 20 | 18.5 / 20 | 18.5 / 20 | 18.5 / 20 | 18.5 / 20 |

Other rates, the same for all 5: false pass 5 / 24; citation match 480 / 480 (top 20 of 24 cases); document recall at 10 is 19 / 20; abstention sensitivity 0 / 4 (the uncalibrated gate passes every unanswerable case); abstention specificity 20 / 20.

- **The ceiling is 18.5 / 20 for every pipeline, even at k = 100.** Two passages are in no child chunk, so no retriever can return them: dev-0012 (its DOCX source is not ingested until Stage 5) and one of dev-0017's two passages (the parser took the clause for a heading, so it sits only in the section path and the parent). This is an ingest and parse finding, not a retrieval one. It is not fixed here; see the second five items, items 2 and 4.
- At k = 100 every embedding adds nothing over lexical. The gain is ranking inside the pool, which is what Stage 7's reranker targets.

### 5. What drives the e5 advantage (dev-0014 and dev-0019)
The e5 lead over Qwen at k = 10 is 1.5 cases: 1.0 from dev-0014 and 0.5 from dev-0019. Ranks below are positions in the fused candidate list, before the gate. The `multi_section` gain at k = 5 (3 / 4 against 2 / 4) is dev-0019 alone; dev-0017, dev-0018 and dev-0020 score the same for e5 and Qwen.

**dev-0019** (`multi_section`): "How do HKCP and MCHK credit a doctor who speaks at an accredited activity?"

| Passage | Lexical | bge-m3 | Qwen | Arctic | e5 |
|---|---|---|---|---|---|
| HKCP Guidelines: the per-presentation cap for speakers | 10 | 9 (vector 16) | 9 (vector 20) | 2 (vector 6) | 5 (vector 8) |
| MCHK: the per-hour rates for active and passive CME | 14 | 19 (vector 31) | 12 (vector 16) | 5 (vector 8) | **3 (vector 2)** |

Driver: a paraphrase. The MCHK passage never says "speaker"; it says "active". e5 puts it at vector rank 2, Arctic at 8, Qwen at 16 and bge-m3 at 31. The second passage then lifts the case from 0.5 to 1.0. One query, so this is a signal about paraphrase matching, not a measured property.

**dev-0014** (`table_lookup`, not `multi_section`): "What is the most HKCP accredits for a single certificate course?"

| Passage | Lexical | bge-m3 | Qwen | Arctic | e5 |
|---|---|---|---|---|---|
| HKCP Operational: the per-course points cap | 15 | 17 (vector 19) | 17 (vector 24) | 17 (vector 22) | **8 (vector 8)** |

Driver: a damaged chunk that e5 tolerates better. The passage is a **table row flattened into prose** by the PDF parser ("A4 Certificate course Passive Approved for … 10 Points per course"), with no table header. It sits in a chunk that starts with items 6 and 7 of another list, and the chunk's context header names the wrong section ("6. Speakers delivering lectures related to"). e5 still ranks it 8th by vector; the other three models rank it 19th to 24th. A cleaner table chunk (item 6) may close this gap for every model. So **this half of e5's lead may not survive Stage 5.**

### 6. Table handling for e5, before Stage 5: a proposal, not decided

**Facts.**
- Today there are **0 table chunks**. `is_table` is false on all 175 chunks (121 child chunks, which are embedded and searched, and 54 parent chunks); the PDF parser does not detect tables and flattens rows into text (dev-0014 above).
- The plan (`docs/plans/2026-08-29-rag-execution-plan.md`, line 722): a table is one chunk, caption and header row included, **exempt from the 512 limit**; a table over 2,000 tokens is cut between rows, header repeated, with a `table_split` warning. Excel: one chunk per row as `column: value` pairs.
- Those limits count **chunker tokens** (a word regex), not model tokens. Measured on the 121 child chunks: one chunker token is **1.27 XLM-R tokens (median), 1.57 at most**. The context header and section path add **40 to 66** XLM-R tokens. e5 and bge-m3 tokenise the same way.
- So e5's 512 holds a child of about **280 chunker tokens in the worst case** ((512 − 2 − 66) / 1.57), and about 350 at the median. **This is not only a table problem:** a narrative child at the chunker's own 512 limit would be about 650 to 870 e5 tokens. Today's longest child is 212 chunker tokens, so nothing trips yet. P6 now stops the build when it does.
- A 2,000-token table would be about 2,500 to 3,200 e5 tokens: e5 would read the first fifth.

**Options.**

| Option | What it means | Cost |
|---|---|---|
| A. Exclude tables from e5 indexes | e5 embeds only non-table chunks; tables come back through the word search only. | Table questions lose the vector leg. That is the stratum where e5 won its clearest case (dev-0014). Needs an index-level filter in build and `check`, and a per-index coverage number in every report, or the hole is silent. Narrative chunks over 280 tokens are still unsolved. |
| B. Split by model tokens, for every index (**recommended**) | The chunker counts with the strictest tokenizer of any index in use (today XLM-R, limit 512 minus header). It cuts narrative children and tables to fit, tables between rows with the header row repeated, `table_split` recorded. One chunk set serves every index. | Plan change to line 722 (Ivan's ruling). A new `chunk_version` means rebuilding all 4 indexes: about 1 minute each today. A question that needs two row groups needs both in the top k; Stage 7's reranker helps there. Smaller chunks may also help lexical precision and citations. Unmeasured. |
| C. Drop e5 | Keep bge-m3 (8,192 tokens) or Qwen (32,768) and the current limits. | Gives up a directional lead of 1.5 / 20 at k = 10 over Qwen, half of which (dev-0014) may vanish once tables are clean anyway. bge-m3 is the fastest measured (67 ms per query). |

**Recommendation: B, then decide the model on evidence.** B is the only option that keeps one chunk set, keeps tables in the vector leg, and fixes the narrative-child gap too. P6 stays as the backstop. The e5 against bge-m3 or Qwen choice should then be re-run after Stage 5 on real table chunks, with `table_lookup` reported as its own stratum. A token limit alone does not decide it.

### Not confirmed
- Traditional Chinese quality for e5: the card tags `zh` without a script, and the corpus is English only (item 3).
- Why Qwen's dev-0019 rank moved from 10 to 9 between runs: CPU float noise breaking an RRF near-tie is likely, not proven (item 4).
- Why dev-0012's passage is in no chunk: answered in the second five items, item 2 (the DOCX is not ingested until Stage 5; the earlier guess was wrong).
- Whether e5 keeps its dev-0014 advantage once tables are real table chunks (items 5 and 6).
- Whether option B's smaller chunks help lexical precision or citations: unmeasured (item 6).
- Latency: still the swap-bound numbers of the earlier run; nothing was re-timed in this round.

### Review fixes in this round
- Dev lens: with evaluation returning 100 rows, the gate checked all 100, so evaluation could fail a case that production passes. **Fixed:** the pass or fail decision now reads the first 5 rows in every mode, as production does. A deeper row that fails a check alone is left out of the results. Test plus mutant (gate over all rows) killed.
- Dev lens: a model with no usable `max_seq_length` would crash or pass the check silently. **Fixed:** exit 7, embedder unavailable.
- Dev lens: `Rate.count` read like a denominator. Renamed `numerator`.
- User lens: a refused build left a `draft` index in `building`. **Fixed:** the check now runs before any status change, and the message names the next step (re-chunk smaller, or use a model that reads longer input). Test asserts no status move.
- User lens: README now names the denominator of every metric; this hand-back's status line, Q57 evidence (counts, where the gain sits, the dev-0014 caveat) and the plan file name are corrected.

### Checks for this round

| Check | Result |
|---|---|
| pytest, `services/rag_api`, `--group embed` with the local stack env | 775 passed, 3 skipped (the earlier 770 plus 5 new tests; the 3 skips need `pypdfium2`). Without the env the DB tests skip: 750 passed, 10 skipped. |
| P6 mutants (check removed; `>` to `>=`) | both killed |
| P3 mutant (false pass reading past the top 20) | killed |
| 5-pipeline re-run | 5 of 5 exit 0; values identical to the earlier reports except the Qwen rr@10 shift named in item 4 |
| 5-pipeline re-run after the review fixes (gate depth) | 5 of 5 exit 0; every value identical to the run before, Qwen's 0.6722 included; 0 gate fails in 120 cases |
| Fixture teardown (each run) | 125 traces deleted (5 × 24 cases + 5 warm-ups); auth user, public user, staff, organisation: 0 left; open assignments 0 |
| `test:rls` | not re-run: no SQL, migration or seed changed in this round |

## Ivan's second five items (2026-12-11)

Asked by Ivan after the six review items, in this order. Nothing is committed.

### 1. Prefix audit: no difference from the model cards, so no bake-off rerun is needed
Method: each model was loaded through `LocalEmbedder`, as the API and `embed build` load it. A hook on the model's `preprocess` decoded the exact token ids it received for the query `Q-TEXT` and the document `D-TEXT`. The cards were read at the pinned revisions.

| Model | Query: final model input | Document: final model input | Card says |
|---|---|---|---|
| bge-m3 `5617a9f6` | `<s> Q-TEXT</s>` | `<s> D-TEXT</s>` | "no longer requires adding instructions to the queries"; documents plain |
| Qwen3-Embedding-0.6B `97b0c614` | `Instruct: Given a web search query, retrieve relevant passages that answer the query\nQuery:Q-TEXT<\|endoftext\|>` | `D-TEXT<\|endoftext\|>` | `f'Instruct: {task_description}\nQuery:{query}'` (no space after `Query:`); "No need to add instruction for retrieval documents" |
| Arctic-L v2 `ac6544c8` | `<s> query: Q-TEXT</s>` | `<s> D-TEXT</s>` | `query_prefix = 'query: '`; documents plain |
| e5-large-instruct `274baa43` | `<s> Instruct: Given a web search query, retrieve relevant passages that answer the query Query: Q-TEXT</s>` | `<s> D-TEXT</s>` | `f'Instruct: {task_description}\nQuery: {query}'` (a space after `Query:`); "No need to add instruction for retrieval documents" |

- **Task description used in the bake-off** (Qwen and e5): `Given a web search query, retrieve relevant passages that answer the query`. It is the cards' own example wording, not written for CPD rules. Qwen's card says a task-specific instruction "typically yields an improvement of 1% to 5%". That is a possible later lever, not a defect.
- e5's input shows a space where the prompt has `\n`. XLM-R's tokenizer turns the newline into whitespace. The card's own code uses the same tokenizer, so the model sees what the card intends.
- Pooling matches the cards: bge-m3 and Arctic use CLS, Qwen the last token, and e5 the mean over all tokens with the instruction included.
- Unit test `test_final_query_and_document_strings_match_the_model_cards` asserts the exact query prefix of every registered model, 5 since Harrier (prompt plus text) and that none adds a document prompt. It reads the pinned `config_sentence_transformers.json` from the local model cache and **skips when the cache is empty**, as in a fresh checkout. It checks the prefix string, not the decoded model input; the decoded inputs in the table come from the one-off hook run. A one-space change to Qwen's expected prefix fails it.

### 2. Where dev-0012 and dev-0017 lose their passages

| Case | Raw source | Parser output | Chunks | Lost at |
|---|---|---|---|---|
| dev-0012 | Present: in a table cell of `HKCP_CME_Application_Form.docx`, read with stdlib zip and XML | none | none | **Ingest.** `evaluation/tools/ingest_corpus.py` skips every DOCX until Stage 5 and prints `skipped (DOCX until Stage 5)`. The file has no `documents` row. |
| dev-0017, passage 1 (HKCP Guidelines clause 6.1, the minimum Points per Cycle) | Present in pypdf's page 5 text, wrapped after "three-year" | Element 51 is a **heading**: the first line of clause 6.1. Element 52, a paragraph: its last word | The parent holds both lines. The child's `text` starts at `Cycle.`; the clause sits only in its section path and embedding header. | **Parser heading rule.** A numbered clause that wraps has a first line with no end punctuation, so it passes the heading test. Evidence matching and citations read the child's `text`, so the passage is never counted as found. |

- My earlier guess for dev-0012 ("a PDF line-join issue") was wrong; corrected here.
- `evaluation.tools.load_cases` already prints both as `unresolved` (`source not indexed`, `quote in no child chunk`). The runner still scores them as misses for every pipeline. That is why the ceiling is 18.5 / 20 at every k.
- The same heading rule hits a second clause, clause 5.6 (examiner duties, first line), and more content (item 4).

### 3. Model tokens per embedded chunk
Child chunks only, because only children are embedded. Counted with each model's own tokenizer over `text_for_embedding` (context header and section path included) plus special tokens. The document prefix is empty for all 4 models (item 1). Percentiles are nearest-rank.

| Tokenizer | Chunk type | n | p50 | p90 | p95 | max | Model limit |
|---|---|---|---|---|---|---|---|
| XLM-R (bge-m3, Arctic-L v2, e5: identical counts) | narrative | 121 | 141 | 206 | 224 | 304 | 8,192 / 8,192 / **512** |
| Qwen3 | narrative | 121 | 136 | 193 | 213 | 283 | 32,768 |
| any | table | **0** | — | — | — | — | — |

Max 304 is under every model's limit, e5's 512 included: no chunk is cut for any model today. There are no table chunks to measure. Table rows that the PDF parser flattened into prose (dev-0014's row, for example) are counted as narrative.

### 4. Ingest coverage check
**What it does not do.** It fails the **ingest job**, the step that builds a version's chunks; it is not a CI test over the corpus, which would fail today (below). And it would **not** have caught dev-0017: the manifest excuses a heading whenever its text is in a section path, which is how dev-0017's clause is stored. In the 4 corpus PDFs it excuses 54 of 336 elements. That manifest is generated by code; nobody has reviewed the 54. The heading-rule fix closes dev-0017; this check closes headings with no body and lost cells.

- New `coverage(elements, chunks)` in `chunkers/hierarchical.py`. Every non-whitespace character of every parsed element must lie inside a **child** chunk, because children are what is embedded, searched and cited. The check ignores element type, so a table element's cells meet the same rule.
- The skipped-block manifest has one reason code: `heading_in_section_path`. It covers a heading whose exact text appears in some child's section path. Any other uncovered element fails the ingest job: `QC_COVERAGE_GAP`, detail `QcFailure: N element(s) in no chunk, first ordinal K, parse run <id>`. The failed run keeps every gap ordinal and the manifest in `quality_results` (`coverage_gaps`, `skipped_blocks`). No source text is recorded. The version is not activated.
- The manifest is stored with the approved run in `parse_runs.quality_results.skipped_blocks`. README has the new error-code row.
- Tests:
  - A full document passes, with its heading listed and a reason.
  - A table element whose last cell (`10`) is not covered fails.
  - The back-to-back heading pattern fails.
  - An ingest-level `QC_COVERAGE_GAP` test.
  - The happy path stores the manifest.
  - Two mutants are killed: excusing every heading, and counting parent chunks as cover.
- **Backtest on the 4 corpus PDFs (parse, chunk and coverage, no database writes): 2 of 4 now fail.**

| PDF | Elements | Headings excused | Gaps |
|---|---|---|---|
| HKAM Guidelines | 137 | 25 | 0 |
| MCHK Credit Point System | 15 | 3 | 0 |
| HKCP Operational guidelines | 106 | 11 | **5**: table cells on page 8 (`25 Points`, `30 Points`, `45 Points`, ...) parsed as headings, in no chunk |
| HKCP Guidelines on CME/CPD | 78 | 15 | **7**: the whole `8 Exclusions` list (items 8.1 to 8.10) parsed as back-to-back headings with no body, so no chunk holds it |

These are real losses that the old checks passed silently. A question on whether research earns HKCP points cannot be answered from evidence today, and the page 8 table's points values are lost (what each value caps was not checked against the source). **Consequence: re-ingesting these 2 files now fails** until the parser's heading rule is fixed. Data already ingested is unchanged. The fix is a parser change (new parser policy version, re-ingest, rebuild 4 indexes), so it needs your ruling; it is not made here.

### 5. Frozen set design: a proposal, not built

**Item anchor.** Each expected passage carries three anchors, all independent of the parser and chunker:
1. `source_sha256`: the file's hash. A new file is a new source, never a silent swap.
2. `quote`: exact text from the source, one clause or table row, 20 to 400 characters (today's schema limits). Matching normalises whitespace only.
3. `locator`: page, clause number when there is one (for example `6.1`), and the nearest heading text. It is used only to choose between two places that hold the same quote, and to help a reviewer find the place.

**Resolution at evaluation time.** For each item, in the parse that is active when the run starts:
- Find the quote in the canonical text of that source's active parse. Use the locator only if the quote occurs more than once.
- Map the quote's character range onto the active child chunks' ranges.
- Flag, never drop. An item whose quote no longer matches gets `quote_stale`. One whose source has no active parse gets `source_not_indexed`. One whose quote is in no child chunk gets `quote_in_no_child` (dev-0017 today). One whose source's active document has a different hash from the item's `source_sha256` gets `source_changed`, and the quote is not searched in the new file. The report lists every flagged item with its reason and shows them outside the recall denominator, as `scored n / flagged m`. That way a parser bug shows as a flag count, not as a retrieval miss.

**Found threshold.** A returned chunk counts as finding a passage when **both** hold: it holds at least 80 % of the quote's non-whitespace characters, measured on canonical character ranges; and it holds the item's `key_value` whole. `key_value` is a short span the author marks inside the quote: the number with its unit, or the deciding words, for example `90 Points`. Today's rule is 100 % containment. The 80 % share lets a quote cut by a chunk boundary still count. The `key_value` rule stops that counting when the cut removes the value itself, which often sits at the end of a clause. Overlaps above 0 % that fail either test are reported as `partial`, never as found. The 80 % figure is unverified: run both rules side by side on the development set before adopting it.

**Duplicate answers** (one answer stated in several places, so several passages are correct). Find them **without the candidate models**:
- Normalised exact-substring search of each quote's key value (number plus unit, clause wording) over every chunk of the corpus.
- Postgres full-text search (`ts_rank_cd`, the existing lexical leg) for near-duplicates.

A reviewer accepts each hit as an alternate passage or rejects it, and the decision is stored on the item. Using any candidate embedding model would bias the set towards that model.

**Freeze rules.**
- 200 or more cases (Q57 condition 1). Each stratum has a floor, proposed at 20: narrative, table_lookup, multi_section, unanswerable, exact_value, superseded, zh_hant.
- The case files are hashed at freeze, and the hash is recorded in every report.
- A frozen item is never edited; a correction is a new dataset version.
- The frozen set is never used to tune anything. The development set is for that.
- Ivan approves the final set (R2.8).
- Needed cases from parser findings: `B9-ISSUES.md` §3 (added 2026-12-11).

### Checks and review fixes for this round
| Check | Result |
|---|---|
| pytest, `--group embed`, local stack env | 784 passed, 3 skipped (775 before this round, plus 9 new tests; the skips need `pypdfium2`) |
| Mutants | 4, all killed: Qwen prefix off by one space; every heading excused; parent chunks counted as cover; heading excused by bare text |
| Corpus backtest of the coverage check | 4 PDFs: 54 of 336 elements excused, 12 gaps in 2 files (table above) |
| ponytail-review | lean already, net -0 |
| `test:rls`, bake-off | not re-run: no SQL changed, and no retrieval or embedding code changed |

- Dev lens: a repeated heading text (for example two "Notes") could excuse a heading with no body, so the manifest could lie. **Fixed:** a heading is excused only when its own full path starts some child's section path. New test; the bare-text rule fails it.
- Dev lens: the prefix test's comment said constructor prompts replace stored ones; sentence-transformers merges them per key. Comment and test logic corrected (same result for all 4 models). The test now skips, not errors, without `huggingface_hub`.
- User lens: a failed coverage run is rejected and its elements are deleted by the existing cleanup, so the operator had nothing to read. **Fixed:** the run keeps `coverage_gaps` and `skipped_blocks` in `quality_results`, the detail names the run, and the README gives a one-line local parse to read the elements.
- User lens: item 4 now opens with what the check does not do (it fails ingest, not a CI test; it would not have caught dev-0017; 54 excusals unreviewed). Item 5 adds `key_value` to the found rule and a `source_changed` flag. Item 3 states that no chunk is cut today.

### Not confirmed in this round
- Whether an instruction written for CPD would help Qwen or e5. Not measured; it would be a new bake-off arm.
- How many more clause-headings exist. A search for headings containing is, are, must, should, may, will, can or shall found 2 (clause 6.1 (first line) and clause 5.6 (examiner duties, first line)), apart from the 12 coverage gaps. The coverage check catches every heading with no body, but not a clause-heading that sits in a section path. dev-0017's clause is one of those: it is excused by the manifest, because its text is carried in the path. **So this check alone would not have caught dev-0017.** The heading-rule fix is what closes it.
- The 80 % threshold is a proposal. It has not been run against the development set.

## Extra candidates: Harrier-OSS-v1 0.6B added, EmbeddingGemma dropped (2026-12-11)

Asked by Ivan after the second five items: "try also, microsoft/harrier-oss-v1-0.6b, google/embeddinggemma-300m". He later said to leave EmbeddingGemma. Nothing is committed.

**EmbeddingGemma 300M was not run.** At revision `57c266a7` the repo is gated: the Gemma licence has to be accepted on Hugging Face, and this machine has no Hugging Face token. It also returns 768-dimension vectors, but every index table and the embedder check are fixed at 1024. Nothing was registered for it.

**Harrier-OSS-v1 0.6B**, index `0b6e0005` (`harrier-oss-v1-0.6b@f9b9dc8d`):
- Model: `microsoft/harrier-oss-v1-0.6b` at `f9b9dc8d367d443f2479d27aa5d8d2850c0774ee`. MIT licence, not gated. Qwen3 architecture, 28 layers, 1,024 dimensions, last-token pooling, 32,768-token limit. Its card carries 93 language tags, Chinese included.
- **Prompt, checked against the card:**
  - Query input as the model receives it: `Instruct: Given a web search query, retrieve relevant passages that answer the query\nQuery: Q-TEXT<|endoftext|>`.
  - Document input: `D-TEXT<|endoftext|>`, with no document prompt.
  - This matches the card: `f'Instruct: {task_description}\nQuery: {query}'` and "no need to add instruction to the document side".
  - The prompt is the one in the model's own config, `web_search_query`, so no override is needed.
  - The prefix test now covers 5 models.
- Float32 on CPU. Fetch: 1.21 GB in 121 s. Build: 121 of 121 chunks in 39 s. `embed check`: present 121, missing 0, hash_mismatch 0. Status `evaluating`.
- Longest chunk: 283 tokens with the Qwen3 tokenizer (item 3 above), against a 32,768-token limit.

**Bake-off, 6 pipelines**: same 24 development cases, 20 scored for recall, one API process per model. 0 gate failures, every run exit 0. The other 5 reports have counts identical to the previous run.

Passage recall, found passages over expected passages per case, summed over the 20 answerable cases:

| Pipeline | k=1 | k=3 | k=5 | k=10 | k=20 | k=100 | rr@10 | Query embed, mean of 24 (ms) |
|---|---|---|---|---|---|---|---|---|
| Lexical | 8.5 | 12.5 | 15 | 15.5 | 18 | 18.5 | 11.38 / 20 | 0 |
| bge-m3 | 9.5 | 13.5 | 15.5 | 16.5 | 18.5 | 18.5 | 12.89 / 20 | 106 |
| Qwen3-Embedding-0.6B | 10 | 14.5 | 15 | 17 | 18.5 | 18.5 | 13.44 / 20 | 176 |
| Arctic-L v2 | 9.5 | 15 | 16 | 17 | 18.5 | 18.5 | 13.03 / 20 | 67 |
| e5-large-instruct | 9.5 | 14.5 | 16 | **18.5** | 18.5 | 18.5 | 13.13 / 20 | 163 |
| **Harrier 0.6B** | **11** | 15 | 15.5 | 17 | 18.5 | 18.5 | **14.08 / 20** | 259 |

Other rates are the same for Harrier as for every other pipeline: false pass 5 / 24, citation 480 / 480, abstention sensitivity 0 / 4, specificity 20 / 20. Document recall @10 is 19 / 20.

**Paired, case by case:**
- **Harrier vs e5 at k = 10:** 2 cases differ, both e5: dev-0014 (+1.0) and dev-0019 (+0.5). Harrier is 1.5 / 20 behind. Sign test p = 0.5. Harrier's per-case results at k = 10 are identical to Qwen's.
- **Harrier vs e5 at k = 1:** 4 cases differ. Source: each passage's fused rank in this run's `retrieval_traces` (the report keeps per-case recall at k = 10 only); the per-pipeline totals equal the report's k = 1 counts.
  - Harrier is better on dev-0005 (+1), dev-0008 (+1) and dev-0020 (+0.5).
  - e5 is better on dev-0007 (+1).
  - Net: Harrier +1.5 / 20. Sign test 3 against 1, p = 0.625.
- **Harrier vs Qwen3-Embedding-0.6B**, the same size and architecture: the per-case results are identical at k = 10. At k = 1 only dev-0008 differs (Harrier +1).
- Harrier has the highest k = 1 count on this set, 11 / 20, one case ahead of Qwen (dev-0008), and the highest rr@10 sum, 14.08 / 20 against Qwen's 13.44 / 20.
- On 20 cases this is **directional**: neither lead is separated by a paired test.

**Effect on Q57** (as written before Ivan's rulings; superseded by Ivan's second ruling: no default is selected): none. e5 keeps the lead at k = 10, which is the measure Q57 uses. Harrier's lead at k = 1 is new. It matters only if the answer step reads few chunks. Stage 7 settles that number. Harrier stays `evaluating`. The Q57 evidence table gains its row below.

Latency: the means come from `retrieval_traces` for this run, with one model loaded per process. Swap was not measured during the run, so the latency is an ordering, as in Q57.

### Checks for this round
| Check | Result |
|---|---|
| pytest, `--group embed`, local stack env | 785 passed, 3 skipped (784 plus the Harrier prefix case) |
| Migration `20261212030000_rag_emb_0b6e0005_harrier_oss_v1_0_6b.sql` | applied locally with `supabase migration up --local`; its grant self-check passed |
| `pnpm test:rls`, local stack | 810 passed, 67 files (covers the new `emb_0b6e0005` in both RAG grant lists) |
| Teardown | 150 traces, the organisation and the user deleted. Auth user, public user and organisation counts 0. Open assignments 0. |
| ponytail-review | lean already, net -0 |
| Dev lens | no defect. Executed: migration differs from e5's only in the swapped values; grants on `emb_0b6e0005` equal `emb_0b6e0004` cell for cell; one text embedded alone and in a batch gives cosine 1.0000002, so padding does not change Harrier's vector. Fixed: `docs/db/SCHEMA_SUMMARY.md` regenerated, it was missing the Arctic, e5 and Harrier tables. Noted, not changed: Harrier reads 32,768 tokens, so the P6 check will not trip for it |
| User lens | every figure matches the reports. Fixed: Q57 latency cell marked not comparable, status line names this round, Harrier added to Q57 fallbacks, two stale "4 models" lines, source of the k = 1 pairs named |

## Ivan's review of the Harrier round (2026-12-11)

*Superseded by Ivan's second ruling: no default is selected, and the Qwen assignment is closed.*

Ivan's ruling: the Harrier addition is accepted as evidence. Qwen3-Embedding-0.6B is the working default; e5 and Harrier stay `evaluating`. Nothing is final. No further candidates are added before the 200-case frozen set exists. Nothing is committed.

### A1. Headline
Reworded at the top of this document. Harrier has the highest k = 1 count (11 / 20, one case ahead of Qwen, on dev-0008) and the highest rr@10 sum (14.08 / 20). Both leads are directional only. "Best first result" in the Harrier section is replaced by the same wording.

### A2. Task string: identical for Harrier, Qwen and e5, so no rerun
Exact prefix each model receives before the query text, from the decoded model input (the hook run in the second five items and the Harrier section):

| Model | Prefix | Source |
|---|---|---|
| Harrier 0.6B | `Instruct: Given a web search query, retrieve relevant passages that answer the query\nQuery: ` | the model's own config, prompt `web_search_query` |
| e5-large-instruct | `Instruct: Given a web search query, retrieve relevant passages that answer the query\nQuery: ` | `PROMPTS` in `embedders/__init__.py`, from the model card |
| Qwen3-Embedding-0.6B | `Instruct: Given a web search query, retrieve relevant passages that answer the query\nQuery:` | the model's own config, prompt `query` |

- The task description is the same in all three: `Given a web search query, retrieve relevant passages that answer the query`.
- Harrier and e5 are identical byte for byte.
- Qwen differs only by the missing space after `Query:`, which is what Qwen's own card specifies.
- Because the task string already matches, the generic-string rerun was not needed.

### A3. Harrier at every k, and the cases that drive the differences
Passage recall, found over expected passages per case, summed over 20 answerable cases:

| Pipeline | k=1 | k=3 | k=5 | k=10 | k=20 | k=100 |
|---|---|---|---|---|---|---|
| Harrier 0.6B | 11 | 15 | 15.5 | 17 | 18.5 | 18.5 |
| Qwen3-Embedding-0.6B | 10 | 14.5 | 15 | 17 | 18.5 | 18.5 |
| e5-large-instruct | 9.5 | 14.5 | 16 | 18.5 | 18.5 | 18.5 |

The table below gives the rank of each expected passage in the fused list, with the vector rank in brackets. Ranks come from this run's `retrieval_traces`. The report keeps per-case values at k = 10 only. The per-pipeline totals rebuilt from these ranks equal the report's k = 1 counts.

| Case | Harrier | Qwen | e5 | Drives |
|---|---|---|---|---|
| dev-0008 | 1 (1) | 2 (2) | 2 (2) | k = 1 vs Qwen and e5; rr@10 +0.5 vs both |
| dev-0005 | 1 (2) | 1 (1) | 7 (20) | k = 1 vs e5; rr@10 +0.857 vs e5 |
| dev-0020, passage 2 | 1 (2) | 1 (3) | 2 (3) | k = 1 vs e5 (+0.5); rr@10 +0.5 vs e5 |
| dev-0007 | 2 (3) | 2 (4) | 1 (1) | k = 1 for e5; rr@10 −0.5 vs e5 |
| dev-0019, first passage found | 4 (2) | 9 (20) | 3 (2) | rr@10 +0.139 vs Qwen, −0.083 vs e5 |
| dev-0014 | 14 (19) | 17 (24) | 8 (8) | rr@10 −0.125 vs e5 (outside the top 10 for Harrier and Qwen) |
| dev-0017, passage 2 | 3 (4) | 3 (4) | 2 (2) | rr@10 −0.167 vs e5 |
| dev-0001 | 6 (1) | 6 (1) | 5 (1) | rr@10 −0.033 vs e5 |

- **Harrier against Qwen on rr@10:** +0.639 in total. dev-0008 contributes +0.5 and dev-0019 contributes +0.139.
- **Harrier against e5 on rr@10:** +0.949 in total. That is +1.857 on dev-0005, dev-0008 and dev-0020, less 0.908 on the other five cases.
- dev-0005 is e5's weak case: its vector rank is 20.

### A4. Gates of the Harrier round (H1 to H8): 7 of 7 met, H8 withdrawn
| Gate | Result |
|---|---|
| H1 Harrier's query and document inputs match the card | met: decoded inputs above; the prefix test passes for 5 models |
| H2 Harrier index built and checked | met: expected 121, present 121, missing 0, hash_mismatch 0 |
| H3 bake-off of 6 pipelines on the development partition, 0 gate failures | met: every run exit 0, counts k = 1 to 100 recorded |
| H4 paired comparison of Harrier with each other pipeline | met: differing cases and sign tests above |
| H5 teardown | met: fixture counts 0 |
| H6 pytest and `test:rls` green | met at the time (785 passed; 810 passed). Since B8, pytest shows the 5 failures described under Checks |
| H7 ponytail-review, dev and user lens, hand-back updated | met |
| H8 EmbeddingGemma | withdrawn on Ivan's instruction, not a failure |

### A5. Provenance of every registered model (also in the processor register below)
| Model | Full commit | Weight file | Bytes | SHA-256 |
|---|---|---|---|---|
| BAAI/bge-m3 | `5617a9f61b028005a4858fdac845db406aefb181` | `pytorch_model.bin` | 2,271,145,830 | `b5e0ce3470abf5ef3831aa1bd5553b486803e83251590ab7ff35a117cf6aad38` |
| Qwen/Qwen3-Embedding-0.6B | `97b0c614be4d77ee51c0cef4e5f07c00f9eb65b3` | `model.safetensors` | 1,191,586,416 | `0437e45c94563b09e13cb7a64478fc406947a93cb34a7e05870fc8dcd48e23fd` |
| Snowflake/snowflake-arctic-embed-l-v2.0 | `ac6544c8a46e00af67e330e85a9028c66b8cfd9a` | `model.safetensors` | 2,271,064,456 | `21bf1a120b1c6562aeec379dfa9039b0d360591c784cb1c6786e87256b738ee1` |
| intfloat/multilingual-e5-large-instruct | `274baa43b0e13e37fafa6428dbc7938e62e5c439` | `model.safetensors` | 1,119,825,680 | `dd6b6e4f52db0a7aff83a13d10e6c5342ef9f6ab799bad3221f4b35ef390fa85` |
| microsoft/harrier-oss-v1-0.6b | `f9b9dc8d367d443f2479d27aa5d8d2850c0774ee` | `model.safetensors` | 1,192,133,232 | `6bb124227f33c3dbf7fbbd38119b2afa8be959e93666d3c9be7142b66708b66c` |

- **Hash check:** each hash was computed from the cached file and compared with the Hugging Face LFS object id at that commit. All 5 match.
- **Format:** safetensors only for 4 of the 5 models. **bge-m3 is the exception:** it loads a pickle `pytorch_model.bin`, because `WEIGHTS` names that file.
  - transformers 5.27.0 loads such a file with `torch.load(weights_only=True)`, which refuses arbitrary code.
  - It is still not safetensors. Stage 8 should check whether the repo ships a safetensors copy at that commit.
- **`trust_remote_code`:** not needed and never passed.
  - No service code sets it.
  - None of the 5 `config.json` files has an `auto_map`.
  - No snapshot contains a `.py` file.

### A6. What 0 / 4 abstention and 5 / 24 false pass mean: not yet calibrated, by design
- **The confidence step is a placeholder.** The gate's confidence step (step 8 in `gate.py`) is the plan's interim rule: "pass needs at least one candidate with rank above 0", gate version `gate-v0-uncalibrated` (plan line 733).
- **The rule cannot fire on any path today.**
  - Step 8 runs only after `check_candidates`, which raises `NO_ELIGIBLE_SOURCE` when nothing is eligible.
  - Any candidate that reaches step 8 has a positive rank. Under hybrid, fusion replaces the rank with 1 / (60 + position), which is always above 0. A lexical match ranks above 0.
  - A question the corpus does not answer still gets candidates, so it passes.
  - The earlier text in this section said lexical alone could trip it. That was wrong: no lexical match gives `NO_ELIGIBLE_SOURCE`, not `LOW_CONFIDENCE`.
- **Abstention 0 / 4:** the gate passed all 4 unanswerable questions (dev-0021 to dev-0024).
- **False pass 5 / 24:** those 4 cases, plus dev-0012, whose source (the DOCX) is not ingested. On dev-0012 the gate passed while no expected passage was in the top 20.
- **The other checks do work.** Source location, declared version, eligibility, active chunk set, OCR state and text match are tested and enforced.
- **When it gets fixed.** Calibration is Stage 6. It runs after Stage 7, per plan decision D2, against the targets: false_pass_rate 0, recall@5 at least 0.90, abstention specificity at least 0.85.
- **Verdict.** The gate is not broken. It has no relevance threshold yet, so today it cannot abstain on a question the corpus does not answer.

### A7. The commit: 26 files, and what is in them
1. `docs/db/SCHEMA_SUMMARY.md`
2. `docs/plans/rag/B9-S4-D.md`
3. `services/rag_api/README.md` *(holds the `QC_COVERAGE_GAP` row)*
4. `services/rag_api/evaluation/metrics/registry.py`
5. `services/rag_api/evaluation/runner.py`
6. `services/rag_api/evaluation/schema.py`
7. `services/rag_api/src/rag_api/chunkers/hierarchical.py` *(coverage check only)*
8. `services/rag_api/src/rag_api/embedders/__init__.py`
9. `services/rag_api/src/rag_api/embedders/local.py`
10. `services/rag_api/src/rag_api/embedders/mock.py`
11. `services/rag_api/src/rag_api/gate.py`
12. `services/rag_api/src/rag_api/worker/embed.py`
13. `services/rag_api/src/rag_api/worker/ingest.py` *(coverage check only)*
14. `services/rag_api/tests/test_case_schema.py`
15. `services/rag_api/tests/test_chunker.py` *(coverage tests only)*
16. `services/rag_api/tests/test_embedders.py`
17. `services/rag_api/tests/test_gate.py`
18. `services/rag_api/tests/test_metrics.py`
19. `services/rag_api/tests/test_runner.py`
20. `services/rag_api/tests/test_worker_ingest.py` *(coverage tests only)*
21. `supabase/seed.sql`
22. `tests/rls/rag_audited_table_writes.rls.test.ts`
23. `tests/rls/rag_stage4.rls.test.ts`
24. `supabase/migrations/20261212010000_rag_emb_0b6e0003_arctic_l_v2.sql`
25. `supabase/migrations/20261212020000_rag_emb_0b6e0004_e5_large_instruct.sql`
26. `supabase/migrations/20261212030000_rag_emb_0b6e0005_harrier_oss_v1_0_6b.sql`

- **The coverage check is in the working tree; the parser fix is not.** Ivan's rule (item D) is that the coverage check commits together with the parser fix.
- **Proposed commit: 22 files.** Files 7, 13, 15 and 20 are held back whole, because each holds coverage code only. The README `QC_COVERAGE_GAP` row is held back from file 3.
- The held-back parts stay in the working tree for the parser-fix commit.
- The 22-file tree was tested on its own (Checks below).

### B8. Working default: Qwen3-Embedding-0.6B assigned on the local stack
*Superseded by Ivan's second ruling: the assignment is closed. Kept as the record of what ran.*

**Command**, run once with a disposable staff fixture:

```
PYTHONPATH=src uv run python -m rag_api.worker.indexes assign --index 0b6e0002-0000-4000-8000-000000000000 --family body_rule_source
```

Output: `assigned qwen3-embedding-0.6b@97b0c614 to global_authority body_rule_source; previous none`.

- **Scope.** `global_authority`, family `body_rule_source`, the only family in the corpus (4 documents). Local stack only; Seoul is untouched.
- **Verified live.** A full development run with no `--embedding-index` went through the assignment. All 25 traces carry `qwen3-embedding-0.6b@97b0c614`. The report counts are identical to the Qwen bake-off run. The fixture and its 25 traces are deleted; 1 open assignment remains.
- **This is a working assignment, not an approval.**
  - Qwen's `active` status dates from the S4-D activation backtest on 2026-12-10.
  - The assignment row has a column named `approved_by`. It holds the deleted fixture's id. That column name does not make this an approval.
- **Switching to e5 or Harrier is not one command today.** The assign function refuses an index unless it is `approved` or `active` (`index must be approved or active`, SQLSTATE 22023). Both are `evaluating`, so a switch takes two commands:
  1. `indexes status --index <id> --to approved`
  2. `indexes assign --index <id> --family body_rule_source`
- **No re-embedding.** The vectors are already stored: 121 of 121 for each index.
- **Approving ends `evaluating`, so it needs your ruling.**
- **Once an index is `approved` or `active`, a switch is one `assign` command.** Back to Qwen is one command. Lexical only is `indexes close --family body_rule_source`.

### C. Q57 re-evaluation rule (recorded before any rerun)
Recorded in the Q57 text below, as items 9 to 12, in Ivan's terms. It is not to be changed after the rerun results are seen without his ruling.

### D. Still open, not done in this round
1. **The heading-rule fix.** It needs regression tests for dev-0017 and the 12 coverage losses. It also needs to show whether the page 8 table losses close with it.
2. **The 54 excused headings**, listed with their lengths, and the file-level manifest.
3. **The prefix test**, so that it fails rather than skips when the model cache is empty.
4. **Passage-level counts** for dev-0012, dev-0014, dev-0017 and dev-0019, and the 0.75 against 0.50 stratum reconciliation.
5. **The option A, B and C chunking comparison.** Plan line 722 is held until then.
6. **Frozen-set changes:**
   - end-to-end recall with flagged items counted as misses;
   - the 80 % rule compared with an alternative;
   - cases for the HKCP exclusions list and the points tables.
7. **The coverage check commits together with the parser fix** (see A7).
8. ~~Ruling: the 5 integration tests that fail with a global assignment.~~ Ruled 2026-12-11: option (a), built as a separate change (see Ivan's second ruling, item 3).
9. **Ruling: index statuses.** No index is approved by Q57. bge-m3 and Qwen are `active` from the 2026-12-10 round; retiring them, or approving any other, is Ivan's call.
10. **The frozen-set owner.**
11. **The bge-m3 safetensors check** at its pinned commit.
12. **Latency.** Held until a host that does not swap is available.

Frozen-set owner: the message named "[name]", a placeholder. **No owner is recorded yet.**

### Not confirmed
- **Latency is held.** It waits until a host that does not swap is available.
- **bge-m3 safetensors copy:** whether the repo ships one at its pinned commit was not checked.

### Checks for this round
*Superseded in part by Ivan's second ruling: the assignment is closed (0 open), and option (a) is ruled and built.*
| Check | Result |
|---|---|
| pytest, main tree, local stack, **Qwen assigned** | 780 passed, **5 failed**, 3 skipped. The 5 are integration tests that expect no global assignment (finding below) |
| pytest, main tree, assignment closed | 785 passed, 3 skipped |
| pytest, proposed 22-file commit in a temporary worktree, assignment closed | 779 passed, 4 skipped. The extra skip: the corpus PDFs are gitignored, so the worktree has none |
| `pnpm test:rls`, local stack, Qwen assigned | 810 passed, 67 files |
| Live run through the assignment | 25 of 25 traces on `qwen3-embedding-0.6b@97b0c614`; counts identical to the Qwen bake-off run |
| Weight hashes | 5 of 5 match the Hugging Face LFS ids |
| Teardown | every fixture and its traces deleted; 1 open assignment (Qwen, on purpose) |

**Finding: the Qwen global assignment breaks 5 integration tests.**
- **The tests that fail:**
  - `test_retrieve_integration.py`: `test_pass_returns_the_chunk_and_writes_a_pass_trace`, `test_two_organisations` and `test_unapproved_version_is_no_eligible_source`;
  - `test_hybrid_integration.py::test_assigned_org_gets_hybrid_then_lexical_after_close`;
  - `test_forms_suggest_integration.py::test_suggest_then_cite_stores_the_trace_id`.
- **Why they fail.** Each assumes that retrieval for `body_rule_source` is lexical-only unless the test assigns an index itself. With Qwen assigned globally:
  - `rag_vector_search_0b6e0002` has no similarity floor, so it returns the nearest real-corpus chunks for any query.
  - Fusion mixes those chunks into each test's results:
    - the pass test sees corpus chunks next to its fixture chunk;
    - the unapproved-version test gets approved corpus chunks, so it passes instead of `NO_ELIGIBLE_SOURCE`;
    - the forms test's top quote can be a corpus chunk.
  - The hybrid test asserts `embedding_index is None` before its own assign and after its close. The resolver falls back to the global Qwen assignment, so that assertion fails.
- **Options:**
  - **(a) Recommended, smallest correct fix.** These tests snapshot the open global assignment, close it, and restore it in teardown. Each restore writes a new assignment row and an audit event.
  - **(b)** Assign the mock index to each test organisation. This changes what the tests prove.
  - **(c)** Skip the 5 when a global assignment is open. This loses coverage.
- **The proof.** With the assignment closed, both trees pass. With it open, these 5 fail and nothing else does.
- **This needs a ruling (see the options in the hand-back).** Until then, the assignment stays in place as Ivan asked, and `pytest` against the local stack shows these 5 failures.

## Ivan's second ruling: nothing is locked (2026-12-11)

Ivan: "Nothing is locked. Qwen is not chosen, Harrier is not chosen, and no index is approved."

### 1. Assignment closed
- Command: `PYTHONPATH=src uv run python -m rag_api.worker.indexes close --family body_rule_source`
- Output: `closed global_authority body_rule_source; now lexical only`.
- Open assignments now: 0 (read back from `retrieval_index_assignments`).
- No index status was changed. Q57 is rewritten below: no default, three open candidates.
- **Conflict, for Ivan.** `bge-m3` and `Qwen3-Embedding-0.6B` are `active` in the local database from the 2026-12-10 round (that round's G8 approved both). The status machine allows `active` to go only to `retired`. Nothing was changed; whether to retire them is Ivan's call.

### 2. What the approval guard protects
- `rag_assign_retrieval_index` refuses an index unless it is `approved` or `active` (SQLSTATE 22023).
- It protects **production retrieval**. Only an assignment changes what `/retrieve` uses by default, for every caller in its scope. The guard keeps an index that has not passed review (still `building`, `evaluating` or `failed`) from serving answers.
- **Stage 7 can run against an evaluating index without approval.** The evaluation path is separate:
  - `response_mode: "evaluation"` with `evaluation_embedding_index_id` names an index per request;
  - the resolver accepts `evaluating`, `approved` or `active` for that, and only for `eventar_staff`;
  - it writes no assignment and changes no status. The bake-off ran this way for e5 and Harrier.
- **Gap.** The guard accepts `active`, and bge-m3 and Qwen are `active` from the 2026-12-10 round. So either can be assigned today with one `assign` command and no new approval. See D item 9.
- No bypass was added and no index was approved.

### 3. Tests: option (a), as a separate change
- **Probes first.**
  - A rolled-back transaction does not work. The app reaches the database through PostgREST, which commits each request on its own.
  - An in-memory override does not fit all 5. The tests run in-process (FastAPI `TestClient`, no separate workers), so a monkeypatch of the resolver is possible. But its rows carry no scope, so it cannot drop only the global assignment, and the hybrid test needs its own `organisation_private` assignment to resolve for real.
  - So: snapshot and restore.
- **Change** (5 files, not in the 22-file commit):
  - `supabase/migrations/20261212040000_rag_assignment_test_run_tag.sql`: optional `p_test_run` on `rag_assign_retrieval_index` and `rag_close_retrieval_index_assignment`; when set, the audit event payload carries `test_run`. Bodies otherwise unchanged; grants stay `service_role` only, with a self-check.
  - `services/rag_api/tests/helpers_stage4.py`: `open_global()` and `set_global(target, test_run)`.
  - `services/rag_api/tests/test_retrieve_integration.py`: module fixture `lexical_only`, autouse. It records the open global assignments, closes them, and restores exactly that state in a `finally`, including none.
  - `test_hybrid_integration.py` and `test_forms_suggest_integration.py` import it, so it runs in their modules too.
  - The restore tries every family and raises all failures together at the end.
  - Known limits, in the helper's docstring: a restore writes a new row with `approved_by` null; and two runs that overlap on one database can restore each other's paused state, so runs must not overlap. No lock was added.
- **Proof.**
  - With Qwen assigned globally: the 3 modules pass (10 / 10), and Qwen is open again afterwards.
  - With nothing assigned: 10 / 10, and nothing is open afterwards.
  - Audit events: 8 tagged (4 closes, 4 assigns: 3 modules' pause and restore, plus the probe's own setup), and the tests' own organisation-scoped events untagged, as before.

### 4. The commit
- 22 files: A7's 26 minus files 7, 13, 15 and 20, with the README `QC_COVERAGE_GAP` row held out. The 4 coverage-only files and the README `QC_COVERAGE_GAP` row stay in the working tree. The coverage check ships with the heading-rule fix.
- **No assignment state is in the commit.** Assignments are rows in the local database. No migration, seed line or test in the 22 files creates a global assignment.
- Not in the commit: the 5 files of item 3, a separate change. This section is in `B9-S4-D.md`, which is one of the 22.
- **Test counts with the assignment closed:**
  - 22-file tree alone (detached worktree at `HEAD`): pytest 779 passed, 4 skipped. The extra skip is the corpus test; the PDFs are gitignored.
  - Full working tree: pytest 785 passed, 3 skipped. `pnpm test:rls` 810 / 810, 67 files, run after the item-3 migration. It ran on the full tree only. The 22-file tree's `tests/rls` files are byte-identical to the full tree's (item 3 touches none), and the database is shared, so the run covers both.

### 5. Rules 9 to 12
Held, as written in Q57. Rule 10 is marked as under revision. No model is treated as the incumbent.

### 6. Counts, and the Stage 7 pool
Recall at k = 1, 5, 10, 20 and 100 for all six pipelines is in the Q57 evidence table. k = 5, 20 and 100:

| Pipeline | k = 5 | k = 20 | k = 100 |
|---|---|---|---|
| lexical baseline | 15 / 20 | 18 / 20 | 18.5 / 20 |
| bge-m3 | 15.5 / 20 | 18.5 / 20 | 18.5 / 20 |
| Qwen3-Embedding-0.6B | 15 / 20 | 18.5 / 20 | 18.5 / 20 |
| Arctic-L v2 | 16 / 20 | 18.5 / 20 | 18.5 / 20 |
| e5-large-instruct | 16 / 20 | 18.5 / 20 | 18.5 / 20 |
| Harrier-OSS-v1 0.6B | 15.5 / 20 | 18.5 / 20 | 18.5 / 20 |

**Stage 7 pool: 100 fused candidates.** Fusion keeps the top 100 (`KEEP = 100`, `retrievers/fusion.py`); evaluation mode returns up to 100; plan line 765 gives the reranker "the top 100 fused candidates". Each leg also returns at most 100.

### 7. Similarity floor
- The e5 and Harrier vector searches have **no similarity floor**, like Qwen's. All four `rag_vector_search_0b6e000N` functions (Qwen, Arctic, e5, Harrier) order by cosine distance and return up to 100 rows, with no threshold in `where`.
- Effect: the vector leg always returns the nearest chunks, however far.
- Not changed. **Noted for Stage 6** (calibration): a floor, or the gate's confidence rule, is how an unanswerable question gets abstained on.

### 8. Gate
- **The gate cannot abstain on any path today.**
  - `check_candidates` raises `NO_ELIGIBLE_SOURCE` when nothing is eligible, so step 8 never sees an empty list.
  - Every candidate that reaches step 8 has a rank above 0 (fused score 1 / (60 + position), or a lexical match).
  - So `LOW_CONFIDENCE` never fires, and an unanswerable question with any candidate passes. The gate still fails closed on its other checks (organisation, eligibility, version, active chunk set, text match).
- **Nothing downstream presents generated answers as gated.**
  - No answer generation exists: no LLM client in `services/rag_api` or the Next.js app (searched for Anthropic, OpenAI and chat-completion calls; none).
  - The only consumer of `/retrieve` is the forms `suggest` command, which shows passages and states: "These are search results, not answers."
  - The Next.js app does not call the RAG API.

### 9. bge-m3 (low priority)
- torch 2.15.0, transformers 5.27.0, sentence-transformers 6.3.0.
- **`weights_only=True` is not enforced in our code.** It is the default in transformers (`modeling_utils.py`, `weights_only: bool = True`) and in torch 2.6 and later. `local.py` passes no override. *(Corrected in Part 0 below: transformers passes `weights_only` explicitly, and torch 2.15 lets `TORCH_FORCE_NO_WEIGHTS_ONLY_LOAD` override only a call that does not set it. So the variable could not turn it off on this path. Now set in code anyway.)*
- **No safetensors file exists at the pinned commit.** The commit holds `pytorch_model.bin`, plus `onnx/model.onnx` and `onnx/model.onnx_data` (Hugging Face API, revision `5617a9f6…`).

## Stage 4 close: Part 0 of Ivan's third message (2026-12-11)

Scope ruling: D2 order (Stage 5, then 7, then 6). No embedder, reranker or index is approved, assigned or retired. Plan line 722, rule 10 and R2.6 are unchanged.

### 1. What is in the 22 files
- **Commit A, the 22 files** (A7's 26 minus files 7, 13, 15, 20, README row held out). They now also carry Part 0's items 5 and 6, because those edits are in two files already in the 22: `src/rag_api/embedders/local.py` and `tests/test_embedders.py`. This doc is in the 22 too.
- **Commit B, the option (a) change: 5 files, none of them in the 22:**
  1. `supabase/migrations/20261212040000_rag_assignment_test_run_tag.sql`
  2. `services/rag_api/tests/helpers_stage4.py`
  3. `services/rag_api/tests/test_retrieve_integration.py`
  4. `services/rag_api/tests/test_hybrid_integration.py`
  5. `services/rag_api/tests/test_forms_suggest_integration.py`
- Neither RLS test file (`rag_stage4.rls.test.ts`, `rag_audited_table_writes.rls.test.ts`) is in commit B; both are in the 22 (the Harrier table rows).
- **Migrations.** 199 tracked today. Commit A adds 3 (Arctic, e5, Harrier): 202. Commit B adds 1: 203.
- Excluded from both: `supabase/migrations/.claude/autoharness/`, an untracked autoharness folder. It is not a migration and is not staged.

### 2. Who may set `p_test_run`
- Only `service_role` (and the owner `postgres`) can execute either function: `has_function_privilege` gives `anon` false and `authenticated` false for both, and `service_role` true.
- No route or command passes it. `worker/indexes.py` (lines 69 and 76) names its arguments and does not pass `p_test_run`. The only setter is the pytest helper.
- So an ordinary caller cannot label an audit event as a test event. No further restriction was added.

### 3. ruff and the review lenses
- **ruff was not run.** It is not installed: not on PATH, not in the `.venv`, not in any dependency group. Installing it needs a download; not done.
- **Dev lens on the option (a) change** (no blocking finding):
  - Low: the migration self-check was weaker than the 20261117170000 loop. **Fixed:** same loop, all three roles, both signatures; re-run against the local database, passes.
  - Medium: two overlapping runs on the shared database can restore each other's paused state. **Documented** in the helper (`ponytail:` note); no lock added.
  - Low: a restore stopped at the first failed family. **Fixed:** every family is tried, failures are raised together.
  - Low: a restore writes `approved_by` null. **Documented.**
  - Checked and fine: one version of each function (no PostgREST overload), SECURITY DEFINER and `search_path` kept, audit insert last, the other callers pass named arguments, the imported autouse fixture runs in each importing module, and the hybrid test's own `organisation_private` assignment is untouched.
- **The user lens ran on the second-ruling doc section, not on the option (a) change itself.** It has no user-facing surface beyond the test run. Its findings (8, all applied): the guard accepts `active` (gap stated in item 2 and Q57); Q57 said "all evaluating" while Qwen is `active` (fixed); three older passages still named Qwen as the default (marked superseded); the 2026-12-10 Winner section (marked historical); "22 files as listed in A7" (fixed: A7's 26 minus 4 and the README row); `test:rls` ran on the full tree only (stated; the `tests/rls` files are identical in both trees).

### 4. Q57: why Qwen and bge-m3 are `active`
Recorded in Q57: they are `active` from the Stage 4 rollback backtest (plan line 198, card B9-S4-D, Ivan's Stage 4 go), at 2026-12-10 13:05 to 13:06 UTC. That was a test of the switching mechanism, not a model ruling, and it confers no preference.

### 5. Prefix test fails, not skips
- `test_final_query_and_document_strings_match_the_model_cards` now calls `pytest.fail` when a pinned config is not in the local cache, and imports `huggingface_hub` directly.
- **It is no longer a unit test.** It is marked `integration`, so the CI unit run (`-m "not integration"`) does not run it at all. CI has no model cache, so without the marker it would fail on every CI run. **Your ruling:** keep it as an integration test that fails locally on an empty cache (current), or make it a unit test and have CI fetch the 5 small config files (network in CI).
- Proof: with the cache, 5 passed. With `HF_HUB_CACHE` pointed at an empty folder, 5 failed. The CI selection: 20 passed, 5 deselected.

### 6. bge-m3 loader
- `local.py` passes `weights_only=True` explicitly (`model_kwargs`). A spy on `torch.load` while loading bge-m3 recorded `[True]`.
- Every load raises if `TORCH_FORCE_NO_WEIGHTS_ONLY_LOAD` is set.
- bge-m3 loads only when `RAG_ENV=local`, an allow-list (the user lens flagged a deny-list on `production` as too loose). "The evaluation environment" is read as `RAG_ENV=local`, the switch `settings.py` already has. Say if you mean something narrower.
- The override check is presence: any value of `TORCH_FORCE_NO_WEIGHTS_ONLY_LOAD`, even `0`, refuses the load ("unset" as you wrote).
- Both guards raise `RuntimeError`: the API answers 500 and the CLI exits 9 ("internal error"), not 7. Intended, so a misconfigured host fails loudly.
- Unit test: `test_bge_m3_refuses_production_and_any_load_refuses_the_weights_only_override`.
- Torch finding: in torch 2.15 that variable overrides only a `torch.load` call that does not set `weights_only`, and transformers sets it. So it could not turn the check off before either; the guard makes that independent of the library.

## Ivan's fourth message: Stage 4 follow-ups and Stage 5 item 7 (2026-12-11)

Nothing is approved, assigned or retired. Nothing is committed.

### 1. CI test count
- **The figure 772 is pytest's summary sum, not a count of tests.** In the CI selection (`uv run pytest -q -m "not integration"`, no stack variables), pytest collects 765 of the 789 tests.
  - 5 of the 765 are deselected: the prefix check, marked `integration`.
  - 760 run: 757 pass, and 3 skip (the `pypdfium2` tests in `test_forms_extract.py`; that library is not in the default dependency groups).
  - The summary adds 7 "skipped" lines, one for each module that skips itself at import. 757 + 10 + 5 = 772.
- **The 24 tests not collected** are in 7 modules that call `pytest.skip(..., allow_module_level=True)` when `SUPABASE_SERVICE_ROLE_KEY` is unset or a placeholder: `test_embed_integration.py` 7, `test_hybrid_integration.py` 5, `test_ingest_integration.py` 5, `test_retrieve_integration.py` 4, `test_forms_integration.py` 1, `test_forms_suggest_integration.py` 1, `test_two_org_isolation.py` 1.
- **Commit B's tests do not run in CI.** Its fixture lives in `test_retrieve_integration.py`, imported by `test_hybrid_integration.py` and `test_forms_suggest_integration.py`, and all three skip at import. Its suite-start check in `conftest.py` returns early on the placeholder key.
- Measurement artefact: a set comparison shows 2 extra "missing" `test_documents_api.py` tests. They are the same tests: their parameter ids hold a random UUID made at collection.

### 2. Prompt fixtures, offline unit test, pre-build check
- `embedders/__init__.py`:
  - `PINNED_PROMPTS` holds the `prompts` of `config_sentence_transformers.json` at each pinned commit (5 models, keyed by `model@commit`).
  - `query_prefix(version, stored_prompts)` applies sentence-transformers' rule: constructor keys override stored keys.
  - `cached_config(version)` reads the cached file, local only.
- Unit tests (no network, in CI): every local model has a fixture and a card string, and the 5 query strings formatted from the fixtures equal the model cards.
- Integration test `test_cached_configs_match_the_pinned_fixtures`: the cached file equals the fixture, with no `default_prompt_name`. It fails, not skips, on an empty cache.
- **Before any index build:** `embed build` runs the same comparison before it loads a model or writes a vector. On a missing or different config it exits 7 with nothing written. The unit test `test_build_refuses_when_the_cached_prompt_config_differs` proves it.
- Proof:
  - unit run of `test_embedders.py`: 28 passed;
  - integration check with the cache: 5 passed;
  - with `HF_HUB_CACHE` pointed at an empty folder: 5 failed.

### 3. Lint
Your message kept both options ("[Approved: install a pinned ruff and verify its hash] OR [Not approved: ...]. Delete one."). Neither is chosen, so nothing was installed. Until you choose, the commit message will say "lint not run".

### 4. Commit B: suite-start check and kill behaviour
- **New suite-start check** (`tests/conftest.py`, session autouse, local stack only). It exits the run with code 1 in two cases:
  - **An open global assignment that is not declared.** Declare it by putting its index id in `RAG_TEST_DECLARED_ASSIGNMENTS` (comma-separated). A declared assignment is paused and restored per module, as before.
  - **An orphaned pause.** For some family, the latest global assignment audit event is a pause: a close tagged `pytest-<run>`. Restores are now tagged `pytest-<run>:restore`, and probes or deliberate closes are not tagged `pytest-`, so neither counts.
- **If the process is killed mid-run:**
  - **SIGKILL or a crash:** the `finally` never runs. A paused assignment stays closed, so retrieval falls back to lexical only, with no message. The fixture data of the running module also stays behind.
  - **The next run** stops at the suite-start check, naming the family and index. Repair: `indexes assign` the index again, or assign then close, to keep lexical only.
  - **Ctrl-C:** pytest still runs fixture teardown, so the restore runs.
- **Proof against the local stack:**
  1. Nothing open: 4 passed.
  2. Qwen open, not declared: run stopped, "open global assignment not declared".
  3. Qwen declared: 4 passed, and Qwen is open again afterwards.
  4. **Real SIGKILL** while the pause was in place: Qwen was left closed. The next run stopped, "a killed test run paused these global assignments and never restored them: body_rule_source → 0b6e0002".
  5. After repair: 4 passed.
- The killed run leaked 3 `B9S3D-*` organisations and 2 accrediting bodies. They were deleted, and the count is 0. End state: 0 assignments open.
- **Commit B is now 6 files:** the 5 listed in Part 0 item 1, plus `services/rag_api/tests/conftest.py`.
- **Reviews of commit B: not run.** The dev and user review agents both stopped at a usage limit (it resets 17:00 HKT) before reporting. They are re-run before any commit of B.

### 5. Rebuild: overwrite or new versions
- **Today `embed build` never overwrites.** Each index has one storage table keyed by `chunk_id`, and the insert ignores duplicates.
  - A re-ingest makes a new chunk set with new chunk ids. A build then adds vectors for the new chunks to the same index and table.
  - The old chunks' vectors stay until the old chunk set is deleted (`on delete cascade` from `chunks`). Their scores stay in the old reports and traces, but the index itself becomes a mix.
- **Plan for the single rebuild after items 7 to 11:** 5 new index rows and 5 new tables (`emb_0b6e000N` keep the old vectors untouched). They are made by migrations under new names, for example `qwen3-embedding-0.6b@97b0c614+s5`. Each embeds the new chunk set only.
- **Keeping the old results reproducible:** the old indexes, tables and chunk set are left in place. The `s4g` reports and their traces name the old index and chunk set.
- **Statuses:** no existing index status changes. **One thing to confirm:** a build moves its own new index `draft` → `building` → `evaluating` (`cmd_build` does this). Say if new rows should stay `draft` instead; that needs a flag.
- The earlier 20-case counts will be reported next to the new ones.

### 6. Proposal: a recorded ruling reference on every assignment (not implemented)
- **Change:**
  - `rag_assign_retrieval_index` gains a required `p_ruling_ref text`, which must not be blank. Example: `Q57`, or `Ivan 2026-12-11 msg 4 item 8`.
  - It is stored in a new `retrieval_index_assignments.ruling_ref` column and in the audit payload.
  - The status check stays, so this applies whatever the status, `active` included.
  - `indexes assign` gains a required `--ruling`.
  - The 7 existing rows are backfilled `pre-ruling-ref`.
  - Test restores reuse the snapshot's `ruling_ref`, which `open_global` would also read. The rollback backtest passes `plan line 198`.
- **What it protects:** an assignment of an `active` index (bge-m3 or Qwen today) needs a stated ruling. Today it needs one command.
- **What it does not protect:** the reference is free text; nothing checks that the ruling exists. A stronger form is a `rulings` table that the reference must name, but that is a new table and needs your call.
- **Cost:**
  - 1 migration (a column, the function replaced, the grant self-check);
  - the CLI flag and README row;
  - the RLS matrix tests that call assign (3 calls);
  - the test helper.
  - About half a day.

### 7. Commit order
A first, after your confirmation; B separately; Stage 5 work in neither (it goes with the coverage check in its own commit, per item 9).

### 8. Stage 5 item 7: the heading-rule fix
- **Rule** (`parsers/pdf.py`): a numbered line is not a heading candidate when it holds a finite verb (`is`, `are`, `was`, `were`, `be`, `must`, `should`, `may`, `will`, `can`, `shall`) and its next line matches no heading row, that is, the sentence wraps. It then becomes a numbered paragraph, and the existing join reads on to the sentence end.
- **Effect on the 4 corpus PDFs:** exactly 2 elements change, both in HKCP Guidelines. Nothing else in the 4 PDFs moves (element types compared before and after):
  - clause 6.1, first line plus its last word, becomes one paragraph (dev-0017);
  - clause 5.6, first line plus its continuation, becomes one paragraph.
- **dev-0017:** its clause is now in a child chunk (0 before, 1 after).
- **Excused headings:** 54 → 52 (the two clauses no longer need excusing).
- **The 12 losses do not close, and neither do the page 8 table losses.** Coverage gaps are 12 before and 12 after:
  - HKCP Operational guidelines: 5 table cells on page 8 (`25 Points`, `30  Points`, and `25 Points` three more times), parsed as headings with no body;
  - HKCP Guidelines: 7 bodyless exclusions (`8.1`, `8.2`, `8.3`, `8.4`, `8.8`, `8.9`, `8.10`).
  - Neither pattern is a wrapped clause, so the limited fix leaves them. Closing them needs table parsing (Stage 5 tables) and a rule for bodyless list headings; both are your call.
- **Not fixed, also wrapped but without a verb:** clause 3.2 (start of the Cycle, first line) and clause 5.5 (setting questions, first line). Both are still headings. The limited rule does not reach them.
- **Regression tests:**
  - `test_parser_pdf.py`, synthetic and run in CI:
    - `test_wrapped_clause_with_a_verb_is_a_paragraph_not_a_heading` (the dev-0017 lines);
    - `test_a_short_heading_without_a_verb_stays_a_heading_before_a_sentence` (`8 Exclusions`).
  - `test_chunker.py`, real corpus, `corpus` marker, skipped when the gitignored PDFs are absent:
    - `test_dev_0017_clause_is_in_a_child_chunk`;
    - `test_coverage_loss_is_closed` for each of the 12 (strict xfail: fails today, and turns red when fixed);
    - `test_the_corpus_has_exactly_these_12_gaps`.
  - **Fail-first proof:** with the parser change stashed, the 2 dev-0017 tests fail. With it, 32 pass and 12 xfail.
- The DB is not re-ingested yet. That waits for items 8 to 11, then the one rebuild (item 5).

## Ivan's fifth message: commit A, lint, commit B checks, reports (2026-12-11)

Nothing is approved, assigned or retired. One commit was made: commit A, approved on conditions. It is not pushed.

### 1. Commit A: `8ad7c89a` (local, not pushed)
- **Gate:** I built commit A's exact tree in a clean worktree and ran the full suite with the local stack: **787 passed, 4 skipped**.
  - 3 skips are the `pypdfium2` tests.
  - 1 skip is the corpus test, because the PDFs are gitignored and absent from a fresh worktree. With the PDFs linked in, the corpus, chunker and parser tests passed: 24 of 24.
  - 0 assignments were open after the run.
- **Files (22):**
  - docs: `docs/db/SCHEMA_SUMMARY.md`, this file;
  - rag_api: `README.md` (without the `QC_COVERAGE_GAP` row and commit B's test lines), `evaluation/metrics/registry.py`, `evaluation/runner.py`, `evaluation/schema.py`, `src/rag_api/embedders/__init__.py`, `embedders/local.py`, `embedders/mock.py`, `gate.py`, `worker/embed.py`;
  - rag_api tests: `test_case_schema.py`, `test_embedders.py`, `test_gate.py`, `test_metrics.py`, `test_runner.py`;
  - supabase: `seed.sql`, and migrations `20261212010000` (Arctic), `20261212020000` (e5) and `20261212030000` (Harrier);
  - RLS tests: `tests/rls/rag_audited_table_writes.rls.test.ts`, `tests/rls/rag_stage4.rls.test.ts`.
- **Prompt fixtures are in:** `PINNED_PROMPTS` and `cached_config` are in `embedders/__init__.py`, the pre-build check (exit 10) is in `worker/embed.py`, and their tests are in `test_embedders.py`.
- **No assignment state is in:** no assignment row is in `seed.sql`, and no assignment migration, `conftest.py` or test helper is in the commit.
- **Commit message:** "Lint not run (ruff not installed)."
- **Note:** this file went in as it stood, so its fourth-message section describes the Stage 5 heading fix. The fix's code (`parsers/pdf.py`, its tests) is not in commit A.

### 2. Lint
- ruff **0.17.7** is installed with `uv tool install`, outside the repo. No project file changed.
- The wheel `ruff-0.17.7-py3-none-macosx_11_0_arm64.whl` was downloaded from PyPI. Its sha256 `3a1bbc782cf763ebb988372c60d63ec789b57909acbe755e68d1c1a797f0c90e` equals PyPI's published digest, and it was checked before install.
- **Not run yet.** The single pass runs over the commit A files, the commit B files and the Stage 5 changes before the Stage 5 commit. It cannot run before commit B, because the Stage 5 changes do not exist yet. So commit B's message will say "lint not run".

### 3. Commit B: reviews and non-local refusal
- **Dev review (read-only):** no critical or high findings. Fixed:
  - **Medium.** A real key with the stack down made every unit test error at setup. The check now exits with "local stack unreachable".
  - **Low.** The refusal checked the host only, so a tunnel such as `127.0.0.1:6543` passed. It now requires port 54321.
  - **Low.** One query with `limit 200` served all families, so a busy family could hide another's latest event. The orphan check now runs one query per family with `limit 1`.
  - **Low.** "Killed" was wrong for a run still in progress elsewhere. The message now says "killed, or is still running".
  - **Confirmed by the reviewer:** the migration bodies match the earlier definitions except the tag merge; the grant self-check covers both signatures; the audit insert is last; restore-to-none is not a false positive.
- **User review:** fixed:
  - The README did not mention the pause side effect, the variable or the start checks. It now has two lines.
  - The undeclared message did not say that declaring lets the run close the assignment. It now does, tells the reader to wait for another session instead, and prints `family=index`.
  - The orphan message had no runnable command. It now prints the full `indexes assign` command for each family and says the new row has no approver.
  - The refusal did not show the rejected host. It now shows the URL and `RAG_ENV`.
- **Refusal of a non-local database:** the check runs when `conftest.py` is imported, before any test module loads the app or opens a client. With a real key, it requires `SUPABASE_URL` host `127.0.0.1`, port `54321` and `RAG_ENV` unset or `local`.
  - The psql helpers in the integration modules are hard-coded to `127.0.0.1:54322`.
  - pytest reports an exit at conftest import as a usage error: **exit code 4, no test runs**. This is fail-closed.
- **Proven:**
  - `https://abc.supabase.co` refused, exit 4;
  - `http://127.0.0.1:6543` refused, exit 4;
  - `RAG_ENV=production` with the local URL refused;
  - unit runs with the placeholder key unaffected;
  - the 3 commit B modules: 10 passed;
  - orphan query `{}`, open assignments `{}`.
- **Not executed:** the "stack unreachable" exit, because proving it needs the shared stack stopped.
- **Commit B is now 7 files:** the migration, `helpers_stage4.py`, `conftest.py`, the 3 integration modules, and the 2 README test lines. The README is split from the uncommitted coverage row.
- **Held:** commit B waits for your go.

### 4. CI
- **CI does not run** (`.github/workflows/rag-api.yml`: `uv sync --frozen`, then `uv run pytest -q -m "not integration"`):
  - the 24 stack tests (7 modules skip at import with no stack key);
  - commit B's tests (they are in 3 of those modules) and its suite-start check (it returns early on the placeholder key);
  - the real-corpus tests (`corpus` marker), because the PDFs are gitignored. These are `test_corpus_pdfs_parse_and_chunk`, the dev-0017 test, the 12 strict-xfail losses and the 12-gap pin;
  - the prefix integration check (`integration` marker).
- **P6 real-tokenizer test** (`test_513_tokens_fails_e5_passes_bge_and_512_passes_both`): **not run in CI.** `uv sync --frozen` installs the default `dev` group only, so `sentence-transformers` is absent and `importorskip` skips it. It would also need cached weights.
  - The unit tests of the over-limit refusal (`test_build_over_limit_exits_1_and_inserts_nothing`) use a fake model and do run in CI.
- **New rule:** before every commit, the full local run with the stack must pass, and its counts are reported in the hand-back and the commit message. CI's unit run does not replace it.
- **Proposal, not built: a CI job with the stack.**
  1. A second job in `rag-api.yml` on `ubuntu-latest`:
     - `supabase/setup-cli` pinned to the CLI version in use;
     - `supabase start` (applies all migrations and `seed.sql`);
     - export the local URL and keys from `supabase status -o env`;
     - `uv sync --frozen --group embed --group corpus`;
     - `uv run pytest -q -m "not corpus"`.
  2. The models (about 1 to 5 GB each) are not downloaded in CI. The real-tokenizer and prefix checks run against tokenizer and config files only: `hf_hub_download` of the tokenizer and config files at the pinned commits, cached by `actions/cache` keyed on `PINNED_PROMPTS`.
  3. The corpus stays local. The PDFs are not ours to publish, so the corpus tests remain a local gate.
  4. **Cost:** about 4 to 6 minutes a run, mostly `supabase start`. About half a day to build.
  5. **Risks:**
     - the stack image version must match local;
     - the job holds no secrets beyond the local stack's demo keys;
     - the suite-start check prevents assignment drift.

### 5. `embed build` exit codes
Prompt mismatch now has its own code, 10. A missing cached config stays 7. Changed:
- `worker/embed.py`;
- the test (`test_build_refuses_when_the_cached_prompt_config_differs` asserts 10);
- the README exit-code row.

| Code | Meaning for `embed build` |
|---|---|
| 0 | Done: every chunk of the chosen versions has a vector with the right hash. |
| 1 | Invalid input: a chunk is longer than the model reads (P6; ids and token counts named, nothing embedded), or bad arguments. |
| 2 | Not signed in, not `eventar_staff`, or not allowed (SQLSTATE 42501). |
| 3 | Other database error. |
| 4 | Auth service down. |
| 5 | Wrong state: the index status does not allow a build, or the database refused a transition (22023, 55000, P0002). |
| 6 | After the build, vectors are missing or a stored hash differs from the chunk's. |
| 7 | Embedder unavailable: the `embed` group is not installed, the weights are not fetched, or there is no cached prompt config (run `embed fetch`). |
| 8 | Index or version not found. |
| 9 | Internal error. |
| 10 | Prompt mismatch: the cached prompt config differs from the pinned fixture (`PINNED_PROMPTS`). Nothing is embedded. |

### 6. Heading fix: details
- **Clause verb list:** `is`, `are`, `was`, `were`, `be`, `must`, `should`, `may`, `will`, `can`, `shall`. These are whole words, case-sensitive and lowercase.
- **The three wrapped clauses:**

| Clause | Text, as parsed | Now | In a child chunk? |
|---|---|---|---|
| 5.6 | first line (examiner duties, 63 characters) + its continuation | paragraph (`can`) | **Yes**: its text is in 1 child chunk. |
| 3.2 | first line (start of the Cycle, 69 characters) | still a heading: its verb is not in the list | **No** as body: excused as `heading_in_section_path`, so it is only in section paths, and its sentence is split from its continuation. |
| 5.5 | first line (setting questions, 77 characters) | still a heading: no listed verb | **No** as body: excused the same way. |

- **A true heading that contains a verb:**
  - When the next line is not a heading row, the rule demotes the heading. Its text then joins the next sentence as one paragraph.
  - When the next line is a numbered row, the heading stays.
  - Synthetic proof:
    - `4 What is CME` followed by `Continuing medical education keeps skills current.` becomes one paragraph, "4 What is CME Continuing medical education keeps skills current.";
    - `4 What is CME` followed by `4.1 Scope of the term.` stays a heading;
    - `4 Points that may be claimed` followed by a sentence becomes one paragraph.
  - **In the 4 corpus PDFs, no true heading is affected.** Only 6.1 and 5.6 changed, and both are clauses. A future document with question-style headings ("What is …") followed by prose would lose those headings. That is the cost of the limited rule.

### 7. Exclusions and gaps (report only; the parser is unchanged)
**Every numbered line classed as a heading with no body text** (the next element is a heading, or the end of the document), in the 4 PDFs:

| File | Ordinal | Page | Text | Length | Status |
|---|---|---|---|---|---|
| HKCP Operational | 79 | 8 | `25 Points` | 9 | loss |
| HKCP Operational | 80 | 8 | `30  Points` | 10 | loss |
| HKCP Operational | 81 | 8 | `45 Points` | 9 | excused |
| HKCP Operational | 88 | 8 | `25 Points` | 9 | loss |
| HKCP Operational | 89 | 8 | `25 Points` | 9 | loss |
| HKCP Operational | 90 | 8 | `25 Points` | 9 | loss |
| HKCP Operational | 91 | 8 | `45 Points` | 9 | excused |
| HKCP Operational | 92 | 8 | `45 Points` | 9 | excused |
| HKCP Guidelines | 61 | 6 | 8.1 (examiner duties) | 63 | loss |
| HKCP Guidelines | 62 | 6 | `8.2 Research` | 12 | loss |
| HKCP Guidelines | 63 | 6 | `8.3 Research Grant Application` | 30 | loss |
| HKCP Guidelines | 64 | 6 | `8.4 Development of New Technologies` | 35 | loss |
| HKCP Guidelines | 68 | 6 | `8.8 Thesis or treatise` | 22 | loss |
| HKCP Guidelines | 69 | 6 | `8.9 Self study by reading books` | 31 | loss |
| HKCP Guidelines | 70 | 7 | 8.10 (audit meetings) | 53 | loss |

HKAM and MCHK have none.
- **The 7 exclusions** are the HKCP Guidelines rows: 8.1, 8.2, 8.3, 8.4, 8.8, 8.9 and 8.10. 8.5 is a heading too, but 8.6 (a paragraph) sits under it as body, so it is excused.
- **The other 5 gaps** are HKCP Operational page 8 table cells, at ordinals 79, 80, 88, 89 and 90: `25 Points`, `30  Points`, `25 Points`, `25 Points` and `25 Points`. They are cells of the points table. The parser reads the leading number as a section number.
- **No development case quotes text from these 12 elements.** A grep over the 24 development case files found 3 cases on the same topics (dev-0003, dev-0009, dev-0011). All 3 quote body sentences.

**Proposed rules (prototyped on a scratch copy; not in the parser):**
- **Rule A, a number plus a unit is a table cell.** A heading candidate whose whole text is `<number> [CME/CPD] Point(s)|Hour(s)` becomes a paragraph.
  - **Changes exactly 10 elements, all in HKCP Operational:** ordinals 79 to 82 and 88 to 93 (`25`, `30`, `45`, `60`, `25`, `25`, `25`, `45`, `45`, `45` Points).
  - Operational gaps go from 5 to 0, and excused headings from 11 to 6.
  - Nothing else in the 4 PDFs changes.
- **Rule B, numbered siblings with no body are list items.** A dotted heading (`8.1`) with no body becomes a list item when its previous or next element is its numbered sibling (`8.0` or `8.2`).
  - "No body" means the next element is a heading or that sibling.
  - **Changes exactly 8 elements, all in HKCP Guidelines:** 61 to 65 and 68 to 70 (8.1 to 8.5, 8.8 to 8.10).
  - Guidelines gaps go from 7 to 0, and excused headings from 13 to 12.
  - Nothing else in the 4 PDFs changes.
- **Both together:** 12 gaps become 0. HKAM and MCHK do not change.
- **Your ruling is needed** on A, on B, on both, or on the known-gap option below.

**Known-gap manifest option (write-up only, not implemented):**
- **Entry:** a constant list in `chunkers/hierarchical.py`, `KNOWN_GAPS`. Each entry holds the source file's sha256, the element ordinal, the element text, the reason code `known_gap` and `expires: "stage-5-signoff"`.
- **Coverage:**
  - `coverage()` lists a matching element in the skipped-block manifest with reason `known_gap`, so ingest passes.
  - An entry matches only when the sha256, the ordinal and the text all match. A re-parse that moves or changes the element makes the entry stale, and the gap fails again.
  - An entry that matches nothing fails the test suite, so the list cannot rot.
- **Expiry:**
  - Stage 5 sign-off gets a checklist line: "`KNOWN_GAPS` is empty".
  - One test asserts the list is empty, marked strict xfail with reason "expires at Stage 5 sign-off". At sign-off the mark is removed, so the test fails while any entry remains.
- **Recall:**
  - Known-gap elements are in no chunk, so no retriever can return them.
  - A case whose gold quote sits in one counts as a **miss**. It is not dropped from the denominator.
  - The report adds a line "n of N misses are known-gap", so the cause is visible.
  - Today no development case quotes a gap element (text check above), so n is 0.

### 10. Assignment guard
- **Approved in principle. Not built.** It is built just before the first assignment, and not before then.
- **Spec as ruled:**
  - `indexes assign --ruling` is required for every assignment, active indexes included;
  - the value is stored in a new `retrieval_index_assignments.ruling_ref` column and in the audit event;
  - the 7 existing rows get `pre-ruling-ref`.
- **Format check:**
  - `Q<number>`;
  - or `R<number>` with optional dotted parts (`R2.6`, `R2.8`);
  - `local-eval` is accepted only when `RAG_ENV=local`, and its audit event carries a flag.
- **The check confirms the format, not that the ruling exists.**
- **Until it ships, nobody runs `assign`.** Today `assign` accepts any `approved` or `active` index, with no ruling reference. bge-m3 and Qwen3-0.6B are `active`, so one command would assign either.
- The test helper `set_global` calls the assign RPC to restore a paused assignment. Under the guard it would pass the snapshot's `ruling_ref`.

### 11. Traces
- **Index: recorded.** `rag_record_retrieval_trace` stores `pipeline_versions`. It holds `embedding_index` (the index name, unique) and `retriever` (the hybrid retriever version, or the lexical one).
- **Lexical only: recorded.** A lexical-only request stores `embedding_index: null` with the lexical retriever version.
  - The only way to reach null is "no open assignment for the families", or no evaluation index requested. A mixed or partial set of assignments raises `MIXED_INDEXES` and is not served.
  - So "lexical only because no assignment is open" can be read from the trace. It is not stored as an explicit reason.
- **Not recorded:**
  - **`response_mode`.** An evaluation request (`response_mode: evaluation`, with or without `evaluation_embedding_index_id`) looks the same as a production request with the same index. Its trace does not say the index came from the evaluation override rather than an assignment.
  - The **index id**; only the name is stored. The name is unique, so this is lower risk.
- **Noted for Stage 6:**
  - add `response_mode`;
  - add an explicit `index_source` (`assignment`, `evaluation_override`, `none`) to the trace.

### 12. Still held
- Stage 7;
- Part 3;
- Q57 rule 10;
- plan line 722.

## Decisions Log entry text (next free number: Q57)

Rewritten 2026-12-11, a fourth time, on Ivan's second ruling: "Nothing is locked. Qwen is not chosen, Harrier is not chosen, and no index is approved." Rules 9 to 12 are held while Ivan revises rule 10.

> ## Q57: No default embedding model is selected for B9 retrieval; Qwen3-Embedding-0.6B, multilingual-e5-large-instruct and Harrier-OSS-v1 0.6B are open candidates (2026-12-11)
>
> **Decision.**
> - No default is selected, and no model is the incumbent.
> - Open candidates (database status: Qwen `active` from the 2026-12-10 round, e5 and Harrier `evaluating`):
>   - `Qwen/Qwen3-Embedding-0.6B` at `97b0c614be4d77ee51c0cef4e5f07c00f9eb65b3` (Apache-2.0), index `emb_0b6e0002`;
>   - `intfloat/multilingual-e5-large-instruct` at `274baa43b0e13e37fafa6428dbc7938e62e5c439` (MIT), index `emb_0b6e0004`;
>   - `microsoft/harrier-oss-v1-0.6b` at `f9b9dc8d367d443f2479d27aa5d8d2850c0774ee` (MIT), index `emb_0b6e0005`.
> - No retrieval index assignment is open. Retrieval is lexical only.
> - No index is approved by this decision.
> - **No further candidates are added before the 200-case frozen set exists.**
>
> **Re-evaluation rule: HELD.** Items 9, 11 and 12 below are recorded as Ivan wrote them. Item 10 is being revised by Ivan, and his wording replaces it. The rule is not applied until he sends it.
> 9. Q57 is re-evaluated only when all of these hold:
>    - the heading-rule fix has landed, and all six pipelines are rerun on the corrected corpus;
>    - Stage 5 has produced real table chunks;
>    - the 200-case frozen set exists and is signed off under R2.8;
>    - latency is measured with one model loaded and no swap.
> 10. *Under revision by Ivan; wording pending.* (The earlier text named a model that stays when no lead is shown. That no longer applies: no model is the incumbent.)
> 11. **A candidate must also:**
>     - fit the table chunks;
>     - meet the latency target;
>     - have complete provenance: full commit hash, weight SHA-256, and no unreviewed remote code.
> 12. **This rule does not change after the rerun results are seen.** Any change needs Ivan's ruling.
>
> **Evidence** (B9-S4-D bake-off, 24 development cases, 20 of them scored for recall; local corpus of 4 PDFs and 121 chunks; same corpus for every run). All of it is directional at this sample size. Counts are found passages over expected passages per case, summed over the 20 answerable cases.
>
> | | k = 1 | k = 5 | k = 10 | k = 20 | k = 100 | rr @10 (sum of 20) |
> |---|---|---|---|---|---|---|
> | lexical baseline | 8.5 / 20 | 15 / 20 | 15.5 / 20 | 18 / 20 | 18.5 / 20 | 11.38 |
> | bge-m3 | 9.5 / 20 | 15.5 / 20 | 16.5 / 20 | 18.5 / 20 | 18.5 / 20 | 12.89 |
> | Qwen3-Embedding-0.6B | 10 / 20 | 15 / 20 | 17 / 20 | 18.5 / 20 | 18.5 / 20 | 13.44 |
> | Arctic-L v2 | 9.5 / 20 | 16 / 20 | 17 / 20 | 18.5 / 20 | 18.5 / 20 | 13.03 |
> | e5-large-instruct | 9.5 / 20 | 16 / 20 | 18.5 / 20 | 18.5 / 20 | 18.5 / 20 | 13.13 |
> | Harrier-OSS-v1 0.6B | 11 / 20 | 15.5 / 20 | 17 / 20 | 18.5 / 20 | 18.5 / 20 | 14.08 |
>
> - At k = 20 and k = 100 every dense pipeline finds 18.5 / 20, so the candidate pool is equal across models. The 1.5 / 20 still missing includes dev-0012, whose source (the DOCX) is not ingested. For e5 the other half is dev-0017, the heading-rule loss: its k = 10 and k = 100 totals are equal, so its per-case values do not change. The report keeps per-case values at k = 10 only, so for the other models this is not proven.
> - **e5 against Qwen and Harrier at k = 10:** 2 cases differ, worth 1.5 / 20, both to e5 (dev-0014 +1.0, dev-0019 +0.5). Sign test p = 0.5. Directional.
> - **Harrier against Qwen:** equal case by case at k = 10. At k = 1 Harrier is one case ahead (dev-0008). Directional.
> - **The gate is the same for every model.** False pass is 5 / 24 and abstention is 0 / 4. Its interim confidence rule cannot fire on any path today; calibration is Stage 6.
> - **Latency** is held until a host that does not swap is available.
>
> **Index status in the database (not changed by this decision).** `bge-m3` (`emb_0b6e0001`) and `Qwen3-Embedding-0.6B` (`emb_0b6e0002`) are `active` from the 2026-12-10 round. **This confers no preference.** They became `active` through the Stage 4 rollback backtest that plan line 198 requires (activate A, activate B, roll back to A), run in card B9-S4-D under Ivan's Stage 4 go (its date is not recorded in this doc or the plan; not confirmed). The audit trail: both `evaluating` to `approved` at 2026-12-10 13:05 UTC, then `active` on assignment at 13:05:54 (bge-m3) and 13:06:41 (Qwen). It was a test of the switching mechanism, not a model ruling. e5, Harrier and Arctic-L v2 are `evaluating`. The status machine has no way back from `active` to `evaluating`; the only exit is `retired`. Whether to retire them is Ivan's call.
>
> **Switching.** `indexes assign` refuses an `evaluating` index (22023), but accepts an `active` one, so bge-m3 or Qwen can be assigned today without a new approval (D item 9). Assigning e5 or Harrier needs `indexes status --to approved` first, and that needs Ivan's ruling. No re-embedding is needed for any of them.
>
> **Deferred and dropped.**
> - `Qwen/Qwen3-Embedding-4B` is deferred: it needs a host with 32 GB or more, and a ruling on dimensions.
> - `google/embeddinggemma-300m` was dropped on 2026-12-11. It is gated under the Gemma licence and gives 768-dimension vectors.
>
> **Data boundary.** No external processor. Weights are downloaded once from Hugging Face at a pinned commit and checked against the published SHA-256. Chunk and query text never leave the environment.
>
> **Not decided here.** The default model, approval of any index, and the Stage 8 host.

## External processor register update (guideline §6.7, row "Embedding provider (TBD)")

| Service | Purpose | Data | Approval |
| --- | --- | --- | --- |
| None. No default selected. Open candidates, self-hosted in the FastAPI process and worker: Qwen3-Embedding-0.6B (Apache-2.0), multilingual-e5-large-instruct (MIT), Harrier-OSS-v1 0.6B (MIT). Also built: Arctic-L v2 (Apache-2.0), bge-m3 (MIT). | Vector generation | Chunk text and query text, processed locally; nothing is sent out | Q57 (2026-12-11): no default selected; open candidates only |

Weight provenance. Each hash matches the Hugging Face LFS id at that commit. `trust_remote_code` is not used: no `auto_map`, and no code files in any snapshot.

| Model | Full commit | Weight file (format) | SHA-256 |
| --- | --- | --- | --- |
| Qwen/Qwen3-Embedding-0.6B | `97b0c614be4d77ee51c0cef4e5f07c00f9eb65b3` | `model.safetensors` (safetensors) | `0437e45c94563b09e13cb7a64478fc406947a93cb34a7e05870fc8dcd48e23fd` |
| intfloat/multilingual-e5-large-instruct | `274baa43b0e13e37fafa6428dbc7938e62e5c439` | `model.safetensors` (safetensors) | `dd6b6e4f52db0a7aff83a13d10e6c5342ef9f6ab799bad3221f4b35ef390fa85` |
| microsoft/harrier-oss-v1-0.6b | `f9b9dc8d367d443f2479d27aa5d8d2850c0774ee` | `model.safetensors` (safetensors) | `6bb124227f33c3dbf7fbbd38119b2afa8be959e93666d3c9be7142b66708b66c` |
| Snowflake/snowflake-arctic-embed-l-v2.0 | `ac6544c8a46e00af67e330e85a9028c66b8cfd9a` | `model.safetensors` (safetensors) | `21bf1a120b1c6562aeec379dfa9039b0d360591c784cb1c6786e87256b738ee1` |
| BAAI/bge-m3 | `5617a9f61b028005a4858fdac845db406aefb181` | `pytorch_model.bin` (**pickle**, loaded with `weights_only=True`) | `b5e0ce3470abf5ef3831aa1bd5553b486803e83251590ab7ff35a117cf6aad38` |

The Decisions Log entry and the register row are written here as text only. Each lands in the vault or the guideline when Ivan approves.

## Gates (2026-12-10 round; the Harrier round's gates are H1 to H8 in its own section)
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

## Stage 5 item 7: path fix notes (2026-12-11)
- HKCP Operational, page 7, the retrospective-application note: clauses 1 to 3 parse as one paragraph element, so they share one citation unit. Clauses 2 and 3 were already inline in that paragraph before the path fix. Kept as it is (Ivan, 2026-12-11).
- HKCP Operational, pages 5 and 6: the two speaker clauses share their opening words but are two clauses; the page 6 one adds a sentence. After the fix each sits in exactly one child chunk.
- Two headings flagged `long` only, unchanged by the rule: HKCP Guidelines 3.2 (page 1) and HKAM 6.14 (page 5). Each is an 11-word line whose sentence continues on the next line.
- Seoul: all nine migrations up to `20261212040000` were applied on 2026-12-11; the section above predates that.
- Lexical effect of the path fix: emulated lexical passage recall at k = 10, found over expected, goes from 17/24 to 18/24 (dev-0014 is found after the fix). This is an emulation of `rag_lexical_search` over the re-parsed child chunks in a session temp table, not a live API run.
- Correction (2026-12-12): the 17/24 → 18/24 line above came from an emulator with placeholder chunk metadata. With live metadata it is 18/24 → 19/24 (case mean 15.5 → 16.5 / 20); see `B9-ISSUES.md` §2 and I-16.
- Ponytail on the path-fix additions: net −4 possible (compute the wrap reason once inside the heading branch). Recorded, not applied (Ivan, 2026-12-11).
