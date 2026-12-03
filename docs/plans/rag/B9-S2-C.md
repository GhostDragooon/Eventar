# B9-S2-C field model and field metrics

STATUS: DONE (2026-12-03). Reviewed by two separate agents, fixes applied test-first. Not committed.

Changed (all new): `services/rag_api/src/rag_api/forms/{__init__,models}.py`; `services/rag_api/evaluation/forms/{__init__,metrics,runner}.py`; `services/rag_api/evaluation/forms/gold/.gitkeep`; `services/rag_api/tests/test_form_{models,metrics,runner}.py`; this file. No database, template file, package or migration was touched.

Tests added: the three files above, 131 tests. First run failed at import before any code existed [X]. Mutations: 43 mutants after the review fixes (36 original guards plus the new ones) (match rule, IoU edge, tie order, each of the four map attributes, condition rule, coverage/support/verbatim counting, every model validator, runner name/version/extra-file/fill_method checks, blocking threshold, default `--out` depth); 0 survivors on the final run. Earlier survivors: 1 equivalent (`w <= 0` vs `w < 0`), 1 real gap closed with a test (verbatim between 0.5 and 1.0 must still exit 1), 1 dead branch removed (per-template null-last sort; deviation 1) [X].

Python gates: pytest 277 passed / 0 failed / 1 skipped (the S2-A integration test; no database here) [X]
Gates: tsc 0 · eslint 0 errors, 11 warnings · vitest (unflagged) 252 files passed, 67 skipped; 2479 tests passed, 780 skipped · next build 0 · `check:ui-colours`, `check:ui-primitives` pass, `check:ui-units` pass (54 px, baseline 55) · `test:rls` not part of this card [X]. The TypeScript gates ran in the shared tree, which holds peer edits (`components/auth/*`); the card changed no TypeScript, so they prove only that the tree compiles and builds as it stands. They ran before the review fixes; the fixes touched Python files only, and pytest was rerun after each.

Live check: real CLI on one gold and one predicted map in the scratchpad: `--validate-only` printed `OK: 1 gold file valid (dataset_version v1)`, exit 0; full run printed the summary line and the report path, exit 0, numbers 0.5 / 0.5 / 0.5 / 1.0 / 1.0 as hand-computed; `--help` and a wrong `--predicted` folder re-read after the review fixes; the committed empty `gold/` gives `no gold file`, exit 1; missing `--predicted` exit 1; default `--out` resolved to `<repo>/scratch-demo/rag-eval/forms-<UTC>.json` (file removed afterwards) [X].

Reviews: dev lens and user lens, separate agents. No BLOCKER, no MAJOR from the dev lens; no BLOCKER from the user lens (six MAJOR message gaps). Fixed after review, test-first [X]:
- Every file error now starts `gold/<name>` or `predicted/<name>`; a wrong `--gold` or `--predicted` folder says `is not a folder`; ignored files (`.JSON`, `.json.txt`) are listed in the "no file" errors; the fill_method/page_count error gives both values; pydantic's `Value error,` and dummy `file:` prefixes are gone; argument errors add `Run with --help for usage.`
- Success prints a one-line summary before the report path (`citation_verbatim n/a (no predicted citations)` when nothing was checked); `--validate-only` prints `OK: N gold files valid (dataset_version v)`; a blocking failure prints `FAIL: citation_verbatim 0.67 (must be 1.0). The report is written to <path>.`; `--help` has per-option help and the file rules.
- Models are strict: `"page": "1"`, `true`, `1.0`, `Infinity` and `NaN` are rejected (they were accepted).
- IoU is rounded to 9 places, so an exact 0.5, or a mathematical tie, cannot land on the wrong side through float noise.
- Test gaps closed: coverage with renamed predicted keys; vacuous assertions removed.
Not done, parked (all wording or warnings, none changes a number): name the field_key next to `fields.0` / `citations.0` in schema errors; detect a gold file in the predicted folder and say so; a stderr note for ignored subfolders and for gold files not `approved`; list the failing citations in the FAIL line; ignore a directory named `*.json` instead of failing on it (fail-visible today); one-second resolution of the default `--out` name (mandated by the card).

Deviations from the card, and why (veto-able):
1. `per_template` sorts by `field_map_accuracy` alone; ties stay in hash order because the input is hash-ordered and the sort is stable. The card adds "null last"; a per-template accuracy is never null because a map must have at least one field, so that branch could not be reached or tested.
2. All invalid files are reported in one run (one line each), not only the first.
3. stdout is a summary line, then the report path as the last line (the card names only the file); `--validate-only` prints `OK: ...` instead of a bare count.
4. Models use `strict=True`, stricter than the card's type list (it names no coercion rule).

Open questions for Ivan: none new. `GoldMap.expected_citations` is checked only for field membership, as the card says; whether the quote appears in the rule file is B9-S2-D's job.
Needs from other cards: B9-S2-D supplies the gold maps; B9-F2-A produces the predicted maps.
Executor: Claude Sonnet 5.5, Claude Code
Fixtures created: none (temporary files lived in the scratchpad only).
Suggested commit message: `feat(rag): B9-S2-C form field models, field metrics and forms evaluation runner`
