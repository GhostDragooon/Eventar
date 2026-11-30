# B9-S2-A retrieval evaluation scaffold, metric register, runner

STATUS: DONE (2026-11-30, committed on `main` 2026-11-30, not pushed)

Changed (all new): `services/rag_api/evaluation/` (`__init__.py`, `schema.py`, `pipelines.py`, `runner.py`, `metrics/__init__.py`, `metrics/registry.py`, four `cases/*/.gitkeep`); `services/rag_api/tests/test_case_schema.py`, `test_metrics.py`, `test_runner.py`; this file.

Tests added: the three files above. First run failed at import, before the code existed [X]. Mutations: 17 guards broken one at a time; 16 killed. The survivor was a redundant file-suffix check (the file-name check already refuses those files), so it was deleted [X].

Python gates: pytest 146 passed / 0 failed / 1 skipped (the integration test; no database in this card) [X]
Gates: tsc 0 · eslint 0 errors, 11 warnings · vitest 248 files passed, 67 skipped; 2431 tests passed, 723 skipped (unflagged) · build 0 · test:rls: not part of this card [X]

Live check: real CLI, one temporary case in `cases/development/`, then removed: empty partition exit 1; matching trace exit 0 with report; `stored_text_matches false` exit 1 with report and `blocking_failures`; missing `--traces` exit 1 [X]. Default `--out` resolves to `<repo>/scratch-demo/rag-eval/` [X].

Reviews: dev lens and user lens, separate agents. No blocker. Fixed after review, test-first [X]:
- A blocking failure now names the metric and the cases on stderr.
- Every non-hidden entry in a partition must be a case file (`.JSON`, `.bak` and subfolders were skipped silently).
- Trace errors and mixed `dataset_version` errors name the trace or files.
- An unwritable `--out` exits 1 with a message, not a traceback.
- `--help` points to the case format.

Deviations from the card, and why (veto-able):
1. Argument errors exit 1, as B9-S2-C states (argparse default is 2).
2. Tighter validation: a quote needs 20 characters after whitespace is normalised ("e" plus 19 spaces matched almost any chunk); `question` is non-blank; `unanswerable_basis` needs 3 distinct non-blank terms.
3. `main()` takes `cases_root` so tests use a temporary folder. The CLI has no such flag.

Open questions for Ivan: a case with `review_status: "rejected"` is still scored, and the report does not say so. Recommend: exclude rejected cases and report their count.
Needs from other cards: B9-S2-B supplies the cases.
Executor: Claude Sonnet 5.5, Claude Code
Committed: 2026-11-30 on `main`, not pushed.
Fixtures created: none left (the temporary case file was removed).
Suggested commit message: `feat(rag): B9-S2-A retrieval evaluation scaffold, metrics and stub runner`
