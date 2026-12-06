# Handoff 2026-12-06: Modern Web Guidance review, sweep B round 2 and sweep A round 1

Session task: work through the read-only Modern Web Guidance review of Eventar one finding at a time. Each finding was re-verified against the current code, shown before and after in an interactive published Artifact built from the real page DOM, applied only on Ivan's pick, tested, gated, shown in live before and after frames, committed and pushed on his word. This handoff covers what shipped since `handoff_20261203-ui-rules-v3-applied.md` and what is still open. Durable copy of the audits: `docs/plans/modern-web-guidance-sweeps-audit.md` (the originals lived only in a session transcript).

## §0 Ivan's action list

**STATUS:** every commit of this work is on `origin/main`; `HEAD` = `origin/main` = `63561d6` at the time of writing. Nothing deployed, no migration, no database change, no Seoul change. Uncommitted at handoff: this handoff, `PROJECT_STATE.md` and `docs/plans/modern-web-guidance-sweeps-audit.md` (all mine), plus peer files named under Other sessions.

**Commits (all pushed)**

| Commit | Change | Findings |
|---|---|---|
| `aff575d` | less prose on five pages | B4, B5, B7, B8, B19 (sweep B round 1) |
| `b755cbe` | shorter copy on the attendee pass and survey | B3, B18 |
| `bb21fae` | shorter roster eligibility notes | B13 |
| `8a5f894` | profile status rows, shorter History and profile helper copy | B1, B20, B23 |
| `a6db387` | one timezone line, exact times only when they differ | B6 |
| `9b57172` | formal and shorter wording for why points did not release | B2 |
| `cefdb81` | formal wording on the Register card success state | B22 |
| `7309fac` | roster cancelled note uses "Cannot", no contraction | B13 follow-up |
| `63561d6` | sweep A round 1: A11 Copy confirms in its label, A16 native `<progress>` named "Registered capacity", A18 icons on Download QR and Print poster, A22 focusable named table regions | A11, A16, A18, A22 |

**Gates for `63561d6` (run in this session)**
- Touched-file vitest: 21 passed (`TeamClient.test.tsx` is new, 2 tests; `RegistrationSection`, `ParticipantsClient`, `EmailDeliveryStrip` tests extended). The new tests fail on `HEAD~1` (5 failing) and pass on the change.
- `tsc --noEmit` exit 0.
- `eslint`: 0 errors, 1 old warning (`NotAuthorizedError` unused in `app/settings/team/actions.ts`; not mine).
- Full `vitest run` (256 files, 2579 passed, 799 skipped) ran BEFORE the last two edits (caption to `aria-label`, `min-w-28`). It was not re-run in full afterwards.

**NOT RUN (never report as passed)**
- The separate dev-perspective and user-perspective review agents for sweep B round 2 and sweep A round 1. The phase-completion protocol asks for both; neither ran.
- `pnpm test:rls` (no database change) and `next build`.
- Full `vitest run` after the final two edits.
- Safari and Firefox. The native `<progress>` styling (`::-webkit-progress-bar`, `::-moz-progress-bar`) is only proven in Chrome.
- Phone widths beyond the overflow check (phone UI work stopped by Ivan, 2026-12-01). Overflow was read at 375, 768 and 1280: none.
- The published artifact was exercised in headless Chrome on the same file, not in the Browser pane.
- Backtest of a mutation: this work has none (copy and presentation only).

**Decide (recommendation first)**
1. **B9, landing page says one claim in four places.** Recommend: cut each `HowItWorks` step to a title plus at most 8 words, fold or remove `FeatureBand`, state the iCMECPD relationship once as a footnote. Marketing copy and regulator wording need your sign-off, and it needs a render. Section in the audit doc.
2. **B10, published event Edit page: six cards each paraphrase a link.** Recommend: reuse `ActionToolbar` and the lock chip, keep only the capacity and export-reason lines. The text is still in `app/events/[id]/edit/page.tsx:383,429,492` (checked today); no commit touches it. The earlier summary called B9 and B11 the only open items; B10 is open too.
3. **B11, complete-profile consent says the same thing twice.** Recommend: do nothing until you or the solicitor confirm which text counts as the record of consent. It is consent copy, and `disabled-control-explains-why` keeps the "Tick the box above" line.
4. **Which round next.** Recommend Round 2 (A7, A10, A12, A13, A14, A17: small and low risk). Round 3 (A1 to A6, A8, A9, A21: dialogs, toast, pickers) needs your decisions, and the toast (A3) must ship with A1 and A2 or errors raised inside a confirm dialog hide behind the dialog.
5. **N1 to N6 copy notes** from round 1 (artifact `Mcd5vDFx9JJaHk1GCVkYLe`): pick or drop each.
6. **Pill heights drift (pre-existing).** Measured on `/settings/team`, `/participants` and the event pages: Active 24, stubbed 26, published and Not accredited 28, Registering 32, ZZ 30. Invite list rows are 42 against the 44 control size. Recommend: one batch under your size system, with an artifact first.
7. **B22 option C** (no pass-email promise after a failed send) was not chosen. Say so if you want it back.
8. **Contraction still in the email subject** "You’re registered: …" at `app/(public)/events/[id]/actions.ts:300`. Your professional-register rule says no contractions. Recommend: fix with the next copy batch; it is an email, so show the before and after first.

**Execute (only you), in order**
1. Say "push" for any new commit (a push go does not carry across sessions).
2. When everything is ready, say "everything is ready" and I will clean the ZZ-A fixture (list below).

**Queued for Claude (no ruling needed)**
- A15 (CSS scroll fades) stays deferred: small visual change. A19 (base64 downloads) is not offered, because the audit itself advises against it.
- Re-verify each Round 2 and Round 3 finding against the code before showing it. A20 (`focus:ring`) turned up already fixed by `28aade7`; the audit count of 46 was stale.
- The two review agents named under NOT RUN.
- `ExportRegistrantsButton.tsx` is deliberately unchanged (A18 option B).

**Other sessions**
- Peer session "RAG execution plan" was interactive and idle at the last check.
- Peer files in the tree, not touched: `.claude/skills/*` ledger and SKILL files, `.claude/skills/.archive/*`, `graphify-out/*` before this refresh, `docs/crm/`.

## Local fixture to clean when you say so (ZZ-A)
- Org slug `zz-a-org`; staff `zz-a-organiser@example.test`; auth user `2423a5b8-4fc7-4aed-9c57-be26c36e6805`.
- Event "ZZ-A Clinical Skills Workshop" `947b371e-6e94-4bfe-8433-b46b8b220f10` (max 8). Registrations `ZZAAAAAA`, `ZZABBBBB`, `ZZACCCCC` (emails `zz-a-a@`, `zz-a-b@`, `zz-a-c@example.test`).
- `invite_tokens` for the org: count 0 at the last check.
- Scratchpad files: `c3/cookies.json`, `c3/cookies-org.json`, `c3/env.local.tmp` (local API URL and anon key, mode 0600: delete it).
- Method: adapt `c3/clean-zzr2.sql`, dry run first with `rollback;`, children first, then staff, then org, then the auth user with `DELETE $API_URL/auth/v1/admin/users/<id>` using the key from `supabase status -o env`. Never touch `credit_ledger` or `audit_events` (Hard Rule 11).
- ZZ-R2 was cleaned on 2026-12-06 (event, 4 registrations, org, staff, 2 auth users; `credit_ledger` stayed 1883, no audit references).
- Drift left alone: 240 orphan `public.users` rows (all created 2026-11-02).

## What changed in `63561d6` (10 files)
- `app/settings/team/TeamClient.tsx`: `InviteLinkGenerator` has a `copy` state (`idle`, `copied`, `failed`), a 2500 ms reset effect and a `try/catch` around `navigator.clipboard.writeText`. The button reads "Copied" with a check icon, keeps `min-w-28` so the row does not shift (77 to 112 px, the same for both labels), has `aria-label="Copy invite link"`, and a `role="status"` span says "Link copied". A refusal shows a `role="alert"` line: "Could not copy the link. Select it above and copy it." The link field is `min-h-11` (it was 30 px beside a 44 px pill; Ivan sent the screenshot). The members table sits in a focusable region named "Team members" and the table carries the same `aria-label`.
- `components/details/RegistrationSection.tsx`: the capacity bar `<div>` became `<progress max={100} value={min(pct,100)} aria-label="Registered capacity">`, styled with `appearance-none` and the webkit and moz pseudo-elements. Track 12 px, same as before.
- `components/DownloadQrButton.tsx` and `components/PrintPosterButton.tsx`: lucide icon (`download`, `print`) via `components/ui/Icon.tsx`, `gap-xs`. Widths 146 to 168 and 125 to 147; height stays 44.
- `app/participants/ParticipantsClient.tsx` and `components/details/EmailDeliveryStrip.tsx`: focusable named regions ("Participants", "Email delivery by purpose") with `aria-label` on the `<table>`.
- Tests: `TeamClient.test.tsx` (new), plus additions in `RegistrationSection.test.tsx`, `ParticipantsClient.test.tsx` and `EmailDeliveryStrip.test.tsx`.

## Measured after-state (live, :3100, local stack, 375 / 768 / 1280)
- Invite row 44 to 44; code field 30 to 44; Copy button 44 x 77 to 44 x 112 in both labels.
- Table rows: head 44, body 64, spread 0; table heights 108 and 236, unchanged.
- Capacity track 12 px (`DIV` to `PROGRESS`, now named). Download QR and Print poster 44 px tall. No horizontal overflow at any width.
- Clipboard refusal path rendered and measured: alert shows, button stays "Copy", 44 px.
- Frames were taken on `HEAD~1` code for before and on the change for after, with the same script (`ra/measure.cjs before|after`).

## Facts worth keeping
- **A `<caption>` grows a `border-collapse` table by 0.5 px in Chrome**, even `sr-only`, in all six style variants tried. Name tables with `aria-label` instead. Tests and comments say so.
- **Native `<meter>` could not be matched.** Its fill renders shorter than the track (1065 of 5915 pixels differed even after overriding `-webkit-meter-*` parts), so A16 option B was dropped. `<progress>` matched.
- **Global `:focus-visible { outline: 2px solid var(--ring) }` already exists** in `app/globals.css`, so new focusable regions need no focus classes.
- **Fixture trap on the team page:** repeated Generate clicks hit "Too many active invites (max 10)". Delete the fixture `invite_tokens` for `zz-a-org` before each measure run.
- **Row and pill height is a standing check, unasked** (Ivan, 2026-12-06): field = pill = button at 44; row spread 0 and whole-table height unchanged; list every pill height; a label that changes state keeps the control width. Saved in memory `frontend-measure-spacing-before-sending`.
- **Rewording is formal and has no contractions** (Ivan, standing).
- **Artifact method:** capture the live DOM with Playwright (fonts inlined, session cookies minted for the fixture user), build one HTML file, apply each option by script, scan for secrets, publish with `publish_files`. Skill `frontend-decision-artifact-from-live-dom`.
- **Honest delivery:** the earlier summary said B9 and B11 were the only open B findings. The code shows B10 open too (see Decide 2).

## Artifacts (owner-private, https://claude.ai/artifact/<id>)
Sweep A round 1 `Le7VTv1MpHL1gem8MCsN3V`; B6 `PpiNSVAv4ZUA5pcBWCJ8fU`; B2 `FaFwtjyx76Q9tMKL8WTx3J`; B22 `Gi9dRVr918isjYehvus3Q9`; B3 and B18 `2HCg5LcVJWJL8CFCEND4R3`; B13 `3z6m9rRkw72ggsviwiaKSS`; B1, B20, B23 `APhVcFX56xanCCJ4n2wjWQ`; round 1 notes `Mcd5vDFx9JJaHk1GCVkYLe`.

## Closing steps, what ran
- **Repo graph:** bare `graphify update .` at `63561d6`: 12562 to 12608 nodes, 13630 to 13681 edges, INFERRED 225 to 225, "Built from commit" matches HEAD. Incident: I ran the vault merge script once from the repo folder with dummy arguments. It overwrote the repo `graph.json` (dedup to 12502 nodes, one dummy node). I restored the pre-update backup and re-ran the update; the final counts above are from the re-run and the dummy node is gone. Run that script only from `/Users/ivan/Desktop/Eventar`.
- **Vault note:** `20 — Roadmap/Modern Web Guidance Sweeps A and B (2026-12-06).md`.
- **Vault graph:** merged with `merge-vault-note.py` (927 to 928 nodes, 1603 to 1606 edges, INFERRED 144 unchanged), then `graphify cluster-only .` (68 communities; curated backup in the vault's `graphify-out/2026-12-06/`).

Closing: repo graph done (2026-12-06) · vault note done (20 — Roadmap/Modern Web Guidance Sweeps A and B (2026-12-06).md) · vault graph done (2026-12-06)
