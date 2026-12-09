# Handoff 2026-12-09: Modern Web Guidance sweep A round 3 and its review fixes (`52d425c`, `20b973b`)

Prior: `handoff_20261206-sweep-a-round2-organizer.md`. Audit copy: `modern-web-guidance-sweeps-audit.md` (status row for A1 to A6, A8, A9, A21). Decision artifact (private): "Round 3 review: two decisions", https://claude.ai/artifact/YVCpvMUGVaT4pAjpJjCGGQ.

## §0 Ivan's action list

**Decide (recommendation first).**
1. Organizer-walk findings from the user lens (all older than Round 3, none investigated yet). Recommend one round in this order: the time trigger's accessible name (important: a screen reader never hears the chosen time, and the end time always says "pick a start time first"), focus starting on the red confirm button, the selection bar's Tab order, then the small nits. Each comes back to you with evidence and an artifact before any change.
2. ConfirmDialog nit from the dev re-review: `pending` and `confirmDisabled` are not kept during the 200 ms close fade, so a blocked confirm can look enabled while it fades. Cosmetic. Recommend leaving it.

**Execute (only you).**
1. Push needs your go: `20b973b` (the two review fixes) and this docs commit. `52d425c` is already on `origin/main`.

**Queued for Claude.**
- Nothing for Round 3. Still open from earlier rounds: B9, B10, B11 rulings; "Organiser" spelling in docs, `CLAUDE.md` and skills; email subject contraction at `app/(public)/events/[id]/actions.ts:300`; Safari and Firefox not checked; the ZZ-A fixture waits for "everything is ready".

**Other sessions.** A peer session (`0f60bc39`) ran `test:rls` at about 11:31 HKT: it added `F1-F5 Fixture …` and `Eligibility Fixture …` events and 3 `credit_ledger` rows locally. The local DB now holds 181 `F1-F5 Fixture%` events since 2026-09-18 (a known leak from `tests/cpd/award_f1_f5_gate.rls.test.ts`). Not mine, not touched. The agenda fork pushed `dd36f42`; the RAG fork committed `53c7191` locally. Their files were left alone. One slip: my edit script truncated the working copy of `PROJECT_STATE.md` (it opened the file for writing before reading it). I restored it at once from `HEAD` plus the peer's uncommitted B9 real-form line, copied verbatim from the diff taken minutes earlier; `git diff` then showed only that one line again. That line is still uncommitted and not in this commit.

Graph notes: repo graph by bare `graphify update .` at `ed17f4a` (two peer RAG commits landed after `20b973b`): 12812 to 12917 nodes, 14151 to 14425 edges, INFERRED 296 to 346; `Built from commit` matches. Vault graph: existing note changed, `graphify cluster-only .` only: 931 nodes, 1613 edges, INFERRED 144, unchanged; backup in the vault `graphify-out/2026-12-09/`.

## Round 3 (`52d425c`, pushed 2026-12-07)
Ivan's picks: dialogs B (base-ui Dialog for `ConfirmDialog` and `Dialog`, covers A21), toast A (patch in place), pickers A (keyboard fixes), menus A (base-ui Menu for "+ More", `RecordActionsMenu`, `SplitActionButton`).
- `components/ui/ConfirmDialog.tsx`, `components/ui/Dialog.tsx`: base-ui Dialog. Focus trap, page hidden from screen readers, scroll lock, Escape and backdrop close, focus return. Hand-built Tab trap and WAAPI animation removed.
- `components/ui/toast.tsx`: each toast owns its timer; pauses on pointer and focus; dismiss button 44 x 44 (toast 44 px tall, was 60).
- `components/event-form/TimePicker15.tsx`: list takes focus, `aria-activedescendant`, Home, End, PageUp, PageDown, Tab closes, Escape and pick return focus.
- `components/event-form/DatePicker.tsx`: one tab stop in the grid, arrows, Home and End within the week, PageUp and PageDown by month, `dayLabel` ("Wednesday 9 December 2026", built from parts so Node and Chrome agree).
- `components/event-form/AgendaSection.tsx`, `components/actions/RecordActionsMenu.tsx`, `components/actions/SplitActionButton.tsx`: base-ui Menu (desktop); the phone Sheet branch unchanged.

## Phase-completion checks on `52d425c`
- **Dev lens:** 7 findings. Two verified by execution and fixed in `20b973b` (below). Nits 3 and 4 fixed with them. Nit 5 (toast tests check class names; no disabled Menu.Item test) left. Pre-existing: Escape and the backdrop still cancel while a confirm is pending (EventsHome, EmailSendControls); hydration risk from `new Date()` in an inline DatePicker with no value.
- **User lens (organizer walk, keyboard and mouse, read-only):** everything Round 3 changed worked: dialog trap and return, time list, date grid, "+ More" menu, toast pause. No keyboard traps. Findings, all older than Round 3 or unknown: time trigger name (important), focus on the red confirm button, Delete dialog "Cancel" next to the "Cancel" toolbar action and singular title with plural body, selection bar before the list in Tab order, "+ More" rows 40 px and date cells 43 px, toast not reachable by Tab and a contraction in the pricing toast, a past date can be picked, "Open date" reads as an instruction. `RecordActionsMenu` and `SplitActionButton` are not used on any page, so they were not walked.
- **Backtest:** read-only live checks on :3100 (review mode), Chrome via playwright-core. No data writes; every confirm closed with Keep or Escape.

## Review fixes (`20b973b`, local, Ivan's picks 2026-12-09: "A + Fix with nits")
1. **ConfirmDialog went blank while closing.** base-ui keeps the popup mounted for its 200 ms close fade, and callers clear their props on close. Live before: at +20 ms the title was empty, the buttons read "Cancel" and a blank blue pill, opacity 0.98 to 0.76 over the next 40 ms. Fix: keep the content last shown while open (`useState`, adjusted during render) and paint it while closed. Live after: title, "Keep events" and red "Cancel 1 event" stay through the fade; gone at +140 ms. Covers every caller (10 files import it).
2. **DatePicker lost its tab stop one year ahead.** The stop day compared the month only. Live before on /events/new: December 2027 had 0 of 42 stops; Tab from "Next month" went to "Event start time". Fix: compare the year too. Live after: 1 stop; Tab lands on "Wednesday 1 December 2027".
3. Nits: the focused day resets when the value changes from outside the grid; `dayLabel` moved above the `monthCells` doc comment.

Tests (failed first, 3 of 3): `ConfirmDialog.test.tsx` "keeps the last content while the dialog fades out" (stubs `Element.prototype.getAnimations` with a never-ending animation, because jsdom has none and base-ui then unmounts at once), "shows new content when it opens again" (regression guard, passes either way); `DatePicker.test.tsx` "keeps one tab stop when the view is the same month one year later", "moves the tab stop to a value set from outside the grid".

Gates on the working tree before `20b973b`: tsc 0; eslint 0 errors (11 warnings, none in these files); vitest 267 files, 2657 passed, 825 skipped (RLS flag unset); `next build` exit 0. Dev re-review of the diff: no important findings, 84 of 84 tests in the three touched files, two nits (above, §0 item 2).

Live frames sent: `before|after-1-dialog-close.png`, `before|after-2-date-tab.png` (scratchpad `fade/live/`, not kept).

## Lessons
- base-ui popups stay mounted for their exit transition. A component that reads caller state must keep what it showed, or the closing frame paints the cleared state.
- jsdom has no `getAnimations`, so base-ui unmounts at once and an exit-state test passes vacuously. Stub `getAnimations` with a never-ending `finished` promise to hold the popup mounted.
- A tab-stop rule keyed on month alone breaks one year away. Compare month and year.
- The scratchpad can be wiped between sessions: rebuild capture scripts rather than rely on them.

Closing: repo graph done (2026-12-09) · vault note done (/Users/ivan/Desktop/Eventar/20 — Roadmap/Modern Web Guidance Sweeps A and B (2026-12-06).md) · vault graph done (2026-12-09)
