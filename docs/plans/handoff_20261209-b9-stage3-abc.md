# Handoff 2026-12-09: B9 Stage 3, cards S3-A, S3-B and S3-C

Session task: Ivan said "review the handoff and continue with the RAG building". The handoff was `handoff_20261209-rag-foundation-fork.md`. This session verified the S3-A and S3-B leftovers that two failed sessions left, committed them, then built card S3-C. S3-D and S3-E are next.

## §0 Ivan's action list

**STATUS:** `origin/main` = `49c5166` (it carries S3-A `b615628` and S3-B `ed17f4a`; a peer pushed them). Local `HEAD` = `24305f6` (S3-C), one commit ahead, not pushed. Migration `20261208100000` is applied to the local DB only, not to Seoul. Nothing deployed.

**Decide (recommendation first)**
1. **Duplicate versions under concurrent registration.** Recommend a one-line migration: `create unique index on public.document_versions (document_id, declared_version)`. Without it, two simultaneous `POST /documents` with the same file and label can both insert a version. The local table has 0 duplicates today (checked 2026-12-09). The route would answer 409 `CONFLICT` to the loser.
2. **S3-D next.** Recommend: start card B9-S3-D (`POST /retrieve`, retriever, gate, trace) in this session or a new one. The card is at `2026-08-29-rag-execution-plan.md` line ~1639.
3. **A re-registered date is dropped silently.** Re-registering with an `effective_from` when the stored version has none returns 200 and keeps no date. Recommend: decide this together with the open `set-effective-from` question (an audited path).
4. **The same PDF under two labels gives two indexed versions** with identical chunks, and nothing supersedes the older one. S3-D retrieval will return both. Recommend: refuse a second label for the same `source_sha256` (409), or let S3-D deduplicate by `content_sha256`.
5. **Veto-able choices 1 to 10** in `docs/plans/rag/B9-S3-C.md`. Kept against the dev lens: choice 3 (date reading) and choice 5 (exit 3 for any database error at claim).

**Execute (only you), in order**
1. Say "push" to push `24305f6`. A push go does not carry across sessions.
2. Seoul apply of `20261208100000` waits for your "migrate" go; it is Stage 3 schema, not needed by the app.

**Queued for Claude (no ruling needed)**
- S3-D, then S3-E, once Ivan says go (cards in R4 of the execution plan).
- Cap chunked uploads at the proxy at deploy (choice 9: a chunked body with no `Content-Length` is read in full).

**Other sessions**
- The peer that pushed `49c5166` (sweep A round 3) also left an unstaged `PROJECT_STATE.md` line about `b046b5e` and unstaged edits to `lib/forms/fillPdf.ts` and its test. This session did not stage or commit them.

## 1. What was done

### S3-A verified and committed (`b615628`)
- `supabase/migrations/20261208100000_rag_stage3_lexical_and_jobs.sql` is byte-identical to the spec `docs/plans/rag/B9-S3-A-schema-spec.sql`. 28 `rag_` functions exist locally.
- `pnpm test:rls` (local env, lock held, no other heavy gate): 780 of 782. **NOT CLEAN:** the 2 failures are 5 s timeouts in `tests/audit/chain.test.ts` and the `accrediting_body_rule_audit` test, the known `verify_audit_chain` timeouts on the large local audit table. `rag_stage3.rls.test.ts` passed; teardown left 0 rows.
- `credit_ledger` 1889 before, 1892 after (the RLS suite's ledger tests add rows; none deleted).

### S3-B verified and committed (`ed17f4a`)
- pypdf parser, hierarchical chunker, parse and chunk QC, `versions.py`. The corpus test now fails when a corpus file is missing (`len(present) == len(entries)`).

### S3-C built and committed (`24305f6`)
- `api.py` (shared auth, error handlers, 25 MiB limit before auth), `postgrest.py` (one SQLSTATE mapping for routes and worker), `routers/documents.py` (register, approve, enqueue, read, retry, cancel), `store.py` (content-addressed, fsync then rename), `worker/ingest.py` (claim to complete, lease renewal at each checkpoint, cancel, cleanup).
- README section "Documents and ingestion (Stage 3)": order of calls, curl example, `RAG_STORE_DIR`, worker command, re-run rules, a table of route errors and job `error_code` values.
- Detail, veto-able choices and gates: `docs/plans/rag/B9-S3-C.md`.

## 2. Gates (S3-C, 2026-12-09)
| Gate | Result |
|---|---|
| `uv run pytest -q`, local-stack env | 515 passed |
| `uv run pytest -q -m "not integration"`, no env (the CI command) | 507 passed, 3 skipped |
| `-m corpus` | 1 passed |
| `test_ingest_integration.py` | 5 of 5; teardown 0 `B9S3C-` rows |
| Mutants | 8 of 8 killed |
| `pnpm exec tsc --noEmit` | exit 0 |
| `pnpm exec eslint .` | 0 errors, 11 warnings (baseline) |
| `pnpm exec vitest run` (unflagged) | exit 0, 2657 passed, 825 skipped |
| `pnpm exec next build` (detached worktree at `ed17f4a`; no TypeScript in this card) | exit 0 |
| `credit_ledger` | 1892 before and after the Python runs |

## 3. Reviews
- **Dev lens** (separate agent): "fix first" with 9 findings. Fixed: lease checks at each checkpoint and on approve, the body-size limit, the `api.py` import boundary, terminal-failure leftovers, fsync, test gaps. Re-check: five of six fixed; the terminal cleanup ran before the fail call with no lease check, so a worker whose lease had expired could delete a new owner's rows. Fixed by cleaning up only after the fail is recorded as terminal; a mutant restoring the old order fails 2 tests.
- **User lens** (separate agent): four MAJOR, all fixed (README section, per-pass stderr line).
- **Backtest:** `test_ingest_integration.py` against the local stack: register, approve, enqueue, the worker run to `indexed`, cancel, lease recovery after 11 s, concurrent claims, an unapproved version refused. Rows read back from the local DB.

## 4. Closing steps
- **Repo graph:** bare `graphify update .` at `24305f6`: 12917 to 13011 nodes, 14425 to 14646 edges, INFERRED 346 to 374; `Built from commit` matches HEAD. `graphify-out/` is not committed here (peer-managed).
- **Vault note:** new note `20 — Roadmap/B9 Stage 3 — Ingestion Routes and Worker (2026-12-09).md`, merged with `merge-vault-note.py` (links to the S2-B note, the Stage 1 note and the Decisions Log).
- **Vault graph:** `graphify cluster-only .` in the vault: 931 to 932 nodes, 1613 to 1616 edges, 67 communities; backup in `graphify-out/2026-12-09/`.

Closing: repo graph done (2026-12-09) · vault note done (20 — Roadmap/B9 Stage 3 — Ingestion Routes and Worker (2026-12-09).md) · vault graph done (2026-12-09)
