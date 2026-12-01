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
- S1 to S6 NOT RUN (blocked on A1). Commit path lists: session scratchpad `commit/C1..C4-*.txt` (293 files at 2026-12-01; excluded: `.claude/`, `graphify-out/`, `docs/crm/`, the fix patch).
