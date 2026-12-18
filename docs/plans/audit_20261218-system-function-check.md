# Audit 2026-12-18: system function check, Part 2 (claims, clean room)

Base: pushed `origin/rag-build` at `b7035d11`. Part 1 (leak scan of graph output and handoff) is the addendum already in `b7035d11`; I found no separate Part 1 commit and audited from the pushed head.
Clean room: fresh clone, `HOME` and working directory changed, `uv sync --frozen`, a fresh Supabase stack (`project_id` changed to `cleanroom` in the clone only, so no volume is shared), 212 migrations from empty. Ollama `llama3.2:3b` and the Hugging Face cache were shared (no download). Private inputs (corpus PDFs, form, dossiers, cases-private) were copied by hash.

## Fix commits (all on `rag-build`, local until pushed)
| Hash | Fix | Why it qualified |
|---|---|---|
| `b3cb822d` | Migration `20261217010000` guard accepts `draft` as well as `evaluating` | `supabase start` from empty stopped at this migration (assertion on 0 rows) |
| `b2b03dad` | `uv.lock` lists `docx2pdf` (forms-tools group) | lock was stale; `uv run` rewrote it |
| `584113cf` | `seed.sql` re-asserts the revoke on `event_application_snapshots` | on a stack built from empty, `authenticated` and `service_role` could INSERT/UPDATE/DELETE the "immutable" snapshot table (direct write reached the NOT NULL check, not 42501) |
| `0eb224e9` | `RAG_RERANK_MIN_SCORE=nan` refused at start; a NaN top score abstains | `nan` passed the start guard and disabled LOW_CONFIDENCE for every query |
ponytail-review ran: net 0 lines. Affected checks rerun: unit tests (new tests fail on old code: 4 failed, pass on new), reverse-order rollback cycle, grants before/after seed, 48 vacuity probes, full suite 984 passed.

## Table: claim or check, command, result, evidence
| # | Claim or check | Command | Result | Evidence |
|---|---|---|---|---|
| 1 | 196 cases: 136 tune, 60 holdout; 26 unanswerable (17/9); 4 rejected ids absent; 0137, 0148 in tune | count `cases_v1_frozen.jsonl` | holds | 119+17, 51+9; sha equals `freeze_manifest` `43e8f286…` |
| 2 | Upper bounds 0.326 (2/17), 0.283 (0/9) | exact binomial | holds | 0.326, 0.283 |
| 3 | Corpus files equal manifest | sha256 of 5 files, original and clean copy | holds | 5/5 and 5/5 |
| 4 | Form hash equals manifest; 6 contract/rules/mapping hashes in handoff | `shasum -a 256` | holds | `f7ab8dc2`, `9a7e8d2d`, `548d4232`, `a9cfd4a4`, `dc8f7288`, `9c42a6e8`, `7b81c509` |
| 5 | Frozen component files at `f3062963` match manifest | `git show` + sha | holds | 5/5 found |
| 6 | Config hash `3b8b25d6…` | recompute | **unproven** | recipe is not in the repo; 3 candidate recipes did not reproduce it |
| 7 | Reranker and embedder pins | list HF snapshot dirs | holds | 4/4 snapshot dir names equal pinned commits (per-file hashes in scratch `reranker_pins.json` not re-checked) |
| 8 | FROZEN-CODE hashes of both dossiers | `git show 454d843a:` + sha | holds | 8/8 at commit; 3 files since changed (expected) |
| 9 | Suite "981 passed, 3 xfailed, 0 failed, no deselects" | `pytest` in clean room | **holds only with two hand-made DB fixtures** | from empty: 975 passed, 5 failed (F5). With fixtures: 980 passed, 2 skipped (scratch files), 3 xfailed = 981 + the later leak test. After my fixes: 984 passed, 2 skipped, 3 xfailed |
| 10 | Migrations from empty | `supabase start` | **failed before fix**, 212 applied after `b3cb822d` | F2 |
| 11 | Each rollback and re-apply | 7 downs in reverse, 9 ups, `pg_dump --schema-only` diff | holds | schema identical except the seed-grant diff, which led to `584113cf`. Row backfill rollback (`…030000`) ran on 0 rows: not exercised |
| 12 | Tune: 136 cases, 2/17 false passes (v1-0120, v1-0122), coverage 104/119 | `live_check.py tune` | **holds only with the reviewed table store** | without `rag-store/canonical`: 167 chunks, 9 status changes, score drift. With it: 208 chunks, 0 status or reason changes, 2 false passes, 104/119 (F7). 9 cases differ in score values (max 4.95), not in status |
| 13 | Holdout run once, 0/9 false passes, 40/51 coverage | replay once | statuses identical | 60 cases, 0 status or reason changes, 40/51, 0/9. 4 cases differ in score values (max 2.90). R@5, MRR not recomputed. No decision made from it. One earlier attempt (without the canonical store) was aborted unread and discarded |
| 14 | Tune byte-identical across `LC_ALL`, `TZ`, cwd, threads | two runs (C/UTC/8 threads against en_US/HKT/1 thread/cwd `/`) | holds | JSON equal excluding `ms`; 0 score bit differences |
| 15 | `make e2e-hkcp`, both events, byte-identical | 3 inputs x 2 environments | holds | `filled*.docx` and `report.json` sha equal A and B for each; Christmas DOCX equals stored `out-record` and `out-final`; holdout equals stored `out-record` |
| 16 | Answer keys: Christmas 20 right 0 wrong, verified, complete; holdout 25 right 0 wrong, E01 blank, incomplete | compare `report.json` to `answer_key.json` | holds | 20/20 and 25/26; blank, none and org fields left blank. Answer key's own `expected_run` still says complete for the holdout (stale text) |
| 17 | Snapshot regenerates byte for byte | create once, regenerate 2x in each of 3 environments | holds | 6 regenerations equal stored `output_sha256`; drift `[]` |
| 18 | Only contracted fields changed in the DOCX | independent lxml diff | holds | 4 outputs: other zip parts identical, cells outside the contract identical, changed fields equal filled fields |
| 19 | Refusals | 10 probes | holds | remote and LAN Ollama refused; localhost URL, hosted URL without `RAG_ENV`, http in production, missing key refused; a changed valid form gives rc 1 and UNVERIFIED |
| 20 | Vacuity audit | `vacuity.py`, 48 probes | 46 catch, 2 alone vacuous | see section below |
| 21 | G4-12 scope fails closed; G4-4a, G4-4d | direct calls | confirmed | the 3 named queries return OUT_OF_SCOPE; 2027 passes scope and fails key check; `1.5` is a key |
| 22 | G4-13 NaN minimum passes the guard | start with `nan` | confirmed and **fixed** `0eb224e9` | |
| 23 | G4-14: deleting `Venue:` moves 21 to 16 filled | rerun on the test source | **not reproduced** | 21 to 20 (only venue) |
| 24 | Gate 3 timing "4.5 to 10.5 minutes" | e2e runs | environment-dependent | six e2e runs finished in under 100 s here |
| 25 | HKAM commit changes no core code | `git show --stat fe6ed86c` | holds | 2 files, 32 lines, config and one test |
| 26 | 6 migrations since `fed22e3a`; tag not pushed | git | holds | 6; tag `31a8546f` local only |
| 27 | Leak addendum: 2,412 tracked graph files | `git ls-tree` at `31a8546f` | **off by one** | 2,411. The 8-word leak test passes in the clean room |
| 28 | "Excluded from the install" (parse, verify, embed groups) | `uv sync --frozen --no-dev` | holds, but the image cannot start | 27 packages, none of docling, torch, hypothesis; `import rag_api.main` fails (F6) |
| 29 | Supply chain | `uv audit --frozen` (`uv pip audit` does not exist in uv 0.13) | no known vulnerabilities | 136 packages; per group: corpus 4, embed 46, forms-tools 15, parse 117, verify 2, dev 9 |
| 30 | Licenses, parse and verify groups | installed metadata | no GPL or AGPL | parse (113 installed of 116; 3 platform-only not installed): MIT, BSD, Apache, MPL-2.0 (certifi, tqdm), PSF, MIT-CMU, ISC. verify: hypothesis MPL-2.0, sortedcontainers Apache-2.0 |
| 31 | Clean-room follow of README and handoff | `uv sync`, then run | **fails as written** | F1, F7 |

## Vacuity audit (check, broken input, result)
Caught (46): text render (nothing written, one value removed, wrong blank raster hash); placement (two values swapped); `complete` vs `verified` (record without a key, wrong manifest hash, `--no-render`, stale `filled.docx` removed); scope (5 out-of-scope queries, empty documents config); span (absent key, `13.2` vs `3.2`, a year, key beyond top 5); reranker minimum (low score, NaN score and NaN minimum after the fix, missing minimum, `abc`); capacity (contract 3 lines too large); snapshot hash (altered record, altered output hash, different bytes, changed rules version, empty hash).
**Passed a broken input (2):**
1. `capacity_matches_the_form` passes when the `capacity` key is deleted from a contract field. Covered in practice by the contract hash in the manifest check. Logged.
2. `scope.check_keys` passes every query when `key_patterns` in `scope_v1.json` is emptied. Nothing at run time pins that file's hash. Logged.
Before the fix, 3 more were vacuous (NaN minimum, inf minimum accepted, NaN score).

## Findings
- **F1** README and `make e2e-hkcp` say `uv sync`; the tests and e2e need `--group corpus --group parse --group verify --group forms-tools`. Collection fails with 16 errors otherwise. Logged.
- **F2** replay from empty broken at `20261217010000`. Fixed `b3cb822d`.
- **F3** stale `uv.lock`. Fixed `b2b03dad`.
- **F4** seed re-grants write on the snapshot table. Fixed `584113cf`.
- **F5** 5 integration tests (`test_event_source` 3, `test_snapshot` 2) need an existing `organiser_admin` staff row and the dev database's HKCP body id `f2477ea5…` (a hard-coded constant). From empty they fail, so the snapshot claim cannot be proven from empty without hand fixtures. Logged.
- **F6** The Dockerfile image (`uv sync --frozen --no-dev`) cannot import `rag_api.main` (`pdfplumber` missing: the snapshot router imports `forms.e2e`). `.dockerignore` also does not exclude `forms-private/`, `dossiers-private/`, `evaluation/cases-private/`, so `COPY . .` would put private files in the image. Logged (Stage 8 deploy item).
- **F7** The frozen tune and holdout results depend on `scratch-demo/rag-store/canonical/` (3 reviewed table extractions, a symlink to `scratch-demo/rag-canonical/`). No README or handoff names it. Without it the same code gives 167 chunks and different results. The tune and holdout scripts (`live_check.py`, `harness2.py`) are also untracked and hold absolute paths; I ran patched copies. Logged.
- **F8** Score values (not statuses) of 9 tune and 4 holdout cases differ from the original run even with the same chunk set. Cause not established (chunk id order or pool ties are candidates). Logged.

## Unproven claims
Config hash `3b8b25d6…`; R@5 0.971 / MRR 0.895 and 0.980 / 0.922 (rankings and statuses reproduced, metric not recomputed); "live API matched the emulation on 136 cases"; "each of the five tests fails against a mutant"; per-file reranker hashes; "17 right, 1 placement defect" and other claims about meaning (need a person); 3B model fragility G4-14 (not reproduced).

## Environment-dependent results
Run time of e2e; suite result depends on the staff row and body id (F5); tune and holdout results depend on the canonical store (F7); Ollama server thread count was not varied (client side only).

## Not tested
The UI, Word, and the checked-box glyph (`rendered_glyph: NOT VERIFIED`), as instructed. LibreOffice 26.8.3.1 render only. Production (Seoul) untouched. The stack is stopped: 0 containers, no `cleanroom` volumes.

Closing: repo graph not refreshed (audit only, no handoff) · vault note not written · vault graph not refreshed
