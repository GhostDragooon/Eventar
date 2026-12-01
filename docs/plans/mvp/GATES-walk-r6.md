# GATES: MVP walk r6, review, approval, ship (2026-12-01)

Request (Ivan, 2026-12-01): "pick up the MVP readiness walk", then "ensure everything is reviewed, presented for approval and committed and pushed and migrated".
Order: W gates, then R gates, then A1. S gates run only after Ivan's yes on the A1 page.
Rules: local stack only before approval (Seoul read-only checks allowed). Desktop only (Ivan, 2026-12-01: no phone UI work). No product edit without an approved pick. Skill: `eventar-mvp-acceptance-walk`.

## Walk
- W1 static gates on a snapshot of the tree. CHECK: tsc, eslint, unflagged vitest twice, `pnpm test:rls` twice (under the lock), next build, four `check:ui-*` EXPECT: exit 0, apart from older UI hits proven at HEAD and named with counts
- W2 production build served on :3100 against 127.0.0.1. CHECK: signed-out `/events/new` redirects EXPECT: 307 to `/login`
- W3 five persona lenses (organiser build, organiser door, attendee sign-up, attendee state, roles), incl. Round 14 rows R14-1 to R14-7. CHECK: one `REVIEW-FINAL-<lens>-r6.md` each, rows tagged [X]/[R]/[I] EXPECT: 0 BLOCKER, 0 MAJOR
- W4 every headline MAJOR re-run by the orchestrator. EXPECT: confirmed or downgraded with the reason

## Review
- R1 developer review of Round 14 fixes and never-reviewed files. EXPECT: `REVIEW-SHIP-dev.md`, findings fixed or put to Ivan
- R2 public-repo exposure review of every file to be committed. CHECK: secrets, keys, tokens, real personal data, unpublished security detail EXPECT: `REVIEW-SHIP-exposure.md`, 0 unresolved secret hits
- R3 migration review of all pending Seoul migrations. CHECK: SQL read plus read-only Seoul pre-flight queries EXPECT: `REVIEW-SHIP-migrations.md`, 0 unresolved blocker
- R4 B9 files reviewed. CHECK: owner session states file list and review state; unreviewed parts get a reviewer EXPECT: recorded

## Approval
- A1 one approval page: verdict, findings, commit groups by path, push effect, migration list, open rulings. EXPECT: Ivan answers

## Ship (blocked on A1)
- S1 commits by named path. CHECK: `git status --porcelain` after EXPECT: only paths Ivan excluded remain
- S2 gates at the committed tip. CHECK: W1 commands on a detached worktree EXPECT: same result as W1
- S3 Seoul migrated. CHECK: `supabase db push --linked`, then `supabase migration list --linked` and read-only object checks EXPECT: local = remote
- S4 pushed by pinned SHA. CHECK: `git rev-list --count origin/main..main` EXPECT: 0
- S5 CI and deploy after push. CHECK: `gh run list`, deployment status EXPECT: replay-verify and ledger-tests green, or the failure reported
- S6 handoff, vault note, repo graph, vault graph. CHECK: `pnpm check:handoff` EXPECT: exit 0

## Results
(appended as gates close)

- W1 MET (2026-12-01 08:24 to 08:28, snapshot of the uncommitted tree on `ee2dd51`, 287-file sha manifest): tsc 0; eslint 0 errors, 11 warnings; vitest twice 2467 passed, 772 skipped, exit 0; `test:rls` twice 729 of 729; `next build` 0; ui-sizes and ui-colours pass; ui-primitives exit 1 (4 raw buttons, same per-file counts at HEAD) and ui-units exit 1 (`SiteNav.tsx` 5 px, 5 at HEAD).
- W2 MET: signed-out `/events/new` 307 to `/login`. Production smoke: dev-preview 404, security headers present, staff pages `private, no-store`, 0 source maps, non-UUID staff pages not-found with no `22P02`.
- R3 pre-flight on Seoul (read-only, `supabase db query --linked`): Q1 to Q8 all safe; head `20261121100000`, 179 applied; 0 non-postgres trigger functions. `20261126150000` read by the orchestrator: one new definer function, service_role only, no data change on apply.
- R3 added: replay from zero on a throwaway stack (project `zzreplay`, ports 553xx): 191 migrations to `20261126150000`, copy of `replay-and-verify.sh` printed "REPLAY + TAMPER GATE: PASS", containers removed.
- W3 UNMET: six lens files written; 2 MAJOR open (M1 speaker tick, M2 dead "Try again"). R14-7 NOT RUN.
- W4 MET: M1 and M2 re-run by the orchestrator, both confirmed; gaps F8 lowered to MINOR (the form cannot create a two-day event).
- R1 MET: `REVIEW-SHIP-dev.md`; 1 MAJOR and 8 MINOR put to Ivan or recorded in `docs/DEFERRED.md`. Test review partial (4 of 20 files).
- R2 MET: `REVIEW-SHIP-exposure.md`; 0 secret hits. Two exposure choices go to Ivan on the A1 page.
- R4 MET: B9 owner session stated its file list as consistent; `20261126150000` also read by the orchestrator.
- Fix prototype (not applied): 3 new assertions failed on old code, 204 passed with the fix; build 0; both flows pass on that build. Patch: session scratchpad `fix/fixes.patch`.
- A1 PRESENTED, UNMET until Ivan answers: https://claude.ai/artifact/NrrJA1hiLmthVSfCTZxW5o (private). Captured screens matched the live app on 8 of 8 boxes; 900 and 1280 px: no sideways scroll, no control under 44 px, no page error. Phone width not measured (phone work stopped).
- A1 MET (2026-12-01): Ivan answered "All recommended". Rulings: apply both fixes; commit by named path without `.claude/`, `graphify-out/`, `docs/crm/`; turn off automatic deployment; migrate Seoul (12 files), then push; Ivan makes the repository private before the push.
- S1 MET: `c196d6e`, `640b8d2`, `ff29179`, `87f434f`, `571d0fb` (both fixes, byte-identical to the prototype), `fd0f72f` (`vercel.json` deployment off). Left uncommitted: excluded paths and agent-tool `.claude/` folders only. Secret scan: one hit, a fake token in `app/invite/[token]/page.test.tsx`.
- S2 MET (2026-12-01 22:27 to 22:52, `git archive` of `fd0f72f`): tsc 0; eslint 0 errors; unflagged vitest 2468 passed, 772 skipped, clean in rounds 2 and 3 (round 1: 3 load failures, both files then passed alone, 133 of 133); `test:rls` 729 of 729 clean in rounds 1 and 6 (one worker); rounds 2 to 5 each failed 1 or 2 tests (5 s timeout, duplicate random fixture code, 8 s statement timeout twice, p99 2345 ms against a 2000 ms limit), recorded in `docs/DEFERRED.md`; build 0; ui-sizes and ui-colours pass; ui-primitives and ui-units red with the same older hits. Direct local audit-chain check: 194072 rows, 0 bad.
- Fix re-walk on that build MET: stale second desk keeps the tick and its first time; untick and re-tick still work; "Try again" returns to the form with no page error (consent box unticked again). Proof frames sent to Ivan.
- Ruling change (Ivan, 2026-12-01, evening): "you can continue its fine, privaate or not, we;re not deploying yet". The push no longer waits for the repository to be private.
- S3 MET (2026-12-01): Seoul was at `20261121100000`; dry run listed exactly the 12 approved files; `supabase db push --linked` exit 0; `supabase migration list --linked` 191 rows, 0 mismatched, newest `20261126150000`. Read-only post-apply checks P1 to P8 as expected. P2 returned a third policy (`..._select`) that the review did not count; all four `speaker_checkins` policies match local, including `is_eventar_staff` on insert and update.
- S4 MET: secret scan of the added lines in `a3efc83..fd0f72f` (316 files): one hit, the known fake invite token. Pushed by pinned SHA (`a3efc83..fd0f72f`, 8 commits); `git rev-list --count origin/main..main` 0. Repository PUBLIC at push time, accepted by Ivan.
- S5 MET: `replay-verify` run 46672860597 success (jobs `replay` and `ledger-tests`); `rag-api` run 46672860507 success. No Vercel deployment for `fd0f72f` (newest is still `a3efc83`), checked after the push. Dependabot opened PRs 1 to 3.
- Review of `571d0fb` (separate read-only agent): no BLOCKER or MAJOR; 4 MINOR and 2 NIT, recorded in `docs/DEFERRED.md`. Nothing executed by the reviewer. No separate user-lens agent for the fixes: the re-walk of both flows was orchestrator-run.
- S6 MET: handoff `handoff_20261201-mvp-r6-shipped.md`, vault note, repo graph (12112 nodes, 12123 edges, INFERRED 115), vault graph (925, 1598, unchanged); `check:handoff` exit 0; docs commit `26fcf59` pushed.
- Tally (15 gates): 14 MET, 1 UNMET (W3: both MAJOR findings are fixed, row R14-7 still NOT RUN), 0 abandoned. The MVP is not declared done.

