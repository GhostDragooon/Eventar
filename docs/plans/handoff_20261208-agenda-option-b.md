# Handoff 2026-12-08: public agenda, option B (`465f1c6`)

Prior: `handoff_20261207-b9-s2b-seed.md`. Session: review of `Eventar_Agenda_Redesign_Agent_Prompt.md`, then Stage A discovery, a decision artifact, Ivan's picks (B tinted time column, sentence case, 48rem breakout) and "Build B now".

## §0 Ivan's action list

**Decide (recommendation first).** Each one changes approved copy or behaviour, so none was applied. Next step: one interactive decision artifact for all of them.
1. **Zone line copy.** Now "All times in Asia/Hong_Kong (GMT+8)." The user lens says practitioners do not read IANA ids. Recommend a readable name, "All times are Hong Kong time (GMT+8).", from a small map with the IANA id as fallback. The page header shows the same id; change both or neither.
2. **Session type labels.** "Opening Ceremony", "Case Presentation", "Meet the Expert" are Title Case beside sentence-case titles. They come from `labelForBlockKind` in `lib/agenda.ts`, which the organizer editor also uses. Recommend sentence case everywhere (one sweep, `ui-label-rename-sweep`).
3. **"Host" label.** Now "Host Dr Ho", grey "Host". The old page said "Chair:"; the organizer form says "Host / Chairperson". Recommend "Chair: Dr Ho".
4. **Filter semantics and carry-over** (dev and user lens agree). Single-choice chips announce as independent toggles; a type missing on the next day silently resets to All, a type present is kept. Recommend radio semantics (`role="radiogroup"`, arrow keys) and reset to All on every day switch.
5. **Now/Next.** Breaks never show as "Now" (11:05 in the morning break shows only "Next"); ended sessions look like upcoming ones. Recommend "Now: Morning break" and muted ended sessions on the live day.
6. **Filter on small agendas.** A two-session day still shows "All | Keynote | Lecture". Recommend: show the filter only when the day has 4 or more sessions.
7. **Day-tab focus ring.** The sideways-scrolling tab row clips the ring's top and bottom (the /events tabs have the same pattern). An inset ring was prototyped and rejected (covers the underline, touches the text; frame sent). Options: inset ring plus tab padding; or tabs wrap instead of scroll.
8. **Parallel label at narrow widths.** "2 parallel sessions at the same time" is redundant. Recommend "2 sessions at the same time".

**Execute (only you).**
1. Push needs your go: `git push origin 465f1c6:main` (plus the docs commit).

**Queued for Claude.**
- On your picks: build the decision artifact (items 1 to 8), then apply.
- Delete the fixture after the decisions: `delete from agenda_blocks where event_id='08d21da3-31d7-4b74-95c1-4813eff91391'` is refused on a published event (draft-only trigger), so set the event to draft first, then delete blocks and event. Local only.

**Other sessions.** B9 RAG session committed `ce24c21`, `9fe22f2` (RAG evaluation JSON only) during this work. Its uncommitted `lib/forms/fillPdf*` and its PROJECT_STATE line were left alone.

## What was done
- `components/event-discovery/AgendaView.tsx` (new, client): day tabs for multi-day events (the /events tab pattern, `lib/tabKeys.ts`); session type filter on the `Toggle` primitive, breaks never filtered; Now/Next box and Now badge on the live day, clock read after mount, 30 s tick, first tick opens the live day; overlapping sessions in a grid through container queries (2 columns from 31.25rem, 3 from 43.25rem, 4 or more stack); `<time datetime>` with the venue offset; labels from fixed names, not ICU (hydration safe).
- `lib/agenda.ts`: `groupByDay` (venue zone), `clusterByOverlap` (strict overlap), `layoutCluster`.
- `lib/eventJsonLd.ts`: schema.org Event, sessions as `subEvent`, performer names, `<` escaped, address falls back to city and country. Rendered only for published events.
- `app/(public)/events/[id]/page.tsx`: agenda breaks out to 48rem (`max(100%, min(48rem, 100vw - 4rem))`); text column unchanged.
- Spec deviations kept from the artifact: existing underline tabs; Geist tabular figures, not mono; no sticky time text.

## Evidence
- Tests: 20 new (agenda layout 9, JSON-LD 5, AgendaView 7 with fixed clocks). JSON-LD failed first (module missing); five mutants of AgendaView (no live day, no parallel, no filter, no arrows, no Now) each failed exactly one test.
- Gates on a clean copy of HEAD plus the 7 files (manifest `scratchpad/gate/manifest2.txt`): tsc 0; eslint 0 errors, 11 old warnings; vitest unflagged 2650 passed, 799 skipped; `check:ui-sizes`, `-colours`, `-primitives`, `-units` (54 px, baseline 55) pass; `next build` 0. `test:rls` not in scope (no DB change).
- Live on :3100 (fixture `ZZ-agenda-B two-day conference`, 19 blocks): zero overflow at 375, 768, 1440; agenda 768 px centred at 1440, 704 at 768; tabs and chips 44 px, 8 px gaps; badges 32 px; 3-column cluster in grid at 768 and 1440, stacked at 375; no page errors.
- Backtest: served HTML has one JSON-LD block, 15 `subEvent` for 15 session rows in the DB (4 breaks left out), 12 with performers; no Now box in server HTML.
- Dev lens: no bugs; fixed: tab row 1px vertical scroll, ICU-dependent labels, `role="list"` on the display:contents list, address fallback, memoised day grouping, a DST test (Europe/London). Not applied: toggle-group semantics (item 4), ids not `useId` (one agenda per page).
- User lens: findings are items 1 to 8 above.
- Frames sent: before/after 375 and 1440, fixture 375/768/1440 with Now/Next, tab focus before/shipped/prototype.

## Not done
- Decisions 1 to 8. Push. Safari and Firefox not checked. Fixture kept for the decision artifact.

Graph notes: repo graph by bare `graphify update .` at `465f1c6` (12686 to 12723 nodes, 13849 to 13944 edges, INFERRED 244 to 253; `Built from commit` matches). Vault graph: note merged with `merge-vault-note.py` (targets `02___decisions_log`, `30_reference_frontend_design_standard`), then `graphify cluster-only .`: 930 to 931 nodes, 1611 to 1613 edges, INFERRED 144 unchanged, 69 communities; curated graph backed up to `graphify-out/2026-12-08/` in the vault. Repo `graphify-out/` not committed (peer-managed).

Closing: repo graph done (2026-12-08) · vault note done (/Users/ivan/Desktop/Eventar/20 — Roadmap/Public Agenda Option B (2026-12-08).md) · vault graph done (2026-12-08)
