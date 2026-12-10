# Handoff 2026-12-10: event form in three steps, and the edit page's three blue buttons (option A)

**Date:** 2026-12-10 (work ran 2026-12-09 to 2026-12-10)
**Status:** COMPLETED for the two picked items; five user-view findings open, waiting for Ivan's pick
**Chain:** `standalone-evtform3` seq `1`
**Parent:** none, first in chain. Related, not a parent: `handoff_20261209-sweep-a-round3.md` (the organiser walk that started this work)
**Pass:** Deep (session compacted once, 100+ tool calls)

## §0 Ivan's action list

**STATUS:** everything from this session is on `origin/main`. Last push: `dd5e31ad..2b850096` (option A, pushed on Ivan's "Push it", 2026-12-10). The three-step form `6dfc130d` is on `origin/main`, but another session committed and pushed it (see Other sessions). No migration. Nothing deployed. Local fixtures cleaned (`credit_ledger` 1892 before and after).

**Decide (recommendation first)**
1. **The next user-view finding to take to an artifact.** Recommend **the stale error banner** (finding 1, high): after an empty Continue the red "Still needed to continue: ..." list keeps naming fields after they are filled, and no field turns red. Then: timezone copy (2), time list stays open (4), Cancel on steps 2 and 3 (5), step names vs headings (6). Each one goes through an artifact before any edit.
2. **The details page label.** Option A was picked for the edit page. The same component also renders on `/events/[id]/details`. There it now reads "Save accreditation" but stays filled (it is the only save on that page). Recommend: keep it (same card, same job, one name). The other choice is a one-line revert to "Save" on details only.
3. **Older rulings still open** (from `handoff_20261209-sweep-a-round3.md`): B9, B10, B11 in `modern-web-guidance-sweeps-audit.md`; "Organiser" in docs, `CLAUDE.md` and skills; the email subject contraction at `app/(public)/events/[id]/actions.ts:300`; the same focus-ring fix on `/events` day tabs.

**Execute (only you), in order**
1. Nothing is blocked on you. The next step is a pick from Decide 1.

**Queued for Claude**
- On your pick: build the before/after artifact for the chosen finding (from live DOM, per `frontend-decision-artifact-from-live-dom`), then apply, test, frame, commit, and push on your word.
- Safari and Firefox checks of the three-step form were not run.

**Other sessions**
- A peer session committed this session's working files as `6dfc130d` ("feat(events): new-event form as a three-step wizard, 44px step targets") and pushed it. The commit holds this session's final content, including the dev-review fix (`git grep "Validation state only" HEAD` finds it). It was not committed from here.
- Peers had unstaged edits in the tree at handoff time: `docs/plans/handoff_20261209-b9-f4b.md` and `graphify-out/*`. There were also untracked `.claude/autoharness/` folders under `app/events/[id]/checkin/`, `app/events/[id]/details/`, `.claude/skills/`, `docs/plans/` and `docs/plans/rag/`. This session staged none of them.

---

## The Goal

Ivan: "the setup page still looks very busy, better to highlight the primary action and put the secondary in more". The event form (`app/events/new/NewEventForm.tsx`, used by create and edit) showed seven numbered sections at once with a progress rail, and Publish event sat at the very bottom. The goal was one clear next action per screen and a clean split between primary and secondary content. Ivan chose three steps: Event (essentials plus a quieter About group), Programme (agenda and speakers), Attendance & credit (registration period, check-in, CPD). A follow-up review then found the draft edit page showed three filled blue buttons at once. Ivan picked option A to fix that.

## Where We Are

- **Create mode** walks three steps with `EventWizardStepIndicator`. Footer: Cancel (step 1) or Back (steps 2 and 3) on the left. On the right: Save draft (outline) and Continue (filled) on steps 1 and 2; Save draft (outline) and Publish event (filled) on step 3.
- **Role that cannot publish:** on step 3 Save draft becomes the filled button (`saveIsPrimary = lastStep && !canPublish`).
- **Continue** checks only problems on the current step or earlier (`p.step <= step`). **Save draft and Publish** check everything and open the step that holds the first problem (`firstProblem()` → `surface(p)`).
- **Hidden steps stay mounted** (`hidden` attribute), so typed values survive Back and Continue. Proven by test and by the user-view walk (name, venue, date and both times kept through a round trip).
- **Focus** moves to the new step panel on Continue, Back or an indicator click (`moveFocus` ref plus effect). It does not move on edit-tab clicks or when an error is surfaced.
- **Edit mode** shows the same three groups as free-jump buttons in `nav[aria-label="Event sections"]`, with `aria-current="true"` on the open one. There is no wizard and no Continue. The footer is unchanged: Cancel, Save & Preview, Save changes (filled).
- **Action bar** is sticky on tablet and desktop (`sticky bottom-0 ... max-sm:static`).
- **Step 1 Essentials** order: name, then venue with the timezone hint, then date and times. **About the event (optional)** holds: hero image, topic tag, description, category, hosted by, organised by, max attendees ("Blank = unlimited.").
- **Old UI removed** (replaced by the stepper): `ProgressBar`, `ProgressStrip`, `ProgressStep`, `progressSteps`, `regFilled`, the FormSection `number` prop, and the numbered headings "1 ·" to "7 ·".
- **Dev-review fix:** Continue no longer clears a partial-save error or the "Open the saved event" link. It clears only the validation state (`setFieldErr(null); setShowLinkErrors(false); setAgendaRefused(false)`). A regression test failed without the fix and passed with it.
- **Option A on the edit page** (`2b850096`): the CPD card button reads "Save accreditation". On the draft edit page it is an outline button (`secondarySave={!readOnly}`). The page went from 3 filled buttons to 2 (Save changes, Publish event).
- **Details page** (`/events/[id]/details`): the button reads "Save accreditation" and stays filled. It was not in the pick: see Decide 2.
- **Read-only edit page** (published event): `readOnly` is true, so the CPD button stays filled.
- **Gates on the final tree:** tsc 0, eslint clean on changed folders, full vitest 2699 passed / 825 skipped (268 files passed, 69 skipped), `next build` 0.
- **Backtest:** two events were created through the real UI on :3100 and read back from the local DB, then removed. `credit_ledger` stayed at 1892.
- **Live frames sent:** before (create 1280) and after (create steps 1 to 3, edit tabs). For option A: edit 1280 and 375 before/after, details 1280 before/after.
- **Not run:** `test:rls` (no SQL or RLS change), Safari, Firefox.

## What We Tried (Chronological)

1. **Decision artifact for the declutter (2026-12-09).** Captured the live `/events/new` DOM and CSS (`cap2.cjs`, `css.cjs`) and built options by script from the captured DOM (`tpl3.html`, `build3.py`). Published at https://claude.ai/artifact/K9GUhf7jqHH7XNcqPETiRs (private to the owner). It was checked in headless Chrome, because the Browser pane is not signed in to claude.ai. Ivan approved three steps.
2. **First publish of that artifact was rejected** by the auto-mode classifier ("another call in this response was changed"). Re-issued alone, it succeeded.
3. **Implementation.** One `useState<Step>` in the form. Panels are `role="group" aria-label=<step label> hidden={step!==i} tabIndex={-1}`. Validation was unified into `firstProblem()`, ordered: essentials, partner links, agenda, registration window, CPD hours. `BasicsSection` gained `part?: 'name' | 'about'`, so the name sits in Essentials and topic plus description sit in About. `EventWizardStepIndicator` got `aria-label="Back to step N: Label"` on completed steps, `min-h-11`, phone labels `max-sm:sr-only`, and narrower connectors on phone.
4. **New test file** `NewEventForm.steps.test.tsx`, written first (17 tests, later 19). One test passed vacuously before implementation. It was strengthened with `expect(heading(/Agenda/)).toBeNull()`.
5. **28 old tests failed** after the change: hidden-panel controls, heading names, progress-strip tests. Fixed with two helpers in `NewEventForm.test.tsx`:
   - `openStep(name)` clicks an edit-mode section button.
   - `toStep(n)` runs `fillValidEvent()` and then presses Continue.
   - The progress bar describe block was deleted, because its UI was removed by the approved design.
   - Heading expectations moved to 'Essentials'. Capacity moved to About.
   - The "invalid publish" test now uses a CPD-hours problem on step 3.
6. **Heading text gotcha.** The `<h2>` holds `<span>Title</span><span>(optional)</span>`, so `textContent` reads "About the event(optional)" with no space. The expectations were changed to match.
7. **Full-suite load flakes.** The first full run had 5 failures (3 form tests, 2 `MagicLinkSignInForm`). All passed when run alone (90 of 90). The second full run had 2 step-walking timeouts at about 6 to 7 s. Fixed with `vi.setConfig({ testTimeout: 20_000 })` in both form test files. Later full runs were green (2697, then 2699).
8. **A stray `git stash`** slipped into a test command. The classifier blocked it, so nothing was stashed. Checked with `git stash list`.
9. **Live after frames.** :3100 was down, so it was restarted with `preview_start name eventar`. The frames came from headless Chrome, with every POST aborted and the dev "Review mode" banner hidden by injected CSS. The first edit-mode capture used a published event (`83caac70…`), which does not show the form. It was re-taken on the draft `cef71ba6-dca6-427b-bbd5-a8925240a768`.
10. **Backtest** (`bt.cjs`). A: filled essentials, went to step 3, ticked self check-in, Save draft. B: Save draft straight from step 1. Both landed on `/events/<id>/edit?saved=1` and read back correctly (table below). Cleanup used `eventar-fixture-leak-cleanup`: a rolled-back dry run planned 2 events, 0 registrations and 0 users, then the commit left 0.
11. **Dev-view review** (separate agent): approve with warnings, no critical or high findings.
    - Medium: Continue erased the partial-save link. Fixed with a test that fails first.
    - Low, fixed: stale comments ("5 ·", "6 ·", "7 ·", "2 · Basics", "linear layout exposes every section"); added a link-error-across-steps test.
    - Low, kept: the link check now runs before agenda, registration and CPD.
    - Low, kept: the focused panel shows no focus ring.
12. **The new "Continue keeps the link" test failed at first** for a test reason. Continue is disabled while the save is pending (`disabled={pending}`). Fixed with `waitFor(... not aria-disabled)`. It was then proved to fail without the fix by temporarily restoring `clearMessages()` in `onContinue`, then restoring the file from `NEF.bak`.
13. **User-view review** (separate agent, headless, POSTs aborted). It returned 8 sections (see Evidence). Its claim that Publish would silently skip unsaved edits was tested live and is wrong (see Evidence).
14. **Edit-buttons artifact (2026-12-10).**
    - Captured the edit page at 1280, 768 and 375 (`ed/cap.cjs`, `ed/css.cjs`) and built options A to D (`ed/tpl.html`, `ed/build.py`).
    - Bug 1: `body.querySelectorAll('[role=group]')` also caught a nested `role=group` (the date picker). Tab switching then hid the calendar and showed an empty tab 3. Fixed by taking only the nav's sibling groups.
    - Bug 2: the filled-button readout counted the selected calendar day "10". Fixed to count only buttons whose text starts with Save or Publish.
    - Bug 3: the phone frame came out 269 px wide instead of 327, because of the page gutters. Fixed by letting the stage bleed full width under 480 px.
    - Fidelity after the fixes: `same` on 12 rows at 1280, 768 and 375.
    - Published at https://claude.ai/artifact/2WZiLhpoMRGWCW4aEjghv6.
15. **Option A applied** with a failing test first (2 tests, both failed, then passed). `preview_start` failed once when sent in parallel with another call. Sent alone, it worked.

## Key Decisions

- **Three steps, not one long page** (Ivan, "A ... main page is all the basic info, then the secondary like agenda, group the check in and accreditation in the 3rd page"). Then: "hero image, description, category, hosts, capacity can be at page 1 ... page 2 ... agenda and also the speaker for each section".
- **Edit mode uses free-jump section buttons, not the wizard.** Editing an existing event has no forced order. The buttons use `aria-current`, not ARIA tab roles (a deliberate deviation from the artifact, disclosed).
- **Venue comes before date in Essentials** (a deviation from the artifact's name → date → venue). The date and time picker reads the venue's timezone, and that was the original page order.
- **"(optional)" labels kept inside About.** Removing them was proposed copy, never approved.
- **Cancel only on step 1** in create mode. Steps 2 and 3 show Back. The user-view review flagged this (finding 5). It is open.
- **Continue validates the current step and earlier steps only.** Save draft and Publish validate all steps and jump to the first problem. This means Continue never stops a user for a problem on a later step.
- **Option A for the edit page:** name the CPD button by what it saves, and demote it. Rejected:
  - B (one filled button): Publish would look like a side action.
  - C (CPD into tab 3): layout change, and the published read-only page shares the card.
  - D (rename only): still three equal buttons.
- **The prop is scoped** (`secondarySave`), so the details page keeps its only save filled. The label changed on both pages so one card has one name. This is flagged as Decide 2.
- **Old progress-bar tests were deleted, not ported.** Their UI was removed by the approved design, and the stepper is covered by `NewEventForm.steps.test.tsx`.
- **Test timeout raised to 20 s** in the two form test files, not globally. Only the step-walking tests are slow under parallel load.

## Evidence & Data

### Commits (all on `origin/main`)

| Commit | What | Who pushed |
|---|---|---|
| `97de6038` | Refuse publishing a draft dated before today at the venue. Backtested: past draft refused and stays draft; future draft publishes | earlier in this session |
| `d9c27990` | Organiser walk findings 1, 2, 4 to 8 (Ivan's picks): picker names, 44 px date cells with 8 px gaps, past days disabled, "Select date" placeholders, danger dialogs open on Cancel, singular dialog copy | earlier in this session |
| `8dc65d1f` | Copy: remove contractions from user-facing text (separate sweep session) | that session |
| `6dfc130d` | Event form as a three-step wizard, 44 px step targets (this session's files) | committed and pushed by a peer session |
| `2b850096` | CPD card button says "Save accreditation", outline on the draft edit page | this session, `dd5e31ad..2b850096` |

### Gate history

| Point | tsc | eslint | vitest | build |
|---|---|---|---|---|
| After test updates | 0 | 0 errors (1 old warning in `checkin/page.test.tsx:45`, not mine) | 2690 passed, 5 failed under load; 90 of 90 alone | 0 |
| After dev-review fixes | 0 | same | 2695 passed, 2 timeouts; 173 of 173 alone | — |
| After `testTimeout: 20_000` | 0 | same | 2697 passed, 825 skipped | 0 |
| After option A | 0 | clean on `components/details`, `app/events/[id]/edit` | 2699 passed, 825 skipped | 0 |

### Backtest (local stack, 127.0.0.1:54322, :3100)

| Case | Landed on | status | checkin_modes | start (HKT) | venue |
|---|---|---|---|---|---|
| A: step 3, self check-in ticked, Save draft | `/events/<id>/edit?saved=1` | draft | `{"staff": true, "self_serve": true}` | 2026-12-11 09:00 | Hong Kong Convention and Exhibition Centre |
| B: Save draft from step 1 | `/events/<id>/edit?saved=1` | draft | `{"staff": true, "self_serve": false}` | 2026-12-11 09:00 | Hong Kong Convention and Exhibition Centre |

`credit_ledger`: 1892 before, 1892 after. Cleanup dry run: planned events 2, registrations 0, users 0, left 0. After commit: 0 rows titled `ZZ-BT steps%`.

### Live measurements, three-step form (headless Chrome, POSTs aborted)

| Page, width | Page height | scrollWidth / innerWidth | Filled | Outlined | Bar in viewport | Buttons < 44 px |
|---|---|---|---|---|---|---|
| create step 1, 1280 | 2105 | 1280 / 1280 | Continue | Save draft | yes | 0 |
| create step 2, 1280 | 951 | 1280 / 1280 | Continue | Save draft | yes | 0 |
| create step 3, 1280 | 1255 | 1280 / 1280 | Publish event | Save draft | yes | 0 |
| create step 1, 375 | 2614 | 375 / 375 | Continue | Save draft | no (static on phone) | 0 |
| create step 3, 375 | 1856 | 375 / 375 | Publish event | Save draft | no | 0 |
| edit, Event tab, 1280 | 2757 | 1280 / 1280 | Save changes, Publish event (side card) | — | yes | 0 |

Focus after Continue moved to the panel labelled "Attendance & credit".

### Edit page, option A (live :3100)

| Page, width | Filled before | Filled after | CPD button before → after | Gap to hours field |
|---|---|---|---|---|
| edit 1280 | Save, Save changes, Publish event | Save changes, Publish event | "Save" 78×44 → "Save accreditation" 157×44 | 16 px, same row |
| edit 768 | same 3 | same 2 | 78×44 → 157×44 | 16 px |
| edit 375 | same 3 | same 2 | 277×44 (own row) | stacked, 60 px below hours |
| details 1280 | Save | Save accreditation (stays filled) | 78×44 → 157×44 | 16 px |
| details 375 | Save | Save accreditation | 277×44 | stacked |

At 375 the details page has `scrollWidth` 389 against an `innerWidth` of 375. That overflow existed before the change. Phone UI work is paused (Ivan, 2026-12-01).

### Edit-buttons artifact readouts (1280)

| Option | Filled buttons | Form tabs start at |
|---|---|---|
| Before | 3: Save, Save changes, Publish event | 597 px |
| A | 2: Save changes, Publish event | 597 px |
| B | 1: Save changes | 597 px |
| C | 2 | 207 px (CPD card moved into tab 3) |
| D | 3: Save accreditation, Save changes, Publish event | 597 px |

Fidelity (artifact "before" against the live page, 12 rows: h1, header p, CPD h2, select, hours, save, tab 0, tab 2, Essentials h2, name input, publish, date label): `same` at 1280, 768 and 375. Page errors: none. Secrets scan: 0 hits outside base64 fonts.

### Publish with unsaved edits (verified live)

On the draft edit page I typed one character into Event name and pressed Publish event. Result: role=alert "You have changes that are not saved. Save them first, then publish." and 0 dialogs. `PublishDraftButton.tsx` `onPublishClick` refuses while `useDraftDirty` is true. The user-view reviewer's guess that Publish would skip unsaved edits is wrong.

### User-view findings (open unless marked)

| # | Severity | Finding | State |
|---|---|---|---|
| 1 | high | Error banner is a snapshot: it keeps listing fields already filled until the next Continue; no field gets `aria-invalid` | open, recommended next |
| 2 | medium-high | Step 1 says "Timezone follows the venue: Asia/Hong_Kong." and "Enter times in your own timezone. Attendees see the venue's local time." | open |
| 3 | medium | Edit page: three filled buttons; CPD "Save" unnamed | **fixed by option A** (`2b850096`); CPD hours "3" shown while "Not accredited" not touched |
| 4 | medium | Time list stays open after a pick | open, not verified whether Escape or outside click closes it |
| 5 | medium | No Cancel on steps 2 and 3; Publish on step 3 beside Save draft | open |
| 6 | low-medium | Indicator "Programme" vs heading "Agenda"; "Attendance & credit" vs three headings; "enough to save a draft" subtitle stays on steps 2 and 3 | open |
| 7 | low | Venue card repeats the city ("Hong Kong, Hong Kong, China"); search shows "Searching…" for about 3 s; local RLS fixture bodies show in the accrediting-body list (local data only) | open |
| — | note | Hidden file input may be an extra Tab stop after "Upload hero image" | not verified |
| — | note | The sticky bar at 1280 covers the calendar's last row and the hero block until you scroll | open |

### What the reviews checked and found sound

- **Dev review, no finding on:**
  - stale state and closures (`firstProblem` reads current render state; handlers rebuilt on each render);
  - Continue and Save agreeing (same `firstProblem()`; Continue only filters `p.step <= step`);
  - the payload (identical to before; `openIso`/`closeIso` recomputed by the same `encodeBound`);
  - hidden-panel traps (no `<form>`, no `autoFocus`; `#form-field-error` visible in the same commit as the step change);
  - a11y (stepper keeps `aria-current="step"`; edit nav `aria-current="true"`; targets `min-h-11`);
  - dead code (no references left to `CheckIcon`, `ChevronRightIcon`, `capacityRef`, `ProgressStrip` or the `number` prop).
- **User-view walk, verified working:**
  - an empty Continue puts the banner at the top of the form (about y=160), focuses it, and names all five missing fields;
  - a successful Continue scrolls to the top and moves focus;
  - done steps show a green check and are clickable; later steps are not;
  - Enter in the name field does not submit;
  - every Tab stop shows a 2 px outline;
  - Tab order runs Name, Venue, Date, Start (End skipped until Start is set), Upload hero, topic, description, category, Hosted, Organised, Max attendees, Cancel, Save draft, Continue.

### Earlier in this session (before the context was compacted)

- **Organiser walk findings 1, 2, 4 to 8**, on Ivan's picks (`d9c27990`):
  - picker trigger names read the chosen value; the end-time reason uses `aria-describedby`;
  - danger dialogs open with focus on Cancel; dialog copy is singular ("Keep event") with no contractions;
  - the date grid has 44 px cells with 8 px gaps; More menu rows are 44 px;
  - past days are disabled in the picker;
  - create refuses a day before the venue's today, while edit refuses only a move onto a past day ("No, by day" was Ivan's ruling);
  - registration placeholders say "Select date" (finding 8: "Open date" read as a command).
- **Past-date publish** (`97de6038`):
  - a past-dated draft stays editable but cannot go live;
  - the check reads the row through the caller's own RLS;
  - backtested on the local stack.
- **Contraction sweep** (`8dc65d1f`) ran in its own session on Ivan's professional-register rule. It is on `origin/main`.
- **Not done on purpose:** a note in `docs/plans/modern-web-guidance-sweeps-audit.md`. That file is the Modern Web Guidance audit, not this work.
- **Older items still open:**
  - the `ConfirmDialog` pending/`confirmDisabled` fade nit;
  - the `MagicLinkSignInForm` load flake;
  - the ZZ-A fixture cleanup (waits for Ivan's "everything is ready");
  - phone date cells touching (phone work paused).

### Data files (scratchpad, may be cleared)

- Frames: `/private/tmp/claude-501/s/831804016491/scratchpad/frames/` (`final-1…5`, `after-*`, `A-before-*`, `A-after-*`, `ed-*`).
- Edit artifact build: `/private/tmp/claude-501/s/831804016491/scratchpad/setup/ed/` (`cap.cjs`, `css.cjs`, `tpl.html`, `build.py`, `t.cjs`, `fid.cjs`, `ba.cjs`, `live.cjs`, `art/index.html`).
- Create artifact build: `/private/tmp/claude-501/s/831804016491/scratchpad/setup/` (`cap2.cjs`, `css.cjs`, `tpl3.html`, `build3.py`, `art3/`).
- User-view walk screenshots: `/private/tmp/claude-501/s/831804016491/scratchpad/uv/` (`s1err.png`, `filled_full.png`, `step3v.png`, `edit_top.png`, `edit_tab3.png`).

## Code Analysis

- `app/events/new/NewEventForm.tsx`:
  - `type Step = 0 | 1 | 2`.
  - `const STEPS = [{id:'event',label:'Event'},{id:'programme',label:'Programme'},{id:'attendance',label:'Attendance & credit'}] as const`.
  - `type Problem = { step: Step; message: string; section?; ref?; links? }`.
- `firstProblem()` returns, in order:
  - essentials missing or bad datetime: step 0, section `basics` or `venue`;
  - partner link: step 0, `links: true`;
  - agenda: step 1;
  - registration window: step 2;
  - CPD hours when a body is chosen (create only): step 2, message "Enter the CPD hours (more than 0, up to 24) for the accrediting body, or set it back to “Not accredited”."
- `surface(p)`:
  - calls `setStep(p.step)`;
  - link problems: `setShowLinkErrors(true)`, `setErr`, then on the next animation frame focuses `input[aria-invalid="true"][aria-label$=" URL"]`;
  - other problems: `setFieldErr({section, message})` and a smooth scroll to `p.ref` on the next animation frame.
- `clearMessages()` resets `err`, `fieldErr`, `showLinkErrors`, `agendaRefused`, `savedEventId` and `savedAt`. Only `onSubmit` calls it. `onContinue` resets just the validation three.
- `goTo(n)` sets `moveFocus.current = true`, then `setStep(n)`. The effect focuses `panelRefs[step]`.
- Footer buttons are all `type="button"`, and there is no `<form>` element. So `required` on Event name never triggers browser validation in a hidden panel. Continue, Save draft and Publish are `disabled={pending}` with `focusableWhenDisabled`.
- `components/details/CpdAccreditationSection.tsx`:
  - new prop `secondarySave?: boolean` (default false);
  - `<Button variant={secondarySave ? 'outline' : undefined} ...>Save accreditation</Button>`;
  - the button keeps the card's own `px-lg py-sm text-label-md font-semibold`, so its text is slightly smaller than "Save & Preview" (the artifact borrowed Save & Preview's classes).
- `app/events/[id]/edit/page.tsx`:
  - passes `secondarySave={!readOnly}`, where `readOnly = event.status !== 'draft' || !writable` (line 79);
  - the hint under the card is unchanged: "Saves accreditation only. Use Save changes at the bottom for the rest of the event."
- `PublishDraftButton.tsx`: Publish sits outside the form and publishes the last saved version. It refuses while the form is dirty.

## Files Changed

### Source code
- `app/events/new/NewEventForm.tsx`: step state, `firstProblem`, `surface`, `goTo`, `onContinue`, panels, edit nav, footer logic. The progress UI and numbered headings are gone (`6dfc130d`).
- `components/event-form/BasicsSection.tsx`: `part?: 'name' | 'about'`; comment updated (`6dfc130d`).
- `components/event-form/EventWizardStepIndicator.tsx`: aria-label on completed steps, 44 px targets, phone labels screen-reader only (`6dfc130d`).
- `components/event-form/HeroImageSection.tsx`: comment only (`6dfc130d`).
- `components/details/CpdAccreditationSection.tsx`: label and `secondarySave` (`2b850096`).
- `app/events/[id]/edit/page.tsx`: `secondarySave={!readOnly}` (`2b850096`).

### Tests
- `app/events/new/NewEventForm.steps.test.tsx` (new, 19 tests): create-mode steps, focus, persistence, later-step problems, Publish confirm, indicator, Cancel only on step 1; the partial-save link survives Continue; edit-mode section buttons with `aria-current`; a bad link while on tab 3 opens Event.
- `app/events/new/NewEventForm.test.tsx`: `openStep` and `toStep` helpers; 28 tests updated; the progress-bar describe block deleted; `testTimeout: 20_000`.
- `components/details/CpdAccreditationSection.test.tsx`: 2 new tests (filled by default, outline with `secondarySave`).

## User Feedback & Preferences

- "the setup page still looks very busy, better to highlight the primary action and put the secondary in more."
- Picked option A (three pages): "the main page is all the basic info, then the secondary like agenda, group the check in and accreditation in the 3rd page".
- "hero image, description, category, hosts, capacity can be at page 1 / then page 2 they can add in the agenda and also the speaker for each section ... keeping the primary and the secondary separate, clean and professional and a clear sense of direction / next action".
- "Approved, build it". Then "Edit page buttons" (chose which finding goes to an artifact). Then "A: name it, demote". Then "Push it". Then "handoff".
- Standing rules applied this session:
  - every frontend change goes through an interactive artifact first;
  - live before and after frames go out as files;
  - measure spacing at 375, mid and desktop before sending;
  - push only on Ivan's word, as a pinned SHA;
  - UI copy uses a formal register with no contractions;
  - no phone UI optimisation unless asked;
  - three or more options when skills disagree.

## Where We're Going

1. Ivan picks the next user-view finding (recommended: the stale error banner).
2. Build its artifact from live DOM with live controls, measure, publish, send the link with the before frame.
3. Apply the pick with a failing test first. Run gates sequentially (`tsc`, `eslint`, full `vitest`, `next build`; never together with `test:rls`). Take live before and after frames, commit own paths, push on his word.
4. Then the older open items: the B9, B10 and B11 rulings, the "Organiser" spelling sweep in docs, the email subject contraction, the `/events` day-tab focus ring.

## Risks & Blockers

- Full vitest under parallel load can time out slow RTL tests. The form tests now allow 20 s. `MagicLinkSignInForm` failed twice under load and passed alone. It is a known flake, still open.
- Peers commit this tree's working files (this session's work landed via a peer's `6dfc130d`). Check `git status` and `git log` before committing, and commit with explicit paths.
- `next build` ran while the :3100 dev server was up. The server kept serving (HTTP 200 afterwards).

## Open Questions

- Should the details page keep "Save accreditation"? (Decide 2.)
- Does the time list close on Escape or an outside click? (User-view finding 4, not verified.)
- Is the hidden hero-image file input really an extra Tab stop? (Not verified.)

## Quick Start for Next Session

```bash
# Read first
docs/plans/PROJECT_STATE.md
app/events/new/NewEventForm.tsx            # firstProblem, surface, onContinue, panels
app/events/new/NewEventForm.steps.test.tsx
components/details/CpdAccreditationSection.tsx

# Verify current state
pnpm exec vitest run app/events/new components/event-form components/details

# Local app (never :3000, which points at Seoul)
# preview_start name "eventar" -> :3100; draft for edit frames: /events/cef71ba6-dca6-427b-bbd5-a8925240a768/edit

# Next action
# Build the stale-banner artifact once Ivan picks it.
```

Closing: repo graph done (2026-12-10) · vault note done (/Users/ivan/Desktop/Eventar/20 — Roadmap/Event Form — Three Steps + Edit CPD Button (2026-12-10).md) · vault graph done (2026-12-10)
