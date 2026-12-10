# B9-S4-B hand-back — embedders and the `embed` command line (2026-12-10)

Card: `docs/plans/2026-08-29-rag-execution-plan.md`, Revision R5, B9-S4-B, with R5.4 items 1–5, 7, 14–17. Status: **DONE. Committed and pushed on Ivan's go (2026-12-10); the commit is the one that adds this file.**

## Files (all under `services/rag_api/`)
- `pyproject.toml`, `uv.lock`: dependency group `embed`, with CPU torch on Linux (R5.4 item 14). Resolved versions:
  - `sentence-transformers` 6.3.0;
  - `torch` 2.15.0 (`2.15.0+cpu` from the pytorch-cpu index on Linux);
  - `transformers` 5.27.0;
  - `huggingface-hub` 2.6.0.

  Lock checks: 0 `nvidia-*` packages; torch wheels exist for cp314. `requires-python` is unchanged.
- `src/rag_api/embedders/__init__.py`: registry `get` (cached), `Embedder` protocol, `EmbedderError` (`code` is always `EMBEDDER_UNAVAILABLE`), and the 1024-float length check.
- `src/rag_api/embedders/mock.py`: the R5.2 hashed bag of words.
- `src/rag_api/embedders/local.py`: the sentence-transformers loader. It is CPU only, uses `local_files_only=True`, and sets a query prompt only for Qwen.
- `src/rag_api/worker/embed.py`: the `fetch`, `build` and `check` commands, with exit codes 0–9 as in R5.4 item 2. Its `Db` keeps the SQLSTATE.
- `tests/helpers_stage4.py`: `mock_ready()`, the R5.4 item 5 helper. It moves only the mock index.
- `tests/test_embedders.py`: 12 unit tests.
- `tests/test_embed_integration.py`: 7 integration tests. They cover:
  - V1 and V2, with `build --version V1`;
  - a deleted row, refilled by `build`;
  - re-ingest with a new `Idempotency-Key`, after which the stale rows do not count as present;
  - the output lines;
  - not found (exit 8), the mock `fetch`, and not signed in (exit 2).

## Gates
| Gate | Result |
|---|---|
| `uv run pytest -q`, local stack, `embed` group installed | **733 passed** |
| `uv sync --frozen` (no `embed`), then `pytest -q -m "not integration"` | **711 passed, 9 skipped**; torch and sentence-transformers absent. The 1 warning is the existing Starlette `httpx` deprecation |
| Loader without the group | `get(bge-m3)` raises `EmbedderError`, so the command exits 7 |
| Mutant 1: drop the mock normalisation | killed: 2 unit tests fail |
| Mutant 2: skip the `--version` filter | killed: expected 129 ≠ 4 |
| Mutant 3: count `present` over every row in the table | killed: 3 integration tests fail |

Residue: mutant 2 embedded 121 mock rows on other documents' chunks. I deleted them; `emb_0b6e00f0` holds 0 rows again. Afterwards the venv was re-synced with `--group embed`.

## Not covered here (goes to S4-D)
- `fetch` on the real models. No weights are downloaded yet.
- The `draft` → `building` → `evaluating` walk inside `build`. The mock index is already `active`, so the real indexes exercise this walk in S4-D.
- The Qwen and bge-m3 prompt-config check (R5.2).

## State left
- Mock index `active`, 0 rows. bge-m3 and Qwen are `draft`. 0 assignments.
