# Handoff 2026-12-01 (evening): MVP walk r6, two fixes, commit, Seoul, push

Session task: "pick up the MVP readiness walk", then "ensure everything is reviewed, presented for approval and committed and pushed and migrated". Ivan approved with "All recommended". Earlier the same day: `handoff_20261130-mvp-ready.md`. Records: `mvp/GATES-walk-r6.md`, `mvp/REVIEW-FINAL-summary-r6.md`, `mvp/REVIEW-FINAL-*-r6.md`, `mvp/REVIEW-SHIP-{dev,exposure,migrations}.md`. Approval page: https://claude.ai/artifact/NrrJA1hiLmthVSfCTZxW5o (private).

## §0 Ivan's action list

**STATUS:** committed, pushed (`origin/main` = `fd0f72f`, plus one docs commit after this handoff) and applied to Seoul. Nothing was deployed. **The MVP is not declared done.**

**Why not done**
1. `check:ui-primitives` fails: 4 raw buttons (`ProfileClient`, `OrgOnboardingClient` 2, `MultiBodyAccreditationWizard`). Older code.
2. `check:ui-units` fails: `components/shell/SiteNav.tsx`, 5 px values, baseline 2. Older code.
3. Walk row R14-7 (failed role read) NOT RUN: it cannot be forced from the screen.
4. Only the two fixed flows were walked again on the final commit. The other rows were walked on the uncommitted tree before it.

**NOT RUN (never report as passed)**
- Phone widths, touch, Safari, Firefox (phone work stopped on your word).
- Camera scan, admin-role invite, 7-day invite expiry, real email sends.
- A separate user-lens agent on the two fixes (the re-walk was run by the main agent).
- Developer review of 12 of 16 changed test files and several Server Actions.
- A hosted test of the 42501 refusals (it writes; the local tests and the replay gates are the proof).
- Hosted audit-chain size and verify time.

**Decide (recommendation first)**
1. **Make the GitHub repository private.** Recommend: yes, now. It was public at the push, so the written weaknesses are public. Going private does not recall copies already taken.
2. **The two red UI checks.** Recommend: one small batch with a before/after page, then the MVP gate can close.
3. **Email switch (C1):** five rulings in `mvp/EMAIL-SWITCH-HANDOVER.md` §0. Recommend: the three-state email mode. Without it a production build sends no working confirmation email.
4. **Walk fixtures `ZZ-R5` and `ZZ-R6`:** Recommend: keep. Deleting them removes 24 rows from the middle of the shared local check-in evidence chain. 103 rows of that chain already fail verification (cause not established; older deletions are the likely one).
5. **Carried:** runbook rulings R1 to R6 (`stage8-launch-runbook.md` §0); restore the archived skill `eventar-phone-nav-bottom-bar` (recommend yes); auditor edits their own account (recommend yes); walk-in actor stays audit-only (recommend keep); F1 bulk tick boxes for read-only roles; F2 unequal halves at 320px; F5 meaning of `created_by`; read-only Seoul count of legacy check-in codes (recommend skip if Singapore starts empty).

**Execute (only you), in order**
1. GitHub → repository settings → change visibility (item Decide 1).
2. Review Dependabot pull requests 1 to 3 (`checkout` 4 to 7, `supabase/setup-cli` 1.7.3 to 3.2.0, `setup-uv` 10.3.3 to 10.4.0). Do not merge the CLI bump unread: `config.toml` still uses `[inbucket]`.
3. Send the consent wording, Terms and Privacy to the solicitor (`docs/legal/`).
4. Set the real sales address (`NEXT_PUBLIC_SALES_EMAIL`) and a `security@` mailbox.

**Queued for Claude**
1. Re-walk the full checklist on one final commit after the UI-check batch.
2. Speaker check-in: the two same-instant races and the test gaps (`docs/DEFERRED.md`, “fix review”).
3. Test flakes: retry the random code prefix in `checkin_throughput.rls`; chain verify near the 8 s timeout (`docs/DEFERRED.md`, “tip gates”).
4. Turn automatic deployment back on at Stage 8 (`vercel.json`).

**Other sessions**
- [RAG execution plan] is working locally since the Seoul apply: new migration `20261126160000_rag_forms_map_retire.sql` (local only, not mine, not on Seoul) and `tests/rls/rag_audited_table_writes.rls.test.ts`. It was asked not to commit on `main` until the docs commit for this handoff is in.
- Do not stage `.claude/`, `graphify-out/`, `docs/crm/` or root `GATES.md`. `scratch-demo/locks/dev-3100.lock` belongs to an older session; leave it.

---

## What happened

1. **Walk r6** on a production build of the uncommitted tree: 0 BLOCKER, 2 MAJOR, both reproduced by the main agent. M1: a second desk with an old screen cleared a speaker tick. M2: “Try again” on the error screen did nothing (Next 16.4.5 passes `retry`).
2. **Approval:** all recommendations accepted. Later ruling, same evening: push although the repository is public ("we;re not deploying yet").
3. **Commits:** `c196d6e` (B9 forms), `640b8d2` (database), `ff29179` (rounds 1 to 14), `87f434f` (docs), `571d0fb` (both fixes), `fd0f72f` (automatic deployment off). Pushed with `654ffb8` and `ee2dd51`.

## Evidence

| Check | Result |
|---|---|
| tsc, eslint, next build on `fd0f72f` | 0; 0 errors; 0 |
| Unflagged vitest | 2468 passed, 772 skipped, clean twice (first round: 3 load failures) |
| `pnpm test:rls` | 729 of 729 clean in rounds 1 and 6. Rounds 2 to 5: a 5 s timeout, a duplicate random fixture code, two 8 s statement timeouts, p99 2345 ms against 2000 ms |
| Local audit chain, direct | 194072 rows, 0 bad links, 0 bad content |
| Both flows on that build | Stale desk keeps the tick and first time; untick and re-tick work; “Try again” returns to the form (consent box unticked again). Frames sent |
| Seoul before | head `20261121100000`; pre-flight Q1 to Q8 safe; dry run listed exactly 12 files |
| Seoul after | 191 listed, 0 mismatched, newest `20261126150000`; checks P1 to P8 as expected. P2 returns a third (select) policy the review did not count; all four match local |
| Secret scan of pushed lines | one hit, a fake invite token in a test |
| CI on `fd0f72f` | `replay-verify` run 46672860597 (`replay`, `ledger-tests`) and `rag-api` run 46672860507 green |
| Vercel | no new deployment after the push; production still serves `a3efc83`, with no Supabase env |
| Review of `571d0fb` | no BLOCKER or MAJOR; 4 MINOR, 2 NIT; nothing executed by the reviewer |

## Source conflicts
- `REVIEW-SHIP-migrations.md` check P2 expects 2 policy rows; the query returns 3.
- `eventar-frontend-build-gotchas` memory said to use `unstable_retry`; corrected this session.
- The teardown reference says to delete evidence tail rows. The walk rows are no longer the tail, so nothing was deleted.

## Local test data
`ZZ-R5`: 10 events. `ZZ-R6`: 15 events. Together 48 registrations, 24 evidence rows, 34 auth users, 16 staff rows, orgs `zz-r5-org` and `zz-r6-org`. Audit and ledger rows are permanent by design. My `:3100` server is stopped; `.claude/launch.json` is back to its saved content.

Next: Ivan makes the repository private (about 1 minute).

## Graphs and vault

- Repo graph: bare `graphify update .` at `fd0f72f5`: 12112 nodes, 12123 edges, INFERRED 115 (was 11997, 12021, 115). Changed docs got no semantic extraction.
- Vault: “Update 2026-12-01 (evening)” added to the MVP readiness note, status line replaced.
- Vault graph: `graphify cluster-only .`: 925 nodes, 1598 edges, INFERRED 144, all unchanged. Backup in the vault’s `graphify-out/2026-12-01/`.

Closing: repo graph done (2026-12-01) · vault note done (20 — Roadmap/MVP Readiness — Rounds 1 to 13 (2026-11-30).md) · vault graph done (2026-12-01)
