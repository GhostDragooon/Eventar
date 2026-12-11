# Handoff 2026-12-11: a cancelled event tells the truth, and the glass nav gets more colour

**Date:** 2026-12-11 (work ran 2026-12-10 to 2026-12-11)
**Status:** COMPLETED for every pick Ivan made. All four commits are on `origin/main`. One migration is applied locally only (Seoul needs Ivan's go). The review checks for the last two commits are only partly done (see "Not done").
**Chain:** `standalone-cxtruth` seq `1`
**Parent:** none, first in chain. Related, not a parent: `handoff_20261210-event-form-three-steps.md` (same day, same Modern Web Guidance review track; that session's work is separate)
**Pass:** Deep (session compacted once, 100+ tool calls, 7 published artifacts)

## §0 Ivan's action list

**STATUS:** everything from this session is on `origin/main`. Last push: `8b66c665..dd54fc0a` (glass nav, on Ivan's "Push it", 2026-12-11). Earlier pushes this session: `4d058484` (option C), `0aa566b5` (1B, 2C, 3B, D, email table C), `8b66c665` (tab title, cancelled line, Analytics; carried the peer docs commit `0b243f03` with it, on Ivan's yes). Nothing deployed. Migration `20261212000000_freeze_accreditation_if_cancelled.sql` is on the LOCAL stack only.

**Decide (recommendation first)**
1. **Apply `20261212000000` to Seoul.** Recommend yes, with `supabase db push --linked` (the reconciled route; never MCP `apply_migration`, never raw `psql -f`). Until then the Seoul database still lets a cancelled event's accreditation be saved; the UI on `origin/main` already hides the controls, so only a direct call or an old client reaches that hole. Reply "apply to Seoul".
2. **Run the missing review lenses on `8b66c665` and `dd54fc0a`.** Recommend yes, one dev-lens agent and one user-lens agent covering both commits (about 15 minutes). The phase-completion protocol says a phase is not done without them; they were skipped because both changes were small and picked from rendered artifacts. Reply "run the reviews".
3. **The phone bottom bar shape.** After `dd54fc0a` the bar is a 1rem rounded rectangle, but the "Log in" button inside it is still a full pill. Recommend: leave it (the pill inside a soft rectangle reads as a button, which helps). The other choice is a matching `rounded-lg` button; that needs a before/after artifact first.
4. **The two user-review nits from `0aa566b5`:** the callout padding on the accreditation card and "Reminder + pass" wrapping to two lines at 375 px in the email table. Recommend: take the wrapping first (it is a phone width, but phone UI work is stopped unless you ask, so this is your call; it may simply wait).
5. **Palette explorer colours (Main #1F7BB8, Accent #D4B32A, Light #B7D5EB, Dark #0F3A57).** You kept the Eventar blue (Q31/Q32), so nothing changed. If you later want them, the mapping and WCAG numbers are in "Evidence" below; it would need a Decisions Log entry because it overrides a locked decision.

**Execute (only you), in order**
1. Nothing is blocked on you except the Seoul apply (Decide 1), which only you can approve.

**Queued for Claude**
- On "apply to Seoul": `supabase db push --linked`, then read back the four trigger functions and their grants read-only (`supabase db query --linked -f`), and record it in PROJECT_STATE.
- On "run the reviews": dispatch the two lens agents with a `Budget:` line each, fix what they find, frame it, commit locally, push on your word.
- Full `vitest run` (unflagged) has not been run since `0aa566b5`; `next build` has not been run on `dd54fc0a` (CSS and one class only). Run both before the next push.

**Other sessions**
- A RAG session (B9-S4) pushed `dd597542` and committed `0b243f03` (docs hand-back) during this session. `0b243f03` went to origin inside this session's push of `8b66c665`, on Ivan's explicit yes.
- Peer files left in the tree, not staged by this session: modified `.claude/skills/*/SKILL.md` and `.ledger.jsonl` (about 13 skills), untracked `.claude/autoharness/` folders under `app/events/[id]/checkin/`, `app/events/[id]/details/`, `docs/plans/`, `docs/plans/rag/`, `.claude/skills/.claude/`, untracked `references/evidence-*.md` under several skills, and untracked `graphify-out/cache/ast/` files.
- The :3100 dev server was down mid-session (it died around the `next build` run). This session restarted it through the Browser pane config `eventar-noreview` (`EVENTAR_REVIEW_MODE=false`). It is still running; stop it from the preview list if you want the review-mode server back.

---

## The Goal

Ivan is working through the Modern Web Guidance review of the Eventar repo finding by finding. The thread in this session started from one finding: a **cancelled** event still let staff change its CPD accreditation, and several screens still described a cancelled event as if it were live. The goal was that a cancelled event says only what is true, everywhere, and that the database refuses what the UI hides. Late in the session Ivan added a separate visual request: make the shared glass navigation more vivid ("turn up the saturation by 70% so the background can shine through more, slightly sharper edges too"), with "just some touches", applied to the platform, not to a mock page.

Standing process for every pick (Ivan's rules, applied every time this session):
- Build an interactive before/after artifact from the live DOM first, recommendations preselected, options as separate groups.
- Apply only what Ivan picks, with failing tests first, then gates, ponytail-review, before/after frames sent as files.
- Commit locally; push only on "Push it", one pinned SHA after a fast-forward check.

## Where We Are

### On a cancelled event, after this session
| Place | Before the session | Now |
|---|---|---|
| Database: accreditation writes | `set_event_cpd_config` and the six multi-body wizard functions ignored cancellation; a cancelled event's accreditation could be saved (proved on the local stack) | Four freeze triggers refuse every write on a cancelled event with SQLSTATE `22023`, detail `event_cancelled`, a direct table write included. Deleting a cancelled event still cascades |
| Accreditation card (details and edit pages) | Editable form, wizard open | Locked: "This event is cancelled, so its accreditation can no longer be changed." Wizard closed |
| Card subtitle | "...earn credit automatically when they check in" | Hidden (pick 2C): check-in is closed |
| Blue "multiple-body wizard below" note | Shown | Hidden (pick 3B): only a read-only list of bodies is below |
| Multi-body cancelled event: single-body fields and Save | Shown, disabled, holding stale body and hours | Hidden (pick D) |
| Event Manager toolbar | "Edit" | "View" (pick 1B) |
| Edit page breadcrumb | "Edit" | "View", eye icon (pick 1B) |
| Events list card | "Edit" | "View" (pick 1B) |
| Edit page browser tab | "Edit event · Eventar" | "View event · Eventar" (pick 1B, round 2) |
| "This event is cancelled. Its details can no longer be changed." | At the bottom, under Venue (1080 px from the top at 375 px; 687 px at 1280) | Under the event title (324 px at 375; 191 px at 1280) (pick 2B) |
| "Analytics (after the event)" disabled button | Shown | Hidden (pick 3B, round 2) |
| Error text when a save hits a cancelled event | Single-body Save and the wizard claimed "credits were issued" | Both translate `event_cancelled` (`lib/cpd/rpcErrors.ts`) |

### Everywhere (not only cancelled events)
- **Email delivery table** (`components/details/EmailDeliveryStrip.tsx`): each count column is a fixed `w-24` (6rem), so the counts sit an even 96 px apart instead of about 200 px on a wide screen (pick C).
- **Glass navigation** (`.glass-nav` in `app/globals.css`, used by `components/shell/SiteNav.tsx`, which backs every shell): `saturate(2.2)` → `saturate(3.74)` in light, `saturate(1.9)` → `saturate(3.23)` in dark (both dark selectors). The nav's `rounded-full` became `rounded-xl` (1rem, `--radius-xl`). Nav height stays 62 px, top 10 px on web, bottom bar top 728 px at 375×800.
- **Edit page tab title** also reads "View event" for any role that cannot change the event (`canWriteEvent` false: `body_admin`, `auditor`, a member on another member's event). A published event the user can change keeps "Edit event".

### Commits (all on `origin/main`)
| SHA | Title | Files | Lines |
|---|---|---|---|
| `4d058484` | fix(cpd): a cancelled event's accreditation cannot be changed | 13 | +329 −14 |
| `0aa566b5` | fix(events): a cancelled event says View, and its accreditation card drops what is not true | 9 | +104 −68 |
| `8b66c665` | fix(events): a cancelled event's tab, reason line and Analytics button say what is true | 4 | +56 −8 |
| `dd54fc0a` | style(nav): glass nav saturation +70% and 1rem corners | 2 | +8 −7 |

Push history this session: `4d058484` (first push), `0aa566b5`, `0b243f03`+`8b66c665` together (fast-forward from `dd597542`), `dd54fc0a` (fast-forward from `8b66c665`). Every push was `git push origin <sha>:main` after `git merge-base --is-ancestor origin/main <sha>`.

## Files changed, by commit

### `4d058484` (option C, "UI and database")
- `supabase/migrations/20261212000000_freeze_accreditation_if_cancelled.sql` (117 lines): extends the four accreditation freeze triggers to refuse writes when the parent event's `status = 'cancelled'`. Raises `22023` with detail `event_cancelled`. Applied with `supabase migration up --local`. NOT on Seoul.
- `tests/rls/cancelled_event_accreditation.rls.test.ts` (116 lines): the database refuses the RPC and the direct write on a cancelled event; deleting a cancelled event still cascades.
- `lib/cpd/rpcErrors.ts` (+3) and test (+8): maps `event_cancelled` to the cancelled-event message.
- `app/events/[id]/details/cpdActions.ts` (+9, small removals) and test (+7): the single-body Save translates the new error.
- `components/details/CpdAccreditationSection.tsx` (+12) and test (+15): a `cancelled` prop locks the card and shows the cancelled line.
- `app/events/[id]/details/page.tsx` (+3) and test (+25), `app/events/[id]/edit/page.tsx` (+9) and test (+11): pass `cancelled`, set `canAccredit = canSetAccreditation(staff.role) && writable && !cancelled`, and choose the cancelled lock line.
- `docs/db/SCHEMA_SUMMARY.md` (+8): records the freeze.

### `0aa566b5` (picks 1B, 2C, 3B, D, email table C)
- `app/events/[id]/details/page.tsx`: `<ActionToolbar ... writable={writable && event.status !== 'cancelled'} />` with a comment for pick 1B. `writable` only switches the Edit/View label and icon in the toolbar.
- `app/events/[id]/edit/page.tsx`: breadcrumb `{ label: writable && !cancelled ? 'Edit' : 'View', icon: writable && !cancelled ? SquarePenIcon : EyeIcon }`.
- `components/dashboard/EventsHome.tsx`: `{e.writable === false || e.lifecycle === 'cancelled' ? 'View' : 'Edit'}`.
- `components/details/CpdAccreditationSection.tsx` (+129 lines, mostly the re-indent for D):
  - `{!cancelled && (<p>...earn credit automatically...</p>)}` (2C).
  - `{multiBodyConfigured && !cancelled && (<p blue note>)}`, comment corrected (3B).
  - the whole single-body `<form>` wrapped in `{!(cancelled && multiBodyConfigured) && (...)}` (D).
- `components/details/EmailDeliveryStrip.tsx`: count `th` gets `w-24`, with a comment (C).
- Tests:
  - `CpdAccreditationSection.test.tsx`: the cancelled test asserts no subtitle; new test "a cancelled multi-body event shows the cancelled line, not the wizard note" asserts no wizard text, no body or hours label, no Save.
  - `EventsHome.test.tsx`: renamed "a cancelled event offers Details and View but no Check-in", asserts View with href `/events/x1/edit`.
  - `edit/page.test.tsx`: the cancelled test asserts the last breadcrumb label is `'View'`.
  - `details/page.test.ts`: `findAll` also matches by function name (`typeof el.type === 'function' && el.type.name === type`); asserts `findAll(out.tree,'ActionToolbar')[0].props` matches `{ writable: !cancelled }`.

### `8b66c665` (round 2: 1B tab title, 2B cancelled line, 3B Analytics)
- `app/events/[id]/edit/page.tsx`:
  - `export const metadata = { title: 'Edit event', robots }` replaced by `export async function generateMetadata({ params })`. It calls `requireStaff()`, reads `events.status, created_by, organisation_id` with `supabaseServer()`, and returns `{ title: 'View event', robots }` when the event is cancelled or `!canWriteEvent(staff, event)`; otherwise `'Edit event'`. Any throw (signed out, not staff) falls back to `'Edit event'`. The read error is swallowed on purpose with `// eslint-disable-next-line no-restricted-syntax -- metadata is decoration`, the same pattern as `app/(public)/events/[id]/page.tsx:23`. `robots` stays `{ index: false, follow: false }` on every path.
  - Header: after the date line, `{writable && cancelled && (<p className="mt-sm flex items-center gap-xs font-body-md text-body-md text-on-surface-variant"><Icon name="lock" .../>This event is cancelled. Its details can no longer be changed.</p>)}`.
  - The bottom lock block's condition became `writable && event.status !== 'draft' && !cancelled`, and its text is fixed to "Details are locked after publishing." (the cancelled branch moved up).
- `app/events/[id]/details/page.tsx` (ActionToolbar, about line 634): `) : lifecycle !== 'cancelled' && (` before the disabled `<span>` "Analytics (after the event)", with a comment. `canAnalytics = lifecycle === 'completed'` is unchanged.
- Tests:
  - `edit/page.test.tsx`: imports `generateMetadata`; the cancelled test asserts the line sits inside the first `header` and appears exactly once; new `describe('the tab title follows the breadcrumb')` with `it.each`: organiser_admin draft → Edit event, organiser_admin published → Edit event, organiser_admin cancelled → View event, auditor draft → View event; each also asserts `robots` `{ index: false, follow: false }`.
  - `details/page.test.ts`: renders the ActionToolbar element (`bar.type(bar.props)`) and asserts "Analytics (after the event)" is present iff not cancelled.

### `dd54fc0a` (glass B)
- `app/globals.css`: three `backdrop-filter` pairs changed (light `.glass-nav`, `:root.dark .glass-nav`, the `prefers-color-scheme: dark` copy), one comment added. The `prefers-reduced-transparency: reduce` block is untouched, so users who ask for less transparency still get the solid fill.
- `components/shell/SiteNav.tsx:90`: `rounded-full` → `rounded-xl`.
- Other `.glass-nav` users: `app/dev-preview-uiport/ux-02/parts.tsx:236` (dev preview, keeps its own `rounded-full`, not changed); `components/shell/SiteFooter.tsx` only mentions the class in a comment.

## Key Decisions (Ivan's picks, verbatim where short)

| Round | Question | Options shown | Pick |
|---|---|---|---|
| 1 | How to stop a cancelled event's accreditation changing | A UI only, B database only, C UI and database | **"C: UI and database"** |
| 2 | Edit label on a cancelled event | A keep, B View in three places, C … | **1B** |
| 2 | Card subtitle on a cancelled event | A keep, B reword, C hide | **2C** |
| 2 | Blue wizard note on a cancelled event | A keep, B hide, C … | **3B** |
| 2 | Email delivery count columns ("fix the spacing between the col") | A keep, B …, C fixed 6rem | **"C"** |
| 3 | What 3B leaves behind on a multi-body event (locked single-body fields with stale values) | … D hide fields and Save | **"D"** |
| 4 | Browser tab title | A keep "Edit event", B "View event" when nothing can change, C always "Event" | **1B** |
| 4 | Cancelled line position | A bottom, B under the title, C grey note under the title | **2B** |
| 4 | Disabled Analytics button | A keep, B hide, C "No analytics: event cancelled" | **3B** |
| 5 | Glass nav | A keep, B saturation +70% and 1rem corners, C saturation +70%, pill kept, crisper rim | **"Glass B"** |
| 5 | Colour | A keep Eventar blue, B explorer palette in the blue roles | **"keep colour"** |

Pushes: "Push it" after `4d058484`, after `0aa566b5`, after `8b66c665` (asked first because it also carried `0b243f03`), after `dd54fc0a`.

Rejected alternatives and why:
- Tab title C ("Event" for everyone): no database read, but drops "Edit" for people who can edit.
- Cancelled line C (grey note): styled like the card's reason line; B kept the existing plain line with its lock icon and moved it.
- Analytics C (relabel): a disabled button that only says "no" adds a control with no action.
- Glass C (pill kept, crisper rim): Ivan wanted sharper edges as corner shape.
- Colour B: overrides the locked Frontend Design Standard (Q31/Q32); the gold has no role in Eventar.

## What We Tried (chronological, including failures)

1. **Option C database probe first.** A local-stack test proved `set_event_cpd_config` and the multi-body wizard functions accepted writes on a cancelled event. Then the freeze migration, then UI.
2. **Artifact for picks 1-3 and the email table** (template `b11/tpl.html`). Failure: email option C drew the same as B, because `w-full` on the Purpose column overrode the fixed widths. Fix: apply only the fixed 6rem widths for C.
3. **Option D artifact.** Failure: the card lookup used `#cpd-body`, which option D removes, so the after frame threw page errors. Fix: look the card up by `#cpd-role-why`. Second failure: option B wrongly added the blue note to the single-body event. Fix: apply it only when the card text matches "multiple bodies".
4. **Frames for `0aa566b5`.** Failure: the frames script pointed at a deleted fixture (the `sed` did not match `ID = ..., MB = '...'`). Fix: corrected the MB id. Failure: the temporary revert was not yet served (HMR lag). Fix: the script waits until `curl` shows `id="cpd-body"`. Failure: `head -1` on the frames script caused EPIPE before screenshots. Fix: redirect output to a file instead.
5. **Agent dispatch blocked** by a hook demanding a `Budget:` line. Fix: every agent prompt carries "Budget: max tool calls, scope, prefer text over screenshots, report partial findings at the cap".
6. **Round 4 artifact** (`b12/tpl.html`). Failure: readout race `Cannot read properties of null (reading 'scrollY')` (13 page errors). Fix: read `getBoundingClientRect().top` only. Failure: artifact scrolled sideways at 375 (473 px). Cause: grid columns `1fr` and the URL span with no `min-width`. Fix: `minmax(0,1fr)` columns and `min-width:0` on `.url`.
7. **Round 4 implementation**: tests first (6 failing for the right reasons), then the three changes, 67/67 in the two files.
8. **Backtest query typo**: `id='65768166'` is not a UUID (`invalid input syntax for type uuid`). Fixed by selecting a future published event in the same organisation (`51a32795-ac71-452d-b1e7-cf182c10c69a`).
9. **Palette explorer**: the page in Ivan's screenshot was not found (`list_artifacts` for "Palette", "glass", "contrast", "Explorer": none; grep over `~/Desktop`, `~/Downloads`, `~/Documents`, `~/Eventar`, the session temp folder for "WCAG Contrast Explorer" and `C7E8FF`: none; transcripts matched only this session's own copies). It was probably made in a claude.ai chat.
   - First attempt: rebuilt the explorer as a standalone artifact with big colour blobs. Ivan: "no need to revamp everything, just some touches to make it more vibrant".
   - Second attempt: blobs removed, faint tints only. Ivan: **"im asking you to apply to the platform, not rebuild this for me to see here"**. Lesson recorded below.
   - Third: captured the real Eventar landing and `/events`, built options on `.glass-nav` and the real tokens. Ivan picked Glass B, kept colour.
10. **Capture failed** first with `ERR_CONNECTION_REFUSED` on :3100: the dev server was down. Restarted with `preview_start { name: "eventar-noreview" }`, then captured `/` (34022 chars) and `/events` (40596 chars, the public events list, not the staff page; relabelled).
11. **Glass artifact**: page errors `Cannot read properties of null (reading 'getComputedStyle')` from rapid clicks. Fix: skip the readout when `ib.contentDocument !== b`. Readout showed `3.35544e+07px` for the pill radius; now prints "full pill".
12. **Glass frames, stale CSS**: after `git stash push -- app/globals.css components/shell/SiteNav.tsx`, the served stylesheet kept the new saturation; rewriting the file did not help within 90 s; then the old CSS appeared late, after the stash pop. Fix that worked: append a newline to `app/globals.css`, load the page, remove it (memory `turbopack-stale-globals-css`), then wait until the served chunk `/_next/static/chunks/%5Broot-of-the-server%5D__*.css` contains `saturate(3.74)`. The before frames were simulated by injecting the old values (`saturate(2.2)`, `saturate(1.9)`, `border-radius:9999px`) over the live page, captioned as simulated.

## Evidence & Data

### Gates
| Commit | tsc | eslint | vitest | check:ui-* | next build | ponytail | Reviews |
|---|---|---|---|---|---|---|---|
| `0aa566b5` | 0 | clean | 614/614 (changed folders); full run had 6 load-contention failures in untouched login and NewEventForm files, 149/149 alone | primitives, units, sizes pass | 0 | lean, net −0 | dev lens 0 blockers; user lens 0 blockers |
| `8b66c665` | 0 | clean (details, edit) | 618/618 (`components/details`, `components/dashboard`, `app/events/[id]`) | pass | 0 (`/events/[id]/edit` dynamic) | nothing to cut, net −0 | NOT RUN (see §0 Decide 2) |
| `dd54fc0a` | not run (CSS + one class) | `SiteNav.tsx` clean | 74/74 (`components/shell`, `app/page`) | pass | NOT RUN | nothing to cut, net +1 (comment) | NOT RUN |

`check:ui-colours` fails only on the other session's `services/rag_api/.venv`; it also fails at HEAD without this work.

### Live backtests on :3100 (local stack)
| Check | Result |
|---|---|
| `curl /events/ddb1de07-441c-449f-ba5d-63348cc56742/edit` (cancelled) title | `<title>View event · Eventar</title>` |
| `curl /events/51a32795-ac71-452d-b1e7-cf182c10c69a/edit` (published, future) title | `<title>Edit event · Eventar</title>` |
| Cancelled line position, edit page | 1280: 687 → 191 px; 768: 701 → 181 px; 375: 1080 → 324 px from top |
| Event Manager toolbar children heights | before `44/44` (Edit/View + Analytics), after `44` |
| Sideways overflow | 0 at 1280, 768, 375, before and after |
| Glass nav computed style, after | light `blur(30px) saturate(3.74)`, dark `blur(30px) saturate(3.23)`, `border-radius: 16px`, height 62, top 10 (web) / 728 (375×800) |
| Served CSS chunk after the fix | 4× `saturate(3.23)`, 2× `saturate(3.74)` |

### WCAG numbers computed for the palette option (not applied)
| Pair | Now | Explorer mapping |
|---|---|---|
| white on primary fill | #0070F3: 4.55:1 | #1F7BB8: 4.58:1 |
| ink on white | #1C3C94: 9.89:1 | #0F3A57: 11.91:1 |
| on-container text on container | #23449D on #E8F0FB: 7.67:1 | #0F3A57 on #E6F1F9: 10.39:1 |
| primary on container | n/a | #1F7BB8 on #E6F1F9: 4.00:1 (fails AA for text; primary is a fill role, not text) |
| ink on Light | n/a | #0F3A57 on #B7D5EB: 7.79:1 |
| primary on #FAFAFA | n/a | 4.39:1 |
| Gold #D4B32A on white | n/a | 2.04:1 (no role; left out) |

Explorer swatch maths: HSV(205°, 22%, 92%) = **#B7D5EB** (the explorer's own subtitle said 92% but its swatch was #C7E8FF at 100%). The explorer's printed ratios for Main, Accent and Dark did not match their hex codes under the WCAG formula (e.g. #1F7BB8 vs white is 4.58:1, not the 4.67:1 it printed).

Token mapping that colour B would have used (light theme only): `--primary #1F7BB8`, `--primary-ink #0F3A57`, `--on-primary-container #0F3A57`, `--primary-container #E6F1F9`, `--primary-fixed #E6F1F9`, `--primary-fixed-dim #B7D5EB`, `--on-primary-fixed-variant #0F3A57`, `--tertiary #1F7BB8`, `--tertiary-container`/`-fixed #E6F1F9`, `--tertiary-fixed-dim #B7D5EB`, `--surface-tint #0F3A57`. Not covered: dark tokens and the hard-coded hero glow `rgba(108,170,239,…)` / `rgba(28,60,148,…)` values in `.hero-ground`, `.hero-atmo`, `.app-atmo`, `.ledger-window`.

### Artifact fidelity (the before frames versus the live pages)
| Artifact | 375 | 1440 |
|---|---|---|
| Round 4 (edit, details) | 12 rows same, 25 rows same | 12 same, 25 same |
| Glass (landing, /events) | 18 rows same, 4 rows same | 18 same, 4 same |

Every published artifact passed: 0 page errors after the fixes, controls 46 px tall with 8 px gaps, no sideways scroll at 375, secret scan 0 hits for `eyJ…`, `sb_secret_`/`sb_publishable_`, `auth-token`, `supabase.co`, emails, `/invite/` tokens.

### Published artifacts (all private to Ivan)
| Purpose | URL | Status |
|---|---|---|
| Round 4: tab title, cancelled line, Analytics | https://claude.ai/artifact/35W1Svyf5iCSHfBPHRy3t3 | picked 1B 2B 3B, applied |
| Explorer rebuild (wrong target) | https://claude.ai/artifact/2N185Kd6kXsgqDh7V7Z6z1 | superseded; Ivan wanted the platform |
| Glass nav and explorer palette on live Eventar | https://claude.ai/artifact/EWymnhmrTmrDHb6TTiQrCf | picked Glass B, colour kept, applied |
| Earlier rounds (option C; 1B/2C/3B with the email table; D) | in the pre-compaction transcript `b55790ec-…jsonl` | applied |

### Scratch files (session scratchpad, may be cleared)
- `<scratchpad>/b11/` — round 2 templates (`tpl.html`, `tpl2.html`, `tpl3.html`), `build.mjs`, `check*.cjs`, `fid*.cjs`, `frames.cjs`.
- `<scratchpad>/b12/` — round 4 `tpl.html`, `index.html`, captures in `cap/`, frames in `frames/`.
- `<scratchpad>/b13/` — glass `tpl.html`, `index.html`, captures `cap/_.json` and `cap/_events.json`, frames in `frames/` (`before-*` simulated, `after-*` live).
- `<scratchpad>/pal/` — the superseded explorer rebuild.

### Local database state at handoff
- `credit_ledger` rows: 1901.
- Events with a `ZZ%` title: 31, all from older walks (ZZ-WALK 2026-11-15, ZZ-RT and ZZ-UL 2026-11-25, ZZ-R5 2026-11-30, ZZ-R6 2026-12-01, ZZ-A 2026-12-06, kept on purpose). None from this session; this session's disposable fixtures were deleted after use.
- Latest local migration: `20261212000000` (this session), before it `20261211130000` (another session).
- The cancelled fixture used for frames, `ddb1de07-441c-449f-ba5d-63348cc56742` ("UL-B2 Draft minimum"), is pre-existing local data, not created here.

## Discoveries & Gotchas

- **Next 16 metadata:** a route segment cannot export both `metadata` and `generateMetadata` (`node_modules/next/dist/docs/01-app/03-api-reference/04-functions/generate-metadata.md:111`). Metadata may stream after the first UI (line 48); `htmlLimitedBots` controls that and was left at its default.
- **`ActionToolbar`'s `writable`** only switches the Edit/View label and icon; it gates nothing else. That is why 1B could pass `writable && !cancelled` safely.
- **`computeLifecycle`** returns `'cancelled'` if and only if `status === 'cancelled'`; the toolbar uses `lifecycle`, the edit page uses `event.status`. Both agree for cancelled.
- **Staff test helper:** `findAll` in `details/page.test.ts` now matches function components by `type.name`, so tests can find `ActionToolbar` without exporting it.
- **Stale `globals.css` on :3100** is real and two-way: an edit may never reach the chunk, and a stash/pop may surface the OLD rule minutes later. The newline-append trick forces a rebuild. Always read the served chunk or `document.styleSheets` before shooting frames.
- **`next build` in the same directory killed the :3100 dev server** this session (or coincided with it dying). After any build, check `lsof -nP -iTCP -sTCP:LISTEN | grep -E ':(3000|3100|3200) '` before capturing.
- **`/events` signed-out is the public list**, not the staff events page; the capture script's session did not carry staff cookies for that path. Name pages by what was captured, not by the path.
- **A pill radius reads as `3.35544e+07px`** in computed style; print "full pill" instead.
- **Ivan's palette request meant the platform**, and "touches" means small changes to the existing look, not a redesign. When a screenshot shows a page you cannot find, ask once which product it applies to before building a stand-in.

## Code Analysis (read during the session)

- `app/events/[id]/edit/page.tsx`
  - `StaffEventEditPage({ params, searchParams })`: `requireStaff()` (redirects to `/login` on `NotAuthorizedError`); `z.guid()` check on the id, else `notFound()`; event read selects 27 columns and throws on error; `canManageEvent(event, staff)` else redirect to `/events/${id}/details`.
  - `writable = canWriteEvent(staff, event)`; `readOnly = event.status !== 'draft' || !writable`; `cancelled = event.status === 'cancelled'`; `canAccredit = canSetAccreditation(staff.role) && writable && !cancelled`; `canPublish = canPublishEvents(staff.role)`.
  - Non-writable roles see `eventWriteRefusal(staff.role)` instead of the lock block.
  - The published lock block also lists links (registration close, cancel, create) and the B10 comment: the accreditation clause went, its card with its own Save sits directly below.
- `lib/auth.ts`
  - `canManageEvent(event, staff)` (line 27): `eventar_staff` true; otherwise same `organisation_id`.
  - `canWriteEvent(staff, event)` (line 57): `eventar_staff` true; other organisation false; `organiser_admin` true; members only their own events; `body_admin` and `auditor` false (Q51).
  - `requireStaff(client?)` (line 174).
- `app/(public)/events/[id]/page.tsx:23` `generateMetadata`: the existing pattern the edit page now copies (swallowed metadata read with an eslint-disable comment and a reason).
- `app/events/[id]/details/page.tsx` `ActionToolbar` (about line 634): `canAnalytics = lifecycle === 'completed'`; disabled span class `${base} border-disabled-line text-disabled-ink cursor-not-allowed`.
- `app/globals.css` lines 765-1010: `.hero-ground`, `.hero-zone`, `.hero-atmo`, `.glass-nav` (prefix order: `-webkit-backdrop-filter` first, unprefixed last; reversed order made Lightning CSS emit only the webkit one), `.app-atmo`, `.nav-item`, `.ledger-window`, `heroUp` animation, dark rules through `:root.dark` and `prefers-color-scheme` + `:root:not(.light)`, then `prefers-reduced-transparency: reduce` last.
- Radius tokens (`app/globals.css:282-292`): `--radius-sm .25rem`, `-md .5rem`, `-lg .75rem`, `-xl 1rem`, `-2xl/3xl/4xl 1.25rem`, `-card 1.25rem`, `-control .75rem`.
- Colour tokens (`app/globals.css:324-489`): light `--primary #0070f3`, `--primary-ink #1c3c94`, `--primary-container #e8f0fb`, `--on-primary-container #23449d`, `--tertiary #0e79ec`, `--inverse-primary #6caaef`, `--background #ffffff`; dark `--primary #7fb0f4`, `--on-primary #0b1b3e`, `--background #0a0a0a`.

## Reusable Recipes

### Decision artifact from the live DOM (skill `frontend-decision-artifact-from-live-dom`)
```bash
PW_REQUIRE_FROM=$HOME/.npm/_npx/<hash>/node_modules/ \
  node .claude/skills/frontend-decision-artifact-from-live-dom/scripts/capture-live-dom.mjs <outdir> <path> [<path>...]
node build.mjs <tpl-name> <out-name> key=capturefile,key=capturefile <capdir>   # inlines fonts as base64, fills __PAGE__
```
Then: headless option sweep (every option, both themes, page errors), control heights (≥44 px) and gaps (8 px), artifact `scrollWidth` at 375, fidelity read (before iframe rows vs live rows at 375 and 1440, print `same`/`DIFF`), secret scan outside `data:` URLs, `publish_files`.

### Disposable cancelled multi-body event (local DB only; delete after)
1. DO block: insert a published event in organisation `00000000-0000-0000-0000-000000000001`.
2. As `service_role`: `add_event_accreditation_group`, `add_event_accreditation_row`, `link_accreditation_occurrence` for two authorised bodies.
3. Optionally `update events set accrediting_body_id = <first body>, cpd_hours = 2` (stale single-body values, as in the bug).
4. `update events set status = 'cancelled'` last, because the new triggers refuse accreditation writes afterwards.

### Before/after frames of an uncommitted change
1. `git stash push -q -- <my paths only>`; wait until `curl` shows the old markup (and, for CSS, until the served chunk shows the old rule).
2. Shoot; `git stash pop -q`; `git diff --stat -- <paths>` to confirm the change is back.
3. Wait for the new markup or rule, shoot again. If the CSS will not flip, inject the old values and caption the frame "simulated".

## Artifact readouts at decision time

Round 4 (`35W1Svyf…`), every option at 375 and 1280:
| Option | Tab title | Cancelled line (375 / 1280) | Analytics |
|---|---|---|---|
| A | Edit event · Eventar | bottom, 1080 / 687 px | "Analytics (after the event)" |
| B | View event · Eventar | under the title, 324 / 191 px | (none) |
| C | Event · Eventar | under the title, 332 / 199 px | "No analytics: event cancelled" |

Glass (`EWymnhmr…`), landing and /events, light and dark:
| Option | Light | Dark | Corners | Primary fill (colour B) |
|---|---|---|---|---|
| A | saturate(2.2) | saturate(1.9) | full pill | rgb(0,112,243) |
| B | saturate(3.74) | saturate(3.23) | 16px | rgb(31,123,184) in light; dark unchanged rgb(127,176,244) |
| C | saturate(3.74) | saturate(3.23) | full pill, rim rgba(255,255,255,.95) | same as B |

## Phase completion status
| Check | `4d058484` | `0aa566b5` | `8b66c665` | `dd54fc0a` |
|---|---|---|---|---|
| Dev lens | not confirmed after compaction; check the transcript | ran, 0 blockers | NOT RUN | NOT RUN |
| User lens | not confirmed after compaction; check the transcript | ran, 0 blockers; found the 3 round-4 findings | NOT RUN | NOT RUN |
| Backtest | DB probe + RLS test on local stack | frames on :3100 | titles via curl, positions measured | computed style read |
| Frames sent | yes | yes | yes (8) | yes (6; before simulated) |

## Since the related handoff (`handoff_20261210-event-form-three-steps.md`)
- That session's open items are untouched here: the five user-view findings (stale error banner first), the details-page "Save accreditation" label, B9/B10/B11 rulings.
- The accreditation card it changed to outline "Save accreditation" is the same `CpdAccreditationSection` this session edited; on a cancelled multi-body event that button is now hidden entirely (pick D).

## User Preferences Expressed This Session
- "no need to revamp everything, just some touches to make it more vibrant".
- "im asking you to apply to the platform, not rebuild this for me to see here".
- Kept the locked Eventar blue when offered the explorer palette ("Glass B, keep colour").
- Picks arrive as short codes ("1b,2c,3b", "C", "D", "1B, 2B, 3B") and pushes as "Push it"; push only on that word.
- Standing rules re-applied: artifact before any frontend edit, frames after, 375/mid/desktop numbers, ponytail-review on every diff, professional copy without contractions.

## Not done / Open Questions
1. Seoul apply of `20261212000000` (§0 Decide 1).
2. Dev lens, user lens on `8b66c665` and `dd54fc0a`; backtest of `dd54fc0a` beyond the computed-style read (§0 Decide 2).
3. Full unflagged `vitest run` since `0aa566b5`; `next build` on `dd54fc0a`.
4. Safari and Firefox were not checked for the glass change (`backdrop-filter` prefix order matters; the comment in `globals.css` explains it, and the order was kept).
5. Hero glows and other hard-coded palette values (FDS notes 10+ components hardcode palette values) are untouched; only relevant if colour B is ever picked.
6. Phone bottom bar's nested pill button (§0 Decide 3).
7. `0aa566b5` user-review nits: callout padding, "Reminder + pass" wrapping at 375 (§0 Decide 4).
8. Vault note `Design Language.md` / FDS do not record the glass saturation value; FDS is the authority on navigation. A one-line note there may be wanted (left to the vault-note step below, which records it in this work's own note).

## Where We're Going
1. Ivan answers §0 Decide 1 (Seoul) and Decide 2 (reviews).
2. Claude runs the two lenses on `8b66c665..dd54fc0a`, then full vitest and next build, then reports.
3. Back to the Modern Web Guidance review: the next finding from `modern-web-guidance-sweeps-audit.md` or the five user-view findings in `handoff_20261210-event-form-three-steps.md` §0 (stale error banner first), each through an artifact.

## Next action
Reply "apply to Seoul" or "run the reviews" (§0 Decide 1 and 2).

Closing: repo graph done (2026-12-11) · vault note done (vault: 20 — Roadmap/Cancelled Event Truth + Glass Nav (2026-12-11).md) · vault graph done (2026-12-11)
