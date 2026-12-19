# System check report (2026-12-18), full pass under criteria Amendment 1: NOT COMPLETE, NO TAG

`system-check-passed` is **created** after the 2026-12-19 final pass (section at the end): every line passes under criteria Amendments 1 and 2 (Amendment 2 was not needed), tune baseline v2, original freeze unrecoverable. Earlier sections below are the history; where they say OPEN or withheld, the final-pass section supersedes them.
Method: criteria `b9c67089` (frozen) plus Amendment 1 `3b5641a8` (C3c replay semantics, owner-amended after the first run). Clean room = fresh clone, project_id `cleanroom` or `reproduce`, own `HOME`, disposable local stack. Seoul, the original stack and the frozen components were not touched. Tools: schemathesis 4.36.3 via `uvx`; syft as `docker run anchore/syft docker-archive:` on the image tar (the fallback `uv pip list` is also saved); F7 traced by a Python audit hook on `open` (`evaluation/trace_opens.py`), not strace (not installed on macOS).

| id | check | command | expected | observed | evidence |
|---|---|---|---|---|---|
| C0 | criteria first | `git log` | frozen file, amendment is its own commit | `b9c67089`, `3b5641a8` (11 insertions, 0 deletions) | `../system_check_criteria.md` |
| C1 | coverage map | `c1_map.py` | 0 unmapped | 12 routes; 137 functions: 29 mapped, 108 untested with a written reason | `C1_coverage_map.md` |
| C2 | journey, real JWTs, coverage | `journey.py` | answer key, byte-identical regenerate, drift empty | 9/9 steps; Christmas 20 right 0 wrong; regenerate x2 identical; drift `[]`; coverage 55% of 4349 statements | `C2/`, `C2_coverage_report.txt` |
| C3a | DB grant grid | `c3a_grid.sql`, `c3a_check.py` | every cell matches | 720 cells, 0 mismatches; snapshot writes refused 42501 for all 3 roles | `C3a_*` |
| C3b | app grid | `c3b_grid.py` | cell equals expectation written before the run | 48 cells, 0 mismatches | `C3/C3b_cells.json` |
| C3c | job state machine | `c3c_jobs.py` | 22 cases pass under Amendment 1 | 22 of 22 | `C3/C3c_cases.json` |
| C3d | schemathesis | `uvx schemathesis`, 25 examples per operation | no server error, no schema mismatch | 593 cases, 0 failures. Warning: 8 operations mostly returned 404 under fuzz, so fuzz reached little of their logic (C3b/C3c cover it) | `C3d_run_summary.txt` |
| C4 | fault injection: db, store, Ollama, each in a request and in a job | `c4_faults.py` | documented error, no job outside defined transitions | 19 of 19. DB killed mid-request: 200 on one run, 500 `DATABASE_ERROR` on another (README lists it). No job stuck. No queue job calls Ollama (only the CLI path does) | `C4/` |
| C5-F1/F5 | uv groups documented; integration tests self-contained | `pytest` from an empty db after `db reset` | pass, no hand-made fixtures | 15 passed; README and Makefile name the groups | `b34ce5c9` |
| C5-F6 | image: private dirs out, imports under `--no-dev` | `docker build`, import, `docker image save`, syft | import ok, no private paths, no docling/torch/hypothesis | import ok, `/health` ok, 0 private paths in layers, 0 of the three packages in the 651-line syft list. Fix needed: `routers/snapshots.py` imported the form stack at module level; `settings.py` assumed a repo root | `C5/F6_*`, `9c58a61e` |
| C5-config | gate configs pinned, blank/missing/NaN stops start | `tests/test_config_pins.py` | each file broken 3 ways is refused | 26 tests pass: 8 files x 3 breaks, plus the 2 audit vacuities (`key_patterns` emptied, `capacity` key deleted). `main.py` verifies at startup | `82610e97` |
| C5-F7 | traced inputs = manifest; nothing the run needs is untracked | `reproduce.sh` with audit hook; `f7_check.py` | traced set = committed section; fresh clone: 208 chunks, 0 status changes | 51 files traced, identical in both clean rooms; 9 private inputs hash-pinned, 5 store copies content-addressed, rest tracked and unmodified. 208 chunks (161 child). Tune: 0 status or reason changes vs frozen `live_tune.json` (136); holdout 0 of 60 recorded, no decision made | `C5/F7_rep*.json`, `traced_inputs.manifest.json`, `private_inputs.manifest.json` |
| C5-F8 | drift in rankings | two identical environments, `f8_compare.py` | scores equal with a named cause, or cause open and reported | **OPEN.** Scores differ by at most 4e-6 (tune) and 5e-6 (holdout). Decisions identical in all 196 cases. But the ranked candidate list differs in 133 of 136 tune cases and the returned top chunks differ in 106 (holdout: 60 and 40 of 60). Nearest tune case to the 2.85 minimum is 0.0325 away, about 8000 times the largest score drift. The three single-factor tests (tie break by chunk id, fixed batch order, deterministic torch with fixed threads) were **not run** | `C5/F8_run_vs_run_final.json` |
| C5-claims | recompute R@5 and MRR; hash recipe; Gate 3 reconcile; handoff rewrite | | | Config hash: no recipe exists in the repo, so the claim `3b8b25d6…` is withdrawn; `config_pins.json` is the replacement. Gate 3 now measured: verified true, complete false, 21 filled. Handoff rewrite: `STATE_FROM_RESULTS.md` (old figures marked superseded). **R@5 and MRR NOT recomputed** (the scorer needs the live chunk ids; the rankings are saved by content hash only) | |
| C6 | independent reproduction | `scripts/reproduce.sh` in two fresh clones, separate `HOME` | same `results.json` hash | both `bf2d1cf072dc5f211a50b9f162f9881550f32103a90c39a0c81d2cd163537274`. Scope: decisions only (status, reasons, e2e values, chunk counts). Rankings are excluded because they differ (F8); this exclusion was decided after seeing the first two hashes differ (`7f05…` vs `f0fc…`, then `be71…` vs `f0f4…`, both because rankings differ). Refuses on a missing or changed private input | `C6/` |

## Findings logged, not fixed
1. **F8 (above):** rankings and returned top chunks are not reproducible across fresh rebuilds although every pass/fail decision is. Cause unknown.
2. `freeze_manifest.json` records `tune_live_sha256` `369da640…`; the file `live_tune.json` hashes to `c746b1b7…`. The file was changed after the freeze or the manifest is stale. Statuses in it still match the new run (0 changes).
3. Stage 8, to do not now: revoke the anon SELECT grants on `credit_ledger`, `audit_events` and `consent_records` (C3a). Review the other 30 grants without a policy (33 in all).
4. C2 uncovered code, 1955 of 4349 statements (`C2_uncovered_split.txt`): 510 unused or not on the API journey (verify tooling, schemas, boundary, exchange, grid, test mock), 931 worker and CLI paths, 514 error branches and other lines in covered modules. No CPD platform code lives in `rag_api`; that platform is the TypeScript app, outside this check.
5. Normal-mode retrieve was not exercised in C2 (evaluation mode only).
6. `0eb224e9` carried a peer's import-order reformat of `routers/documents.py` (no behaviour effect).

## ponytail-review over `b7035d11..HEAD`
Applied by hand in the skill's format (the skill's own run earlier was a stub). Cut: dead empty `REQUIRED` entries in `config_pins.py`, an unused `git hash-object` call in `f7_check.py`. Kept: `trace_opens.py` mode test (exercised unchanged by both clean-room runs). Net about -4 lines on the new code. Gates re-run: unit suite 948 passed before the last two cuts; `test_config_pins.py` 26 passed after.

## Closing pass, 2026-12-19 (five requested items only)

| # | item | result |
|---|---|---|
| 1 | `live_tune.json` provenance | **OPEN.** The file is not in git. Its mtime is 2026-12-17 10:55, the manifest's is 10:08, so it was rewritten after the manifest. A hash sweep of 15,755 json/jsonl files, all git blobs, dangling objects and session transcripts found no file hashing to `369da640…`. The old version is gone, so the tune comparison against it cannot be run. The manifest was NOT edited: it is untracked and nothing shows which side is wrong. Not searched: `~/.Trash` (permission denied), APFS snapshots. |
| 2 | F8 cause | **OPEN.** Tune only, two clean rooms per test, holdout not run. Baseline: 133 of 136 full rankings differ. Duplicates: 155 distinct content hashes among 161 child chunks (3 groups of 3 identical texts, different ordinals). The reordered candidates are not score ties (0 of 43 first-divergence pairs within 1e-3). In 106 cases the reranker input top 20 differs as a set, so the cause is upstream of the reranker: ties in the two search legs and in fusion broke on the random chunk id. **T1** tie break on content hash and ordinal (SQL legs, fusion by best position, `gate.pick` stable): 25 differ, top-20 set differs in 1, score drift 0. **T2** fixed batch order (reranker and embedder): 133 differ. **T3** torch 1 thread, deterministic algorithms: 133 differ. No test reaches identical rankings. T1 is the dominant cause; its 25 residual cases first diverge past position 20 in 24 cases, 16 of 25 at identical-text chunks, consistent with embedding batch noise (not tested; a T1+T2 combination was not run, per the stop rule). Decisions unchanged against the current `live_tune.json` in all three tests (0 of 136). Patches and outputs: `C5/F8_factors/`. First T3 room 1 attempt died on a Supabase `ReadTimeout` while creating the fixture user, before any patched code ran; rerun once. |
| 3 | R@5 and MRR on tune | R@5 **0.9706** (claim 0.971, match), R@10 0.9853. MRR@10 **0.8945** in room 1 (claim 0.895, match) and **0.9008** in room 2 (differs; rankings differ, F8). 119 of 119 answerable cases scored, 0 lost. Script `r5_mrr.py`, output `C5/r5_mrr_before_fix.jsonl`. Holdout not computed. |
| 4 | C6 | F8 open, so criteria unchanged and no rerun. The existing result stands: `results.json` (decisions only) hashes identically in two fresh clean rooms; rankings are excluded. Whether to accept that is the owner's Amendment 2 decision. |
| 5 | ponytail-review | Ran through the skill (subagent), partial coverage, net -52 lines possible. Not applied, each named: `config_pins.py` REQUIRED/NaN checks (kept: they answer the audit's fail-open finding, and `--write` would otherwise pin an empty file); `settings.py` duplicate finite check (kept: fails at start, not per request); lazy imports in `snapshots.py` (kept: needed for the image, F6); `live_check.py` up/down and duplicate fixture code (open, ~23 lines, a harness-only cut); `c1_map.py` hardcoded routes and `reproduce.sh` inline psql (open, ~9 lines). |

Tag `system-check-passed`: **not created**. Nothing pushed in this pass.

## Final pass, 2026-12-19 (items 1 to 5)

| # | item | result |
|---|---|---|
| 1 | Amendment 2 | Committed `d4313473` before any run. **Not used:** rankings were fully identical. |
| 2 | T1 + T2, two clean rooms, tune only | **PASS.** 0 of 136 full rankings and 0 of 136 returned top lists differ; 0 decision differences; no residue to report by document or page (`C5/F8_final/T1_T2_rooms.json`). T1 (commit `1a7d99ea`): content hash and ordinal break ties in the lexical and arctic vector legs, fusion breaks ties on best (position, leg), `gate.pick` keeps candidate order. T2 (commit `f221062c`): reduced the T1 residue from 25 cases to 0, so committed: the embed worker batches texts in text order and the reranker scores in a fixed batch order. Limit: the other five vector search functions (mock, bge-m3, qwen3, e5, harrier) still break ties on chunk id; only the frozen index is covered. |
| 3 | R@5 and MRR, both rooms, final code | Both fresh rooms (`rep3`, `rep4`): R@5 **0.9706**, R@10 0.9853, MRR@10 **0.8993**, 119 of 119 scored. Claimed 0.971 / 0.895: R@5 matches; MRR is 0.0043 higher. The earlier 0.8945 and 0.9008 came from unstable rankings (F8). Holdout not computed. |
| 4 | Frozen file | `369da640…` is **unrecoverable**: `live_tune.json` was rewritten at 10:55 on 2026-12-17, after the 10:08 manifest; no copy exists in git, the scratch tree, git objects or the session store (hash sweep of 15,755 files). The owner's Trash and snapshot check: I could not read `~/.Trash` and `tmutil` lists only OS-update snapshots; I took the owner's stated condition as met. Baseline v2 `baseline_v2/live_tune.json` sha256 `1ae62047590ffa47a27f51a4d31b773ae7f1590c95589fff6a5840ffcf91de15`, identical from both C6 rooms and from the T1+T2 test room; tracked in git (`92d3da1c`); manifest updated in its own commit (`fbf6b0fe`). Holdout not replayed. |
| 5 | C6 | **PASS.** Two fresh clones, separate `HOME`, `results.json` with rankings and tune metrics: both sha256 `0ce5dc89c2a8aa94be52f32ce3ab437c0ec7e89cd19ed7f7b5d986cb7930b11a`. This run used `SPLITS=tune`, so the holdout was not replayed and the hash differs from the earlier `bf2d1cf…` (which included holdout decisions). `C6/results_final.json`. |

Tune figures, old against v2:

| figure | old claim (original freeze, unverifiable) | baseline v2 |
|---|---|---|
| answerable coverage | 104/119 | 104/119 |
| unanswerable false passes | 2/17 | 2/17 (v1-0120, v1-0122) |
| R@5 | 0.971 | 0.9706 |
| MRR@10 | 0.895 | 0.8993 |

Unit suite on the final code: 981 passed, 15 skipped, 3 xfailed. `ponytail-review` ran through the skill over `71b9d733..HEAD` (net -1 applied: the rankings echo; -4 more possible, kept: the best-position dict in fusion, the migration restating two function bodies, the reranker scatter, the duplicate skip block in tests).

## Close pass, 2026-12-19 (`rag-closed`)

**1. Owner confirmation.** The owner was asked to run `find ~/.Trash -type f -size +100k -exec shasum -a 256 {} + | grep ^369da640` and answered **"No match"**. The frozen file is 762 KB, above the size filter. Claude cannot read `~/.Trash`, so this rests on the owner's answer. `369da640…` stays unrecoverable; baseline v2 stands.

**2. The 15 skips** (placeholder keys, no stack). All 15 are **old**: each file and its skip marker exist at the pre-check commit `b7035d11`, and no diff line adds one.

| file | skips | reason |
|---|---|---|
| `test_ingest_integration.py` | 4 | needs the local Supabase stack |
| `test_forms_integration.py` | 2 | needs the local stack |
| `test_two_org_isolation.py` | 1 | needs the local stack |
| `test_event_source.py` | 3 | needs the local stack |
| `test_snapshot.py` | 5 | needs the local stack and the private HKCP form |

In the first clean-room suite run, 2 other tests skipped (`test_fill_docx.py`, `test_schemas.py`): the private form contract and test dossier were not among the private inputs. Both are now pinned there (`39d2ca31`). The second room, with the two files copied into its untracked `scratch-demo` before the suite step: **1013 passed, 0 skipped, 3 xfailed**. The first room: 1011 passed, 2 skipped, 3 xfailed. Every skip is named in the README.

**3. Tie break (G1).** Migration `20261219000000` (`1cdd7902`) applies the T1 tie break to the other five vector search functions. Two clean rooms: all 136 tune query rankings identical for each of the **six** functions (0 differ). Tune results are **byte identical** to baseline v2 in both rooms (sha256 `1ae62047…`). Limits: the mock, qwen3 and e5 indexes are still pinned to `hier-v1` and hold no chunks on this corpus, so `rank_all.py` filled those three tables with their own model's vectors on the disposable database; whether any query hit an exact tie was not measured. The first attempt stopped on that empty index (holdout not yet run) and was rerun after `a9cb5678`.

**4. Holdout (G2), replayed once on the final code.** Unanswerable false passes **0 of 9**, answerable coverage **40 of 51**. Earlier figures: 0 of 9 and 40 of 51. No decision, threshold or fix is based on it.

`ponytail-review` ran over `fffde4f6..HEAD`: net 0 applied; -2 possible and kept (`rank_all.py` posts the RPC itself; it is the script that produced the evidence).
