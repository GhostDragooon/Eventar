# Handoff 2026-12-09: public agenda, Ivan's 8 picks and centred times (`cf30ec7`)

Prior: `handoff_20261208-agenda-option-b.md`. Session: the decision artifact "Agenda option B: eight decisions" (private, https://claude.ai/artifact/PEL9jsFty4ssQCZqWcvove), Ivan's picks, plus his request "for the time block make the text centered align".

## §0 Ivan's action list

**Decide (recommendation first).**
1. The /events day tabs have the same clipped focus ring (same scrolling tab row). Recommend the same fix there: ring inside the tab, side padding. Not applied; needs your go.

**Execute (only you).**
1. Push needs your go: `465f1c6`, `6e0cfe8`, `cf30ec7` and this docs commit.

**Queued for Claude.**
- Nothing for the agenda. The `ZZ-agenda-B` fixture is deleted (local).

**Other sessions.** The B9 RAG sessions committed `2d123d9` during this work. Their uncommitted `lib/forms/fillPdf*` and their PROJECT_STATE line were left alone.

## Ivan's picks (2026-12-08)
1. Zone line: kept ("All times in Asia/Hong_Kong (GMT+8).").
2. Session type labels: kept in Title Case.
3. Session lead: "Host: Dr Ho Wing-sze".
4. Type filter: radio group (`role="radiogroup"`, roving tab index, arrow keys, Home and End through `lib/tabKeys.ts`); a day switch resets to All. Clicking the day already shown keeps the choice.
5. Breaks count as Now ("Now: Morning break", Now badge on the break card). Next still names sessions only. Ended sessions are not muted.
6. Filter shown only when the day has 2 or more types and 4 or more sessions.
7. Day tabs: focus ring drawn inside the tab (`outline-offset: -0.125rem`), tabs get `px-sm`, row gap `gap-sm` (text spacing unchanged at 24 px).
8. Narrow parallel label: "2 sessions at the same time".
9. Time cell text centred (`text-center`; 18 px free each side in a 116 px cell).

## What was done
- `components/event-discovery/AgendaView.tsx`: items 3 to 9. The filter chips are raw `<button role="radio">` (a Toggle sets `aria-pressed`, which a radio must not carry), styled with `cn(toggleVariants(), …)`; computed styles match the old Toggle chips exactly (bg, colour, border, 44 px, radius). `ui-primitive-allow` comment on the button.
- `AgendaView.test.tsx`: 4 new tests, 2 changed.

## Evidence
- Tests: 10 in the file. Against the committed component, 5 fail (radio and reset, hidden filter, `Host:`, parallel label, break as Now); the re-click assertion fails against a reset-always `pickDay`.
- Gates on a clean copy of HEAD plus the 2 files: tsc 0; eslint 0 errors; vitest unflagged 2653 passed, 799 skipped; `check:ui-sizes`, `-colours`, `-primitives`, `-units` (54 px, baseline 55) pass; `next build` 0. Two earlier full runs lost 2 and 6 `NewEventForm.test.tsx` tests to machine load (that file passed 78 of 78 twice alone, and the third full run was green). `test:rls` not in scope (no DB change).
- Live on :3100, fixture, clock fixed at Thu 11:05: "Now: Morning break", Now badge on the break, `Host:`, centred times; a day switch after picking Workshop shows All; tab ring `solid`, offset -2 px, inside the tab. Spacing at 375, 768, 1440: zero overflow, 12 controls, none under 44 px, 8 px gaps, tab row scrolls 0 px vertically.
- Frames sent: 1440, 375 and tab focus, before and after. They predate the two dev-lens fixes, which change no rendering.
- Dev lens (code-reviewer agent): no blocking bugs. Fixed: clicking the current day reset the filter; arrow keys duplicated `nextTab`; added a roving tab index assertion. Not changed: `gap`/`px` token pairs that tailwind-merge does not resolve (spacing tokens not registered in `lib/utils.ts`; old behaviour, CSS order gives the same result).
- User lens: the decision artifact was the user-perspective review of these exact changes; no separate agent ran.
- Backtest: read-only UI; no data path changed.

## Not done
- Safari and Firefox not checked. Push.

Graph notes: repo graph by bare `graphify update .` at `cf30ec7` (12723 to 12805 nodes, 13944 to 14145 edges, INFERRED 253 to 296; `Built from commit` matches). Vault graph: existing note changed, `graphify cluster-only .` only: 931 nodes, 1613 edges, INFERRED 144, all unchanged; backup in the vault `graphify-out/2026-12-09/`. Repo `graphify-out/` not committed (peer-managed). Fixture `ZZ-agenda-B two-day conference` deleted locally (set to draft, 19 blocks and the event deleted).

Closing: repo graph done (2026-12-09) · vault note done (/Users/ivan/Desktop/Eventar/20 — Roadmap/Public Agenda Option B (2026-12-08).md) · vault graph done (2026-12-09)
