# B9-S4-C hand-back — hybrid `/retrieve`, fusion, `indexes` command line (2026-12-10)

Card: `docs/plans/2026-08-29-rag-execution-plan.md`, Revision R5, B9-S4-C, with R5.4 items 1, 2, 6–8, 18–20. Status: **DONE. Committed on Ivan's go (2026-12-10); the commit is the one that adds this file (bb014b1d). Pushed on Ivan's go with d1596da9.**

## Files (all under `services/rag_api/`)
- `src/rag_api/versions.py`: `HYBRID_RETRIEVER_VERSION = "hybrid-rrf-v1"`.
- `src/rag_api/retrievers/fusion.py` (new): `rrf(legs, k=60, keep=100)`. Ties break on chunk id ascending. Each fused candidate keeps the columns of the first leg that holds it, and `rank` becomes the fused score.
- `src/rag_api/retrievers/vector.py` (new): `search(client, function_name, embedding, families)`.
- `src/rag_api/routers/retrieve.py`:
  - new field `evaluation_embedding_index_id`; a model validator refuses it outside `evaluation` mode (400 `INVALID_REQUEST`);
  - after gate step 3, the resolver runs through `read()`. A wrapper turns `22023` into 400 `INDEX_NOT_USABLE`; other codes keep the R4.2 mapping;
  - `chosen_index`: no rows gives lexical only; rows for some families only, or naming two indexes, give `MIXED_INDEXES`, traced with the module `PIPELINE`; a storage table that does not match `^emb_[0-9a-f]{8}$` gives 500 `INDEX_MISCONFIGURED`;
  - hybrid: `embed_query` is timed alone (`embed_ms`); `EmbedderError` gives 503 `EMBEDDER_UNAVAILABLE`; a zero vector skips the vector leg and the request stays hybrid;
  - trace: `p_candidate_chunk_ids` is the fused order; it also gets `p_vector_ranks` and `p_fused_ranks`; `gate_ms = total - db - embed`;
  - the evaluation response adds `vector_ranks` and `fused_ranks`.
- `src/rag_api/worker/indexes.py` (new): `list`, `status` (`failed` and `retired` need `--yes`), `assign` (refuses the mock index for `global_authority`, prints the previous index) and `close`.
- `src/rag_api/worker/embed.py`: `main` now calls a shared `cli(parser, argv)` that holds the exit-code mapping. `indexes.py` uses the same function. No change in behaviour.
- `evaluation/runner.py`: `--embedding-index <uuid>`, checked before every other argument rule. It is allowed only with `--pipeline live`, else exit 1. The report records `pipeline_versions.requested_embedding_index_id`.
- `evaluation/pipelines.py`: `LivePipeline(base_url, token, embedding_index_id=None, client=None)`. Timeout 120 s, one `warm up` request before case 1, and `ValueError` when `embedding_index` changes between responses.
- `README.md`: the Retrieval section covers hybrid, the new field, the evaluation keys, `MIXED_INDEXES` and the 3 new HTTP codes, and "(HTTP errors write none)". `NO_ELIGIBLE_SOURCE` reads "(lexical-only path)". There is a new subsection "Embedding indexes (Stage 4)" with the `embed` and `indexes` commands and the exit codes. The evaluation step 4 covers `--embedding-index`, and Forms has the `suggest` 503 line.
- Tests:
  - `tests/test_fusion.py` (new, 5 tests): the worked example, ties, first-leg columns, the cut at 100, empty legs.
  - `tests/test_retrieve_hybrid.py` (new, 15 tests): every unit case on the card, plus 42501 from the resolver and the override being sent.
  - `tests/test_hybrid_integration.py` (new, 5 tests): see Backtest.
  - `tests/test_retrieve_api.py`: a resolver route in every route set; the latency keys now include `embed_ms`.
  - `tests/test_live_pipeline.py`: `client=` passed by keyword, plus 9 tests for the runner flag, the warm-up, the override, the index switch and the timeout.
  - `tests/test_retrieve_integration.py`: the shared `teardown` deletes the run organisations' `retrieval_index_assignments` before the organisations (R5.2).

## Gates
| Gate | Result |
|---|---|
| `uv run pytest -q`, local stack, `embed` group installed | **764 passed, 3 skipped** (733 before) |
| `uv sync --frozen` (no `embed`), then `pytest -q -m "not integration"` | **740 passed, 10 skipped**. The 1 warning is the existing Starlette `httpx` deprecation. `uv.lock` unchanged |
| `ponytail:ponytail-review` over the whole diff | 3 cuts applied, net -10 lines: runner `type=uuid.UUID` replaces a copied `uuid_arg`; `LivePipeline` compares `embedding_index` inside `pipeline_versions` and drops its sentinel attribute; the router's `fused` flag is replaced by `index`. Full suite re-run: 764 passed |
| Mutant 1: RRF `k = 0` | killed: 2 tests fail |
| Mutant 2: ties broken by chunk id descending | killed: 1 test fails |
| Mutant 3: override allowed in production mode | killed: 2 tests fail |

Each mutant was restored and checked byte-identical with `cmp`. Afterwards the venv was re-synced with `--group embed`. `ruff` is not installed in this venv, so no lint ran.

## Backtest (local stack, `tests/test_hybrid_integration.py`)
One run organisation with an `eventar_staff` and a `body_admin`. One approved fixture version, ingested, then `embed build --version`. The mock index is assigned to that organisation only.
- A `body_admin` production query gets `embedding_index = "mock-hash-1024"` and `retriever = "hybrid-rrf-v1"`. The trace row has non-empty lexical, vector and fused ranks.
- `the and of` passes with results through the vector leg alone. The trace's `lexical_ranks` is `{}`.
- `indexes close` brings the next answer back to `embedding_index` null and `fts-v1`, with an empty `vector_ranks`.
- The `eventar_staff` evaluation override works with no assignment.
- Refusals: a random override id gives 400 `INDEX_NOT_USABLE`; the override in production gives 400 `INVALID_REQUEST`; the mock index for `global_authority` exits 1; `--to retired` without `--yes` exits 1; an unknown index exits 8; closing nothing (`P0002`) exits 5; not signed in exits 2.

After the run: 0 open assignments, 0 rows in `emb_0b6e00f0`, 0 `B9S4C-*` organisations. The mock index is still `active`.

## Notes for S4-D
- `indexes list` prints `0 open assignments` when none is open (R5.4 item 21).
- The `LivePipeline` index check compares `embedding_index` only. A run with `--embedding-index` therefore stops if the API ever answers with another index.

## State left
- Mock index `active`, 0 rows. bge-m3 and Qwen `draft`. 0 assignments.
- Committed and pushed (origin main at d1596da9).
