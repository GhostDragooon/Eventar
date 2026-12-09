# Handoff 2026-12-09: RAG foundation prompt triage (fork) and the S3-A/S3-B leftovers

Session task: a forked session received a pasted prompt, "Eventar RAG — Start foundation", asking for the B9 Stage 1 foundation: a Decisions Log entry, the service skeleton, the schema with RLS, JWT and import-boundary tests, and 10 to 15 eval seed cases. Discovery showed Stage 1 was already built. Ivan approved a plan that covers only the real gap (the B9-S2-B seed) plus re-verification. The work was then handed to the session [B9 RAG: verify Stage 1, seed eval cases (S2-B)] (`local_ea771c48-3d2a-42b5-9ee0-ad32a9e1cc47`). This fork made no commits of its own apart from this handoff.

## §0 Ivan's action list

**STATUS:** `origin/main` = `2d123d9` (the R4 Stage 3 cards). Local `HEAD` is ahead of it (`cf30ec7`, the agenda picks, not pushed). The S3-A and S3-B child sessions both show **failed** (last active 2026-12-07 20:49) and left uncommitted files in the shared tree (listed below). Their migration `20261208100000` **is applied to the local DB**, not to Seoul. Nothing deployed.

**Decide (recommendation first)**
1. **S3-A and S3-B leftovers.** Recommend: one verification pass on the leftover files. If the gates pass, commit them as the S3-A and S3-B cards. Redo only what fails. Restarting from zero throws away 1,648 lines that may already be correct. Not verified by me: whether any of their tests pass.
2. **Where the rest of Stage 3 runs.** S3-C to S3-E are waiting on S3-A and S3-B. The same session that wrote the cards (`local_ea771c48`) has the context.

**Execute (only you), in order**
1. Archive this fork (sidebar, right-click). The app offered no archive action from inside it.
2. Say "push" for any new local commit. A push go does not carry across sessions.

**Queued for Claude (no ruling needed)**
- Verify the leftovers. From `services/rag_api/`, run `uv run pytest -m "not integration and not corpus"`, then the integration tests. Then run `pnpm test:rls` alone, scoped to `tests/rls/rag_stage3.rls.test.ts` (no other heavy gate at the same time). Count `credit_ledger` before and after, report the delta, and never delete rows.
- Check that the leftover migration matches the proven spec in card B9-S3-A (R4 in `2026-08-29-rag-execution-plan.md`) before committing it.

**Other sessions (linked, state at handoff time)**

| Session | Id | State |
|---|---|---|
| B9 RAG: verify Stage 1, seed eval cases (S2-B) | `local_ea771c48-3d2a-42b5-9ee0-ad32a9e1cc47` | idle |
| B9-S3-A: Stage 3 schema migration + RLS test | `local_24977d80-9717-4149-ae31-d366c3d48837` | failed |
| B9-S3-B: PDF parser + hierarchical chunker | `local_dd325b6f-0f53-4442-9399-eb5d13ceb0c8` | failed |
| Modern web guidance review (and its fork) | `local_bebf5e14-…`, `local_fb140601-…` | working |

## What this fork found (checked 2026-12-07 against the repo)

| Prompt item | Repo state at the time |
|---|---|
| Decisions Log entry | Already there as Q53 (RAG adopted as B9) and Q55 (form fill first). Q53's own status line said "no B9 code exists yet", which is stale. |
| Service skeleton | Already there: `services/rag_api/` (FastAPI `/health` and `/whoami`, worker, Dockerfile, CI `rag-api.yml`). |
| Stage 1 schema | Already there: eight `20261117*_rag_*` migrations, 15 tables, the `vector` extension in schema `extensions`; on Seoul since 2026-11-21. |
| Two-tenant RLS | Already there: `tests/rls/rag_read_scope.rls.test.ts` and `rag_audited_table_writes.rls.test.ts` (prefix `B9S1A`), plus Python `test_two_org_isolation.py`. |
| Privileged client boundary | Already there: `rag_api/privileged/`, AST scanner `boundary.py`, `test_import_boundary.py`. |
| JWT path | Already real, not a stub: `auth/tokens.py` (PyJWT, JWKS, ES256 or RS256, audience `authenticated`, issuer check, required `exp` and `sub`). |
| Eval seed | The only gap. Card B9-S2-B. Done since as `382c821`; Ivan approved the cases (`ce24c21`) and the manifest metadata (`9fe22f2`). |

**Conflicts between the prompt and the repo documents (the documents won):**
1. The prompt names `RAG_building_guideline_v0.4.txt`. The repo governs with `2026-08-29-rag-guideline-v0.5.2.md` plus its v0.5.3 block, and the execution plan `2026-08-29-rag-execution-plan.md`. `Eventar_RAG_Revised_Proposal_v1.1.txt` was not found anywhere.
2. The prompt asks for 10 to 15 cases. Card B9-S2-B fixes 24 (12 narrative, 4 table, 4 multi-section, 4 unanswerable).
3. The card forbids the agent from downloading sources. Ivan overrode that rule on 2026-12-07 ("You download them") for that run only, limited to official HKCP, MCHK and HKAM sites.

## Uncommitted files left by the failed S3 sessions (not touched by this fork)
- `supabase/migrations/20261208100000_rag_stage3_lexical_and_jobs.sql` (436 lines). Applied locally.
- `tests/rls/rag_stage3.rls.test.ts` (416 lines).
- `services/rag_api/src/rag_api/parsers/pdf.py` (235 lines), `chunkers/hierarchical.py` (200), `versions.py` (8), and their `__init__.py` files.
- `services/rag_api/tests/test_parser_pdf.py` (154 lines), `tests/test_chunker.py` (199).
- `services/rag_api/pyproject.toml`: one hunk adding the pytest marker `corpus: needs PDFs in scratch-demo/rag-corpus/`.
- Autoharness lock and session files under several `.claude/autoharness/` folders. These are tool state, not work.

## Facts worth keeping
- **Check the repo before building from a pasted prompt.** This prompt described work that was already done and live on Seoul. A fresh build would have duplicated 15 tables.
- **A failed child session can leave a migration applied locally.** `supabase migration list --local` shows it, and `git status` shows the file as untracked. Check both before anyone writes a new migration with a nearby timestamp.
- **The archive action was not available from inside a fork.** The user archives from the sidebar.

## Closing steps, what ran
- **Repo graph:** see the last line.
- **Vault note:** a dated entry was appended to `20 — Roadmap/B9 S2-B — Corpus and Seed Cases (2026-12-07).md`. The note already exists, so no merge was needed.
- **Vault graph:** `graphify cluster-only .` in the vault folder.

Closing: repo graph done (2026-12-09) · vault note done (20 — Roadmap/B9 S2-B — Corpus and Seed Cases (2026-12-07).md) · vault graph done (2026-12-09)
