# B9-F2-A template extraction and staff command line

STATUS: DONE (2026-12-03). Reviewed by two separate agents, fixes applied test-first. Committed locally, not pushed.

Changed (all new unless marked): `services/rag_api/src/rag_api/forms/{extract,grid}.py`; `services/rag_api/src/rag_api/worker/{__init__,forms}.py`; `services/rag_api/tests/test_forms_{extract,cli,integration}.py`; `services/rag_api/pyproject.toml` and `uv.lock` (edited: `pypdf>=7.2,<8`; dev `reportlab>=5.1.3`; group `forms-tools` = `pillow>=13.0.0`, `pypdfium2>=5.15.2`); `services/rag_api/README.md` (edited: section "Forms"); this file. No TypeScript, migration or template file was touched.

Python gates: `uv run pytest -q` with the local stack env: 370 passed / 0 failed / 0 skipped, so the S2-A and F2-A integration tests ran. `uv run --group forms-tools pytest -q`: 370 passed. Import-boundary and no-kmeans tests pass [X].
Gates (TypeScript, run in a detached worktree at `726db46`, because the shared tree holds the B9-F3-A session's uncommitted edits; this card changed no TypeScript): tsc 0 · eslint 0 errors, 11 warnings · vitest (unflagged) 252 files passed, 67 skipped; 2479 tests passed, 780 skipped · next build 0 · `check:ui-sizes`, `check:ui-colours`, `check:ui-primitives`, `check:ui-units` pass (54 px, baseline 55) · `test:rls` not part of this card [X]. They ran before the review fixes; the fixes touched Python and README only.

Tests added: 52 CLI, 39 extract, 1 integration. Mutations: about 71 mutants over `extract.py` and `worker/forms.py` (flag constants, rect rule, key derivation, warning dedup, each exit code, register step guards, the unlink/retire/show shaping, the hardening added after review). Final run: 0 survivors except one known equivalent: the defensive `len(reader.pages)` line in `_open`. Probes of broken page trees and of lenient pypdf found no file that reaches it, so it cannot be tested; it stays as a one-line guard [X]. Earlier survivors, all closed with tests: read-only checkbox, link annotation, blank body or version, unsorted `show` output, review kind, `--spec` message, link-read failure.

Live check: real CLI by hand, no database: `extract` on a generated PDF with an empty environment (map written; radio group warned on stderr, exit 0); `show` with no environment prints `SUPABASE_URL is not set...`, exit 1; a bad UUID exits 1 with the usage hint; `grid` wrote a 600x800 PNG (viewed: lines every 36 points, labels readable). The database commands ran for real in `test_forms_integration.py` against the local stack: register, approve-document, show, review, approve, a superseding second form, unlink (second run exits 3), retire (second run exits 3). After the run, psql shows 0 `b9f2a-*` organisations, bodies, staff and auth users [X].

Reviews: dev lens and user lens, separate agents. No BLOCKER from either. Fixed after review, test-first [X]:
- `extract --out` equal to `--pdf` or `--spec` is refused (it overwrote the PDF).
- A hostile or damaged file (non-dictionary annotation, non-dictionary parent, a name-valued `/Ff`, a parent loop) gives `unreadable_pdf`, not a traceback. A blank field name is skipped with `unsupported_field`. pypdf's own log lines are silenced; each `ExtractError` message now says what to do.
- A 200 answer with a non-JSON body, a null template id, or a non-list `unlink` answer exits 3. `superseded_form` ids are sorted. Spec and map files are read and written as UTF-8. The not-authorised message says to sign in again.
- Integration teardown: each step runs even when an earlier one failed, then every table (including form, approval, relationship rows, staff and the auth user) is queried to prove none remain.
- README: how to get the token; the edit-before-register rules (`needs_citation`, field types, all 19 value sources); what a warning means; the overlay spec keys; crop box and rotation limits; exit-code actions; the `superseded_form` line; which draft to approve; a restore is a new review, not an undo.

Not done, parked (none changes a number or a database row): `Rect` is not bounds-checked against the page (model rule from B9-S2-C; the fill engine checks it); `show` prints no PDF hash, so two publisher files with the same name look alike (card fixes the `show` shape); `unlink` prints null file names if a returned id was not in the pre-read (visible, not marked); argparse errors exit 1 before the auth step, so an unauthorised caller with a malformed argument gets 1 not 2 (the card lists argument errors as exit 1); blank `--reason` and `--basis` reach the database (card says so for `retire`); `grid` has no size cap on a hostile MediaBox.

Deviations from the card, and why (veto-able):
1. Each `ExtractError` message adds a sentence after the code (the code stays first). The card prints the code only.
2. `extract` refuses `--out` equal to an input file (card silent).
3. The not-authorised message is longer than the card's bare text (the exit code is unchanged).
4. Version floors in `pyproject.toml` equal the locked versions (card gives only `pypdf>=7.2,<8`).

Open questions for Ivan: how staff get a `RAG_STAFF_JWT` outside tests. The README tells them to sign in to Supabase auth and copy the token, but no staff sign-in route that returns a token exists in the repo (production staff sign in by magic link). This blocks real staff use of every database command, not the tests.
Needs from other cards: B9-F3-A reads the same overlay rect and crop-box rule (README states it from that session's uncommitted code); B9-S2-D supplies gold maps to compare with `extract` output.
Executor: Claude Sonnet 5.5, Claude Code
Fixtures created: integration run only (`b9f2a-*` organisation, `B9F2A-*` body, one staff row, one auth user, form and document rows); all deleted by the test and re-checked by psql (0 left).
Suggested commit message: `feat(rag): B9-F2-A form template extraction, grid tool and staff forms command line`
