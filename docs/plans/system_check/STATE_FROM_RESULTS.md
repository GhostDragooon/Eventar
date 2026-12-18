# State from this pass's results only (2026-12-18)
This is not the formal handoff: the three closing steps (repo graph, vault note, vault graph) have not run, so no `handoff_*.md` was written.

## Measured now (clean room, frozen Gate 2 configuration)
- Corpus ingest: 208 chunks, 161 child. Reproduced in two fresh clones.
- Gate 3 (`make e2e-hkcp` path): verified **true**, complete **false**, **21 filled** fields. Equal in both clones. Evidence `C6/results.json`.
- Tune, 136 cases: 106 pass, 30 fail; 0 status or reason changes against the frozen `live_tune.json`. Holdout, 60 cases: 40 pass, 20 fail; 0 changes (recorded only, no decision taken from it).
- Pass/fail decisions are reproducible (same hash in two clean rooms). Rankings and returned top chunks are not (F8, open). Scores drift by at most 5e-6.

## Superseded (kept, not deleted)
| Old statement (where) | Status | New value and evidence |
|---|---|---|
| Gate 3 "18 fields filled, `passed: true`" (`handoff_20261217-gate3-close.md`) | SUPERSEDED | 21 filled, verified true, complete false (`C6/results.json`) |
| Config hash `3b8b25d6…` (`handoff_20261218-rag-close.md`) | WITHDRAWN | no recipe in the repo; use `config_pins.json` for gate config files |
| Tune results "reproducible with the frozen store" | QUALIFIED | holds only with the reviewed table store, now pinned in `private_inputs.manifest.json`; decisions reproduce, rankings do not |
| G4-14 "21 to 16" extraction fragility figure | UNVERIFIED in this pass | not re-measured |
| Holdout `expected_run` text | UNVERIFIED in this pass | holdout was replayed once and recorded only: 40 pass, 20 fail |
| `freeze_manifest.json` `tune_live_sha256` | STALE | file hashes to `c746b1b7…`, manifest says `369da640…` |

## Open
F8 cause and its three single-factor tests; R@5 and MRR recompute; Stage 8 grant revocations.
