# Handoff 2026-12-19: RAG closed (branch `rag-build`)

## §0 Ivan's action list

**Decide**
1. Merge `rag-build` into main? Recommendation: yes, after you read the migrations added on this branch. Nothing is merged.
2. The parked UI (`ui-wip`, `59eda799`, local only): approve the frames or ask for changes.

**Execute**
1. Pilot: give Claude one single-day event and its dossier (`handoff_20261218-rag-close.md`, "What the pilot needs").
2. Word: open a filled DOCX in Word and check the Hybrid box. Not checked.
3. Confirm `services/rag_api/tests/data/hkcp_test_dossier_source.txt` is invented text.

**Queued for Claude**
- Stage 8 (do not now): revoke the anon SELECT grants on `credit_ledger`, `audit_events`, `consent_records`; review the other grants without a policy.
- Stage 8: apply this branch's migrations to the hosted project, only on your go.
- G4-1 to G4-14 (`handoff_20261218-rag-close.md`). A change to scope or key checks needs a new holdout.
- The qwen3, e5 and mock indexes are still on `hier-v1` and index nothing on the current corpus.

**Other sessions**
- `routers/documents.py` had an uncommitted import reformat in an earlier pass; it is in no commit of this work.
- The local stack is stopped.

## Measured now (clean rooms, frozen Gate 2 configuration)
- Corpus ingest: 208 chunks, 161 child.
- Gate 3 (`make e2e-hkcp` path): verified **true**, complete **false**, **21 filled**.
- Tune, 136 cases: answerable coverage 104/119, unanswerable false passes 2/17 (v1-0120, v1-0122), R@5 0.9706, R@10 0.9853, MRR@10 0.8993. Byte identical to baseline v2.
- Holdout, replayed once on the final code: false passes 0/9, coverage 40/51. Same as before; no decision taken from it.
- Rankings are identical across two clean rooms for all six vector search functions, and for the frozen pipeline (F8 closed).
- Tests: 981 passed, 15 skipped, 3 xfailed without a stack; 1013 passed, 0 skipped, 3 xfailed on the disposable stack with the private inputs.

## Superseded statements (kept, not deleted)
| Old statement (where) | Status | New value and evidence |
|---|---|---|
| Gate 3 "18 fields filled, `passed: true`" (`handoff_20261217-gate3-close.md`) | SUPERSEDED | 21 filled, verified true, complete false (`system_check/C6/results_final.json`) |
| Config hash `3b8b25d6…` (`handoff_20261218-rag-close.md`) | WITHDRAWN | no recipe in the repo; use `config_pins.json` for gate config files |
| Frozen tune file `369da640…` (`freeze_manifest.json`) | UNRECOVERABLE | baseline v2 `system_check/baseline_v2/live_tune.json` `1ae62047…` |
| "Rankings and returned top chunks are not reproducible" (F8) | CLOSED | tie break and fixed batch order (`system_check/REPORT.md`) |
| G4-14 "21 to 16" extraction fragility figure | UNVERIFIED | not re-measured |

## Reproduce
`EVENTAR_PRIVATE_INPUTS=<dir> scripts/reproduce.sh <out>` on a fresh clone. `SPLITS=tune` skips the holdout, `ALL_INDEXES=1` ranks all six indexes, `SUITE=1` runs the suite on the disposable stack (it does not fail the script: read `<out>/suite.log`). Detail: `system_check/REPORT.md`.

Closing: repo graph done (2026-12-19) · vault note done (/Users/ivan/Desktop/Eventar/20 — Roadmap/B9 RAG Closed — Deterministic Rankings (2026-12-19).md) · vault graph done (2026-12-19)
