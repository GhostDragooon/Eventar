# Handoff 2026-12-06 (evening): Modern Web Guidance sweep A round 2, select arrow, one badge height, "Organizer" spelling

Session task: continue the read-only Modern Web Guidance review of Eventar, one finding at a time. Each finding was re-verified against the code, shown before and after in a published Artifact, applied only on Ivan's pick, tested (new tests fail first), gated, shown in live before and after frames, committed, and pushed on his word. This handoff covers `b516f34` (on `origin/main`) and follows `handoff_20261206-sweep-ab-modern-web-review.md` (its Decide list still holds for B9, B10, B11, N1 to N6, B22 and the email subject).

## §0 Ivan's action list

**STATUS:** `HEAD` = `origin/main` = `b516f34` (fetched at handoff time). `b046b5e..b516f34` was pushed on your "push". Nothing deployed, no migration, no database change, no Seoul change. No dev server was listening on :3000, :3100 or :3200 at handoff time. Uncommitted at handoff: this handoff, my line in `docs/plans/PROJECT_STATE.md`, and the vault-note refresh. Peer files are named under Other sessions.

**Commit (pushed)**

| Commit | Change | Findings |
|---|---|---|
| `b516f34` | `NativeSelect` (arrow 10 px from the edge, field 44 px), `Button` `pending` prop with spinner, real Account menu, input look and red invalid state everywhere, full tab widgets on `/events` and the landing toggle, `<Abbr>` tip on CPD and CME, text badges one height (32 px), "Organizer" spelling throughout the interface. 135 files, 830 added, 481 removed. | A7 B, A10 A, A12 A, A13 A, A14 B, A17 B, your arrow and pill screenshots, your "organizer throughout" |

**Gates for `b516f34` (run in this session, after the last edit)**
- Full `vitest run`: 262 files passed, 2605 tests passed, 799 skipped.
- `tsc --noEmit` exit 0. `eslint`: 0 errors. `pnpm check:ui-sizes`: pass. `next build`: succeeded.
- New tests fail on the old code: `button.test.tsx` 3 of 4 failed first; two new `AccountMenu.test.tsx` tests (Escape returns focus to the trigger, ArrowDown moves focus) failed on the old popup and pass on `Menu`. `native-select.test.tsx`, `user-invalid.test.tsx` (class pins), `tabKeys.test.ts`, `Abbr.test.tsx` and `EventsListClient.test.tsx` are new.
- Pre-commit hook passed ("check-handoff: 0 handoff(s) checked, all closed").

**NOT RUN (never report as passed)**
- The separate dev-perspective and user-perspective review agents for round 2. The phase-completion protocol asks for both; neither ran.
- `pnpm test:rls` (no database change). A backtest of a mutation: this work has none (presentation, copy and keyboard behaviour only).
- Safari and Firefox. `:user-invalid` and the native-select chevron were proven in Chrome only.
- The Account menu in a live frame: it needs an attendee session and I did not mint one. It is covered by the 13 unit tests only.
- Spacing at 375 and 768 beyond `/` and `/events` (overflow read: none). Phone UI work stays stopped (Ivan, 2026-12-01).

**Decide (recommendation first)**
1. **Docs and skills still say "Organiser".** You asked for "Organizer throughout". I changed visible interface copy only (201 replacements, 75 files, tests included). Not changed: identifiers, routes (`/organiser`), database values (`organiser_admin`), and comments. Also not changed: `CLAUDE.md` (the two-paths bullet), the skill `eventar-login-door-labels`, the doctrine docs, because peers have uncommitted `.claude/skills` edits. Recommend: one docs batch that follows your spelling, after the peers commit. "Organisation" is unchanged.
2. **Round 3 (A1 to A6, A8, A9, A21: dialogs, toast, pickers).** Recommend: start it next. The toast (A3) must ship with A1 and A2, or an error raised inside a confirm dialog hides behind the dialog.
3. **Still open from the previous handoff:** B9, B10, B11 rulings; N1 to N6 copy picks; B22 option C; the email subject contraction at `app/(public)/events/[id]/actions.ts:300`.
4. **Pill heights, answered.** You said "Keep 32px" beside the 44 px buttons. Text badges are now all 32 px. Avatars (26 to 30 px) and step-number discs (18 px) are not badges and were left alone. Say so if you want those unified too.

**Execute (only you), in order**
1. Say "push" for any new commit (a push go does not carry across sessions).
2. Say "everything is ready" and I will clean the ZZ-A fixture (list below).

**Queued for Claude (no ruling needed)**
- The two review agents named under NOT RUN.
- Re-verify each Round 3 finding against the code before showing it (A20 was already fixed by `28aade7`; counts in the audit can be stale).
- A15 (CSS scroll fades) stays deferred; A19 (base64 downloads) is not offered.

**Other sessions**
- Peer files in the tree, not touched and not mine: `.claude/skills/*` ledgers and SKILL files, `.claude/skills/.archive/*`, `graphify-out/*` before this refresh, `docs/crm/`, `docs/plans/handoff_20261206-b9-real-form-test-overflow-fix.md` (its commit `b046b5e` is pushed; the handoff file is not), and a peer line in `PROJECT_STATE.md` about that B9 work. I commit only my own hunk of `PROJECT_STATE.md`.

## Local fixture to clean when you say so (ZZ-A)
- Counted today on the local DB: `zz-a-org` 1, events titled `ZZ-A%` 1, `credit_ledger` 1883 (unchanged since ZZ-R2 cleanup; never delete it).
- Org slug `zz-a-org`; staff `zz-a-organiser@example.test`; auth user `2423a5b8-4fc7-4aed-9c57-be26c36e6805`.
- Event "ZZ-A Clinical Skills Workshop" `947b371e-6e94-4bfe-8433-b46b8b220f10`; registrations `ZZAAAAAA`, `ZZABBBBB`, `ZZACCCCC`.
- Scratchpad files: `c3/cookies.json`, `c3/cookies-org.json`, `c3/env.local.tmp` (mode 0600: delete it). Method: skill `eventar-fixture-leak-cleanup`, adapt `c3/clean-zzr2.sql`, dry run first with `rollback;`, children first, auth user last through `DELETE $API_URL/auth/v1/admin/users/<id>`. Never touch `credit_ledger` or `audit_events` (Hard Rule 11).

## What changed in `b516f34`
- **NativeSelect (new, `components/ui/native-select.tsx`).** A wrapper `div.relative.w-full` (the `className` goes on the wrapper) around a native `<select>` with `h-11 w-full appearance-none rounded-lg border border-outline py-1 pr-9 pl-2.5` and a `ChevronDownIcon` at `right-2.5`, `pointer-events-none`, `aria-hidden`. Root cause of the arrow "off to the side": the browser draws the arrow at the field edge. 20 native selects in seven files now use it (OrgOnboardingClient, AccountClient, CompleteClient, ProfileClient, NewEventForm, MultiBodyAccreditationWizard, CpdAccreditationSection). Dev-preview selects were left alone.
- **A10 `Button pending`.** `disabled={disabled || pending}`, `focusableWhenDisabled` while pending (so `aria-disabled`, not `disabled`; focus stays), `aria-busy`, a `progress_activity` spinner before the same words, `motion-reduce:animate-none`. About 30 call sites moved from `{pending ? 'Saving…' : 'Save'}` to `pending={pending}` with the idle label. Measured: a pending button grows 191 to 217 px (spinner) and stays 44 px tall.
- **A7 real Account menu (`components/ui/AccountMenu.tsx`).** Desktop uses base-ui `Menu` (Root, Trigger, Portal, Positioner `align=end sideOffset=4 z-30`, Popup `aria-label="Account menu"`, `LinkItem` with `closeOnClick`, Separator). Sign-out is `Item closeOnClick={false}`; its failure alert renders outside the popup; closing is ignored while signing out. Phones keep the `Sheet`.
- **A12 and A13.** `Input`, `Textarea` and `NativeSelect` share one look and `user-invalid:border-destructive user-invalid:ring-3 user-invalid:ring-destructive/20`. Chrome applies `:user-invalid` only after a real type, clear or Tab.
- **A14 tabs.** `lib/tabKeys.ts` (`nextTab`: arrows with wrap, Home, End) drives `/events` (tabs `id`, roving `tabIndex`, `aria-controls="events-panel"`, panel `role=tabpanel`) and the landing toggle (`aud-tab-*`, `aud-panel`).
- **A17 `Abbr`.** `<Abbr term="CPD" | "CME" />` shows a hover and focus tip with a dotted underline; 16 `<abbr title>` sites in 11 files replaced. Two plain `title=` spans (ProfileClient, details page) were left alone.
- **Badge height.** About 25 text-badge class strings now `h-8 inline-flex items-center` (no vertical padding). `StatusPill` and `StatusChip` were already 32.
- **Organizer spelling.** Script `scratchpad/c3/r7/org.py` (non-comment, non-code-token lines only). Guard tests for "no Organiser item in public chrome" now match `/organi[sz]ers?/i`, so they stay meaningful and do not pass vacuously.

## Measured after-state (live, :3100, local stack)
- Select: field 44 px, radius 12 px, chevron 10 px from the right edge and vertically centred.
- Event card: View details button 44, badge 32, centres aligned. Landing toggle tabs 44, track 46.
- Events tabs after ArrowRight: `tabindex` [-1, 0, -1, -1]; Tab leaves the bar. Landing: ArrowRight selects Organizer.
- A13 on `/account/sign-in` (required email): border `rgb(192, 54, 44)` after type, clear and Tab. An earlier probe on `/settings` showed nothing because that field was not actually invalid.
- A17: tip appears on hover and on focus.
- No horizontal overflow at 375, 768 and 1280 on `/` and `/events`.

## Facts worth keeping
- **`:user-invalid` needs real interaction.** A probe that only sets a value shows no red border. Type, clear, then Tab.
- **base-ui `Menu.LinkItem` does not close on click by default.** Pass `closeOnClick`. For a sign-out item that runs async work, use `Item closeOnClick={false}` and ignore `onOpenChange(false)` while pending.
- **Rename scripts miss regex literals.** `/organiser/i` survived the first pass; negative guard assertions would have passed vacuously on the new spelling. Use a spelling-tolerant regex.
- **`<Abbr>CPD</Abbr>` fails TS2745** with a literal-union `children`; a `term` prop is the fix.
- **A shared promise leaks across tests.** In `PublishDraftButton.test.tsx` an unresolved `mockReturnValue` promise bled into later tests; scope lookups with `within(dialog)` and resolve it.
- **A bare `sed -i` fails on macOS.** Use a Python replace for scripted edits.
- **Standing checks you gave me:** field = pill = button 44; row spread 0; list every pill height; a label that changes state keeps the control width; `aria-label` on tables, never `<caption>`; formal wording, no contractions; measure at 375, mid and desktop before any link.

## Artifacts and scratch
- Round 2 decision artifacts are owner-private (ids are in the session transcript `14e339da-a45c-4829-87dd-4f4ba55aa83b.jsonl`). Earlier ids are in the previous handoff.
- Scratch folder: `/private/tmp/claude-501/-Users-ivan-Eventar/14e339da-a45c-4829-87dd-4f4ba55aa83b/scratchpad/c3/r7/` (`pills.cjs`, `frames.cjs`, `swap_select.py`, `pend.py`, `org.py`, `frames/*.png`).

## Closing steps, what ran
- **Repo graph:** bare `graphify update .` at `b516f34`: 12617 to 12641 nodes, 13690 to 13768 edges, INFERRED 225 to 225, "Built from commit" matches HEAD. Backup of the pre-update `graph.json` was kept in the scratchpad and not needed.
- **Vault note:** updated in place, `20 — Roadmap/Modern Web Guidance Sweeps A and B (2026-12-06).md` (status, a Round 2 entry, verification, open items, three lessons). The node already existed, so the merge script was skipped by design.
- **Vault graph:** `graphify cluster-only .` in the vault folder: 929 nodes, 1609 edges, INFERRED 144, all unchanged; 60 communities; curated backup in the vault's `graphify-out/2026-12-06/`.

Closing: repo graph done (2026-12-06) · vault note done (20 — Roadmap/Modern Web Guidance Sweeps A and B (2026-12-06).md) · vault graph done (2026-12-06)
