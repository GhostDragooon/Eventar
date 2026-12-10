# Modern Web Guidance review: sweep A (dated UI primitives) and the open B findings

Source: two read-only audits run by subagents on 2026-12-03 (HEAD about 74dcab8), preserved here because the
originals lived only in a session transcript. Guide version: Modern Web Guidance CLI skill `2026_11_26-0b45137d`.
Status on 2026-12-06 (HEAD `63561d6`), rows re-checked against the code on 2026-12-10 (HEAD `a23cddee`):

| Finding | Status |
|---|---|
| A11, A16, A18, A22 | DONE, Ivan's picks B, A, B, A. Commit `63561d6`, on `origin/main`. |
| A20 (`focus:ring`) | ALREADY FIXED by commit `28aade7` before round 1. The audit count of 46 was stale: `git grep focus:ring` finds 0 hits. Re-verify every finding against the code before showing it. |
| A19 (base64 downloads) | Audit itself advises against (auth and audit must be re-proved per export). Not offered. |
| A15 (CSS scroll fades) | Deferred (small visual change, Newly available since 2026-10-27). |
| A7, A10, A12, A13, A14, A17 | DONE in `b516f34` (on `origin/main`), Ivan's picks B, A, A, A, B, B. Re-checked 2026-12-10: `AccountMenu` is base-ui Menu, `Button` has `pending`, `NativeSelect` exists, `user-invalid:` is on the fields, `/events` and the landing toggle have tabpanels and arrow keys, one `<abbr>` left (inside `ui/Abbr.tsx`). Two plain `title=` spans (ProfileClient, details page) were left. |
| A1 to A6, A8, A9, A21 | Round 3 done 2026-12-07 on Ivan's picks: dialogs B (base-ui Dialog for ConfirmDialog and Dialog, covers A21), toast A (patch in place), pickers A (keyboard fixes), menus A (base-ui Menu for + More, RecordActionsMenu, SplitActionButton). A6 convention not changed (registration close stays native on the details page). Review follow-up 2026-12-09 on Ivan's picks: ConfirmDialog keeps its last content during the close fade (option A; it went blank for about 100 ms), DatePicker compares the year for its tab stop (0 stops a year ahead) and resets the focused day on an outside value change. Organiser-walk findings 1, 2 and 4 to 8 DONE in `d9c27990` (2026-12-09, on `origin/main`): picker names read the value, danger dialogs open on Cancel, 44 px date cells and menu rows, past days disabled, "Select date" placeholders. Finding 3 (selection bar before the list in Tab order) and toast reach by Tab were not in that commit: still open. |
| B10 | DONE 2026-12-10 in `90b34175` (local), Ivan's pick A plus the short lock note (artifact `Bo77m2HKopu5ftThPsgKYF`): one action list of 44px rows, one filled row, export reason tied by `aria-describedby`. Open from its review: the disabled export row has a darker border than the enabled rows; an ended event still reads "Live and accepting registrations." (older than B10); "View details" and "Event Manager" name one page (older); "Cancel the event: Events" lands on a list where cancel needs a row checkbox (older). |
| B9, B11 | Open. The email subject contraction is fixed (`You are registered:`, `8dc65d1f`). No commit touches them; the B10 text is still in `app/events/[id]/edit/page.tsx:383,429,492` (checked 2026-12-06). B9 and B11 need Ivan's ruling (sections below). B10 has a section below too. All other B findings are done or ruled. |

Line numbers in the text below are from 2026-12-03 and may have moved. Counts may be stale (see A20).

---

Sweep A: dated UI primitives (read-only audit)

Scope: `app/`, `components/`, `lib/` of /Users/ivan/Eventar. Skipped `app/dev-preview-uiport` and `*.test.*`. Nothing in the repo was changed. No server, browser or database was used.

Ground truth: Modern Web Guidance CLI, skill version `2026_11_26-0b45137d`. Guides read in full or in the relevant sections: dialog, declarative-dialog-popover-control, viewport-aware-dropdowns, position-aware-tooltips, interest-triggered-tooltips, app-menus, menu, select-menu-interaction, validate-input-after-interaction, progress, spinner, copy-button, tabs, accordion, responsive-table, persistent-toast-notifications, animate-to-from-top-layer, prevent-page-scroll-under-modal-dialog, branded-select-styling, content-first-noise-reduction.

## Read this first

**Baseline status that limits what can be called "dated"** (from the guides, not from memory):

| Feature | Status per guide | What it means here |
|---|---|---|
| `<dialog>` + `showModal()` | The dialog guide treats it as the default. Not flagged limited. | Safe to adopt. |
| Popover API | Newly available, since 2025-01-27 | Safe to adopt. |
| Invoker commands (`command`/`commandfor`) | Newly available, since 2025-12-12 | Safe. Optional polyfill for older targets. |
| `@starting-style`, `transition-behavior` | Newly available, since 2024-08-06 | Safe. |
| Scroll-driven animations | Newly available, since 2026-10-27 (Firefox 159) | Safe. Without it the edge fades are simply not shown. |
| `:user-valid` / `:user-invalid` | Widely available, since 2023-11-02 | Safe. |
| `<dialog closedby>` (click-outside close) | Limited. Safari unsupported. | Needs the guide's small pointer fallback. |
| CSS anchor positioning | Limited. Firefox unsupported. | NOT a reason to rewrite the absolute-positioned menus. Needs polyfill or `@supports` fallback. |
| Customizable select (`appearance: base-select`) | Limited | Do NOT replace native selects with it. |
| `overscroll-behavior` on modal | Limited. Safari unsupported. | Progressive enhancement only. |
| Interest invokers, `popover="hint"`, `focusgroup`, `hidden=until-found` | Limited | Do not recommend. |

**Live versus library.** I built an import graph from every `page/layout/route/actions` entry under `app/`. Verified by script, not by reading each file. These components are NOT reachable from any route today: `ExpandableEventCard`, `WorkspaceSwitcher`, `RecordActionsMenu`, `SplitActionButton`, `MultiSelectCombobox`, `GroupedSelect`, `TeamTabs`, `NotificationCentre`, `CategorisedFaq`, `ui/accordion`, both carousels, everything in `components/dialogs/`. Your memory note says unimported UI-port components are deliberate. So findings on them are marked `LIBRARY` and are "fix before you mount it", never "delete". Everything else below is `LIVE`.

**Repo already has a modern toolbox.** `@base-ui/react` 1.4.1 is installed and ships `dialog`, `alert-dialog`, `menu`, `popover`, `combobox`, `tabs`, `toast`, `progress`, `meter`. The repo already uses its `drawer` (`ui/Sheet.tsx`), `tooltip` (`ui/tooltip.tsx`), `select` (`ui/select.tsx`) and `button`. For any "fix once in the shared component" item below, there are two routes: native platform (what the guides say) or base-ui (the repo's own convention, already a dependency). Per your rule, that is a decision for you, not for me. I name both.

**Phone rule.** Your memory note says no more phone UI work unless you ask. Findings that are phone-only are marked and ranked low.

Tags: `[V]` = verified by reading the code. `[I]` = inferred (a runtime effect I did not observe, or a platform fact not in a guide).

---

## Findings, ranked by user impact

### A1. ConfirmDialog has no focus trap, no focus return, no inert background, no scroll lock
- File: `components/ui/ConfirmDialog.tsx:41-64`
- Snippet: `window.addEventListener('keydown', onKey)` (line 51) and `className="fixed inset-0 z-50 flex items-center justify-center p-md" role="dialog" aria-modal="true"` (lines 59-61)
- User sees: a "Send reminders now?" or discard-style confirm opens over the page. Tab walks out of the dialog into the page behind it. A screen reader can browse the page behind it. After closing, focus is lost (it does not go back to the button that opened it). The page behind still scrolls under the scrim. [V] The only keyboard handling is Escape plus the initial `.focus()` on one button. There is no Tab handling and no `previous.focus()`.
- Why dated: dialog guide, Rule 1. Native `<dialog>` modal gives inert page, focus containment, top layer, Esc, back gesture and focus return. The guide says do not add `role="dialog"`, `aria-modal`, a hand focus trap or an Esc handler. Baseline: dialog is the guide's default; `closedby` is limited (Safari) but the guide marks it graceful.
- Replacement: render a native `<dialog>` opened with `showModal()` (title `autofocus` on Cancel for destructive tone), keep the existing props.
- Shared by: 4 live render sites (`EmailSendControls.tsx:92`, `MultiBodyAccreditationWizard.tsx:476`, `EventsHome.tsx:458`, `EventsHome.tsx:478`) plus `PublishDraftButton` and `PublishConfirmDialog`, which route through `ui/Dialog`. Fix once in the shared component.
- Cost: M. Risk: (1) `ui/toast.tsx` sits at `z-[60]` and is not in the top layer, so a native modal would cover toasts that fire while it is open (see A3). (2) Existing `ConfirmDialog.test.tsx` and `Dialog.test.tsx`: jsdom's `showModal` support is a question I did not check [I]. (3) Fixed ids `confirm-dialog-title` / `confirm-dialog-body` are fine today because only open dialogs mount. (4) The locked copy contract for this component must not change.
- Confidence: verified by reading.

### A2. ui/Dialog re-implements the native modal by hand
- File: `components/ui/Dialog.tsx:24-31, 94-129, 134-140`
- Snippet: `const FOCUSABLE = ['a[href]', 'button:not([disabled])', ...].join(',')` and `document.addEventListener('keydown', onKey);`
- User sees: it works today (Tab cycles, Esc closes, focus returns). The cost is upkeep and gaps: no `inert` on the page behind, no scroll containment, `FOCUSABLE` misses `summary`, `[contenteditable]`, `audio/video[controls]`, and the custom `Tab` logic breaks if a child renders a portal. [V]
- Why dated: same guide section as A1. The file's own header comment says it keeps "the same shape ConfirmDialog and ExpandableEventCard already use, kept in step on purpose", which is the signal that three copies drift.
- Replacement: native `<dialog>`; keep the WAAPI open animation or move it to `@starting-style` (Newly available).
- Shared by: 4 live sites (`NewEventForm.tsx:958`, `RegistrationsClient.tsx:395`, `ScanAndManual.tsx:177`, `PublishConfirmDialog.tsx:39`). The `components/dialogs/*` wrappers (6 files) are LIBRARY and inherit the change.
- Cost: M (do together with A1). Risk: the manual-code dialog in check-in (`ScanAndManual.tsx`) is on a door-desk flow; test focus-first-field there. The Dialog focuses the first input, which native `autofocus` can also do.
- Confidence: verified by reading.
- Related inconsistency: the repo has four modal implementations today: `ConfirmDialog` (no trap), `Dialog` (hand trap), `ExpandableEventCard` (`inert` + hand trap, LIBRARY), `Sheet` (base-ui Drawer, correct). Same pattern, four behaviours.

### A3. Toast: not top-layer, dismiss target is tiny, no pause, JS enter animation
- File: `components/ui/toast.tsx:67-70, 83, 108-118`
- Snippet: `aria-live="polite" ... className="fixed bottom-md left-1/2 ... z-[60] ..."` and `aria-label="Dismiss notification" className="shrink-0 text-white/50 ..."`
- User sees: a bottom toast that disappears after `TOAST_MS = 4500` (line 33) with no pause while the pointer or focus is on it. An action toast stays, but a plain error toast does not. The dismiss "x" has no `size-11` or `min-h-11` (the repo rule is 44px). [V] The enter animation is `requestAnimationFrame(() => setEntered(true))` at line 83. [V]
- Why dated: persistent-toast-notifications guide (Popover, Newly available since 2025-01-27) puts a toast in a `popover="manual"` so it sits above any modal. `@starting-style` (Newly available since 2024-08-06) replaces the rAF state flip (same pattern at `app/account/complete/CompleteClient.tsx:658`). Auto-dismiss without pause on hover or focus is a WCAG 2.2.1 timing issue [I, not in the guide text I read].
- Replacement: wrap the stack in `popover="manual"` and call `showPopover()` on first toast, add `starting:` / `@starting-style` for entry, add a 44px dismiss target, pause the timer on hover and focus.
- Shared by: 1 provider, 4 consumers (`layout.tsx`, `RosterClient`, `PricingClient`, `EventsHome`). Fix once.
- Cost: S to M. Risk: this one must ship WITH A1/A2, or errors raised from inside a confirm dialog are hidden behind the dialog. [I] Also `role="status"` per item already exists; keep it.
- Confidence: verified by reading; the layering consequence is inferred.

### A4. TimePicker15: keyboard users cannot reach the list; 96-row custom listbox
- File: `components/event-form/TimePicker15.tsx:48-62, 96-115, 126, 172-176`
- Snippet: `<ul ref={listRef} role="listbox" tabIndex={0} onKeyDown={onListKey} ...>` and `onClick={() => commit(min)}` on each `<li role="option">`
- User sees: click the trigger and a 96-slot list opens inline. A keyboard user presses Enter on the trigger and the list opens, but focus stays on the trigger. `onTriggerKey` re-handles ArrowDown as "open", and the `ul` is only reachable by Tab. There is no `.focus()` anywhere in the file (grep: 0 hits). Arrow keys then do nothing visible. Options are `li` with `onClick`, not focusable. Times are hard-coded 12-hour `08:30 AM` (`formatMinutes12h`, line 186). [V]
- Why dated: no guide covers a time-of-day list directly. The platform route is `<input type="time" step="900">`. Honest limit: the native control has no 15-minute list; `step` only controls stepper and validation (typed values can still be off-grid and flagged invalid) [I]. A cheap in-place fix is to move focus to the list on open and use `aria-activedescendant`, which the repo already does correctly in `VenueSearchBox` and `WorkspaceSwitcher`.
- Replacement: either native `<input type="time" step="900">` (locale-aware, free keyboard and mobile pickers) or keep the list and fix focus. Your call; both are valid.
- Shared by: 8 files import it (`NewEventForm` x4, `DateTimeSection` x2, `AgendaSection` x2 per block, `ScanAndManual` comment only).
- Cost: S (focus fix) or M (native swap, need to keep the "end after start" and 15-minute rules, `formatMinutes24h` math).
- Risk: the Start/End pair, duration bar and `endMinutes <= startMinutes` invalid state read minutes-since-midnight; a native input returns "HH:MM" strings.
- Confidence: verified by reading.

### A5. DatePicker: `role="dialog"` with no focus handling, no grid keyboard, English-only day labels
- File: `components/event-form/DatePicker.tsx:45-60, 99-101, 124-125, 182`
- Snippet: `aria-haspopup="dialog"` ... `role={inline ? 'group' : 'dialog'}` ... `aria-label={cell.toDateString()}`
- User sees: a month grid built from buttons. Each day announces as `Tue Dec 02 2026` (`toDateString()` is English only, despite the repo having a locale story). The popover claims `role="dialog"` but focus never moves into it and Escape does not return focus. No arrow-key movement between days. In `DateTimeSection` the grid is permanently inline (`inline` prop), so the 42 day cells plus 2 nav buttons are 44 tab stops. [V]
- Why dated: dialog guide (a non-modal panel is Rule 2: `<dialog popover>`) and platform `<input type="date">`. The repo already uses native `type="datetime-local"` for registration close (A6).
- Replacement: native `<input type="date">` for the popover use; the always-visible inline calendar in `DateTimeSection` is a deliberate design choice, so keep it and add grid arrow-key roving.
- Shared by: `NewEventForm` x4, `DateTimeSection` x1 (inline). `EventDateTimeRangePicker` is LIBRARY.
- Cost: M. Risk: the inline "permanently visible calendar" was a design decision (`DateTimeSection.tsx:48` comment); do not swap it without Ivan's call.
- Confidence: verified by reading.

### A6. Two conventions for the same job: custom date/time pickers vs native datetime-local
- Files: `components/details/RegistrationCloseEditor.tsx:55` (native) vs `app/events/new/NewEventForm.tsx:723-747` (custom `DatePicker` + `TimePicker15` for registration open and close)
- Snippet: `type="datetime-local"` (native) against `<DatePicker ... ariaLabel="Registration closes — date" />` + `<TimePicker15 ...>`
- User sees: the same "registration closes" value is entered with a native picker on the details page and with a custom picker pair on the create page. Different look, different keyboard behaviour, different time format (native follows locale, custom is always 12-hour). [V]
- Why dated: guide guidance prefers the native control; this is the "inconsistent implementations of the same pattern" case.
- Replacement: pick one convention. Decision for Ivan (3 options: all native, all custom with A4/A5 fixes, status quo).
- Shared by: 2 places for registration close. Cost: S to M. Risk: A4/A5 risks.
- Confidence: verified by reading.

### A7. AccountMenu: ARIA menu promise without the menu keyboard contract
- File: `components/ui/AccountMenu.tsx:49-61, 74, 82, 122, 133-136`
- Snippet: `<div role="menu" aria-label="Account menu">` ... `role="menuitem"` on `Link`s ... `aria-haspopup={mobile ? 'dialog' : 'menu'}`
- User sees: it sits in the header of every shell (`SiteNav`, `LandingAuthPill`, `AccountShell` path). On desktop a keyboard user opens it, focus does not move into it, ArrowDown does nothing, and Escape closes it without returning focus to the trigger. Screen readers announce "menu" and expect arrow keys. [V] No `.focus()` and no arrow handlers in the file.
- Why dated: viewport-aware-dropdowns guide: "Do not apply `role="menu"` or `role="menuitem"` unless you fully implement the corresponding keyboard navigation contract" and no `aria-haspopup` for a plain button group. Popover (Newly available) supplies outside-click, Esc and focus return.
- Replacement, cheapest first: (a) drop `role="menu"`, `role="menuitem"` and `aria-haspopup`, keep `aria-expanded` (a disclosure of links, correct as-is); (b) base-ui `Menu` (full contract, already a dependency); (c) native `popover="auto"` panel with `popovertarget`, positioned with `position-area` behind an `@supports` fallback because anchor positioning is Limited (Firefox unsupported).
- Shared by: 3 callers via `SiteNav`, `LandingAuthPill`, `account/actions`. Fix once.
- Cost: S for (a), M for (b) or (c). Risk: the component also swaps to a `Sheet` below 768px via `useIsMobile`; any change must keep both branches (phone branch is out of scope per phone rule). The "two paths, one separator" rule governs what the menu may contain; do not change items.
- Confidence: verified by reading.

### A8. Four hand-copied "outside-click + Escape" effects
- Files: `ui/AccountMenu.tsx:49-60`, `event-form/AgendaSection.tsx:379-396` (`MoreKindsMenu`), `event-form/TimePicker15.tsx:48-62`, `event-form/DatePicker.tsx:45-60`. LIBRARY copy: `navigation/WorkspaceSwitcher.tsx:36-51`.
- Snippet (identical in each): `document.addEventListener('mousedown', onDocClick); document.addEventListener('keydown', onKey);`
- User sees: four dropdown-like things that all dismiss on mousedown, none returns focus, none handles touch pointer cancel. The comments say each was copied from the other ("matching DatePicker/TimePicker15", "same idiom as MoreKindsMenu"). [V]
- Why dated: Popover `auto` mode gives light-dismiss and Esc for free (Newly available). The `MoreKindsMenu` comment shows the author chose not to use base-ui for "a click-to-add action menu".
- Replacement: one shared popover-based primitive (native or base-ui `Popover`/`Menu`), then the four call sites shrink. Positioning stays as-is (these are `absolute` in a `relative` parent) only if you keep them out of the top layer; a top-layer popover loses that parent and needs anchor positioning or a base-ui positioner. That is the real cost.
- Cost: L (touch four live components, one shared primitive). Risk: z-index and clipping in `overflow-auto` parents, focus return, tests that click-away.
- Confidence: verified by reading; the positioning consequence is inferred from the viewport-aware-dropdowns guide.

### A9. RecordActionsMenu and SplitActionButton have NO dismissal on desktop (LIBRARY)
- Files: `components/actions/RecordActionsMenu.tsx:59-76`, `components/actions/SplitActionButton.tsx:56-83`
- Snippet: `onClick={() => setOpen(!open)}` and `{open && !mobile && (<div className="absolute right-0 z-30 ...">`
- User sees (when mounted): the menu stays open when you click elsewhere or press Escape. It closes only by re-clicking the trigger or choosing an item. `AccountMenu`'s own comment calls `MoreKindsMenu` "the one existing menu with full close behaviour". [V]
- Why dated: same guides as A7/A8.
- Replacement: build on the shared primitive from A8 before either is mounted. Neither is mounted (verified by import graph), so this costs nothing today.
- Cost: S once A8 exists. Risk: none now (unmounted). Confidence: verified.

### A10. Busy state is a text swap: no spinner, no `aria-busy`
- Files: 45 occurrences in 31 live files. Examples: `app/account/AccountClient.tsx:485` `{pending ? 'Saving…' : 'Save changes'}`, `components/RegisterCard.tsx:436`, `app/events/new/NewEventForm.tsx:895-931`, `components/details/RegistrationCloseEditor.tsx:68`. Precedent in the same repo: `app/events/[id]/registrations/RegistrationsClient.tsx:327` renders a `progress_activity` icon with `animate-spin motion-reduce:animate-none`.
- User sees: the button label changes to "Saving…" and the button disables. The label width changes (layout shift on a pill), nothing spins, and assistive tech gets no busy state. `aria-busy` appears only once in the repo (`app/loading.tsx:5`). [V]
- Why dated: spinner guide (native `<progress>` without `value`, `prefers-reduced-motion` respected, Registered custom properties Newly available since 2024-07-09). The repo's `Button` is a single shared component.
- Replacement: add a `pending` prop to `components/ui/button.tsx` that renders the existing icon + `animate-spin` (reduced-motion safe), keeps the label width stable, and sets `aria-busy`. Call sites then pass `pending` instead of swapping text.
- Shared by: 45 places, all through `Button`. Fix once in the component; migrate call sites over time. A disabled button loses keyboard focus today (`disabled:pointer-events-none`); use `aria-disabled` in the new prop. [I]
- Cost: M (component) then S per call site. Risk: tests that assert the "Saving…" text. Many copy contracts exist.
- Confidence: verified by reading.

### A11. TeamClient "Copy" button is silent and can throw
- File: `app/settings/team/TeamClient.tsx:154-157`
- Snippet: `onClick={() => navigator.clipboard.writeText(result.url)}` ... `Copy`
- User sees: click Copy on a 7-day invite link. Nothing changes: no "Copied", no failure message, and a rejected promise is unhandled. [V] The sibling in `components/details/PublishedNextSteps.tsx:22-29, 44-47` does it right: try/catch, "Link copied" in a `role="status"`, "Could not copy" in a `role="alert"`.
- Why dated: copy-button guide: confirmation in a live region, show failure too, name the content (`aria-label="Copy invite link"`), one `copy()` function. Clipboard `writeText` is Widely available since 2020-03-24. Invoker commands (Newly available) are optional.
- Replacement: reuse the `PublishedNextSteps` pattern (or extract a shared `CopyButton`). Also matches rule 12 (fail visibly).
- Shared by: 2 copy buttons today, 2 different behaviours. Cost: S. Risk: low. Confidence: verified by reading.

### A12. Three select implementations; 20 native selects share a copy-pasted class string
- Files: 20 native `<select>` in 7 live files (`OrgOnboardingClient.tsx:101,158`, `AccountClient.tsx:345,423`, `CompleteClient.tsx:364,426,441,475,552`, `NewEventForm.tsx:640,835`, `ProfileClient.tsx:434,449,482,676,812`, `MultiBodyAccreditationWizard.tsx:306,330,344`, `CpdAccreditationSection.tsx:223`) vs base-ui `ui/select.tsx` in `TeamClient.tsx:129` and `EventsHome.tsx:367` (and `TeammateInvitationForm`, `GroupedSelect` LIBRARY).
- Snippet: `className="h-11 w-full min-w-0 rounded-lg border border-input bg-transparent px-2.5 py-1 text-base outline-none focus-visible:border-ring ..."` (the shadcn input string, pasted 10 times) plus two other class strings (`border-outline-variant bg-surface px-md py-sm`, 3 times).
- User sees: selects that look different between screens, 3 class variants, and two behaviours (OS native list vs base-ui popup). [V]
- Why dated: NOT dated per se. Native `<select>` is correct, and `appearance: base-select` (branded-select-styling) is Limited availability, so do not migrate to it. The finding is inconsistency. Native selects also work with `:user-invalid` (select-menu-interaction guide, Widely available).
- Replacement: one `NativeSelect` wrapper (same class string once) for plain pickers; keep base-ui `Select` only where the popup design matters.
- Cost: S (extract) to M (swap 20). Risk: required `Select…` placeholder pattern differs per file. Confidence: verified by reading; I did not compare rendered pixels.

### A13. Inputs, textareas and selects have no `:user-invalid` state
- File: `components/ui/input.tsx:12` (also `textarea.tsx`, `select.tsx`)
- Snippet: `aria-invalid:border-destructive aria-invalid:ring-3 aria-invalid:ring-destructive/20`
- User sees: styling only when JS sets `aria-invalid`. Native `required` fields (e.g. `RegisterCard.tsx:391,409`) show only the browser's submit bubble; after leaving an empty required field nothing signals it. No `user-invalid`, `user-valid` or `:invalid` anywhere in `app/` or `components/` (grep). [V]
- Why dated: validate-input-after-interaction and select-menu-interaction guides: `:user-invalid` shows the state only after the user interacted. Widely available since 2023-11-02. Tailwind 4.3.0 is installed and ships the `user-invalid:` variant (verified in `node_modules/tailwindcss/dist/lib.js`).
- Replacement: add `user-invalid:border-destructive user-invalid:ring-...` beside the three `aria-invalid:` lines. Keep the guide's `aria-invalid` sync script out unless Ivan wants it.
- Shared by: every `Input`/`Textarea` (3 files). Cost: S. Risk: forms with `noValidate` (`ContactEnquiryForm.tsx:32`) are unaffected; the cost is a visible error style appearing on blur where none showed before. That is a UI change for Ivan to approve. Confidence: verified by reading.

### A14. "Tabs" that are not tabs: `role="tab"` without tabpanel, roving tabindex or arrow keys
- Files: `app/(public)/events/EventsListClient.tsx:81-110`, `components/landing/LandingHero.tsx:114-130`. LIBRARY: `TeamTabs`, `NotificationCentre`, `CategorisedFaq`.
- Snippet: `<div key={c.key} ... role="tab" tabIndex={0} aria-selected={active} onKeyDown={... 'Enter' || ' '}` and `<button ... role="tab" aria-selected={aud === k}>`
- User sees: a category filter bar and an audience pill. Every tab is a Tab stop (arrow keys do nothing), and no tab has `aria-controls` or a `role="tabpanel"` target. The first one is a `div` handling Enter/Space by hand (`:96-105`). [V] A screen reader announces "tab, 1 of 6" and the user expects arrows and a panel.
- Why dated: tabs guide. `focusgroup` is Limited (so roving tabindex JS remains the fallback), and the guide wants a real panel per tab. These two are really filter or toggle controls.
- Replacement: either make them honest filters (`<button aria-pressed>` in a `role="group"`; `EventsHome.tsx:337` already does exactly this for its filter row) or implement the full tab contract. The first is smaller and matches an existing sibling. Per `LandingHero`, note the two-paths doctrine: the pill is the one deliberate separator; only the semantics change, not the visuals.
- Shared by: 2 live places. Cost: S each. Risk: tests that query `getByRole('tab')`. Confidence: verified by reading.

### A15. `useScrollFade` runs a scroll listener and ResizeObserver for an effect CSS can do
- File: `lib/useScrollFade.ts:8-24`; consumers `components/shell/SiteNav.tsx:77`, `components/dashboard/EventsHome.tsx:79`, `app/(public)/events/EventsListClient.tsx:52`; CSS at `app/globals.css:696-702`
- Snippet: `el.addEventListener('scroll', update, { passive: true });` and `const ro = ... new ResizeObserver(update);`
- User sees: edge fades on three horizontal scrollers; today they appear via JS-set `data-fade-*` attributes. [V]
- Why dated: tabs guide, "Fading the edges": `animation-timeline: scroll(self inline)` with registered `@property --fade-start/--fade-end`. Baseline: Newly available since 2026-10-27 (Chrome 115, Edge 115, Firefox 159, Safari 26). Without support the fades are simply absent, which the guide accepts.
- Replacement: replace `.scroll-fade` and delete the hook, or keep the hook for older targets only behind `CSS.supports('animation-timeline','scroll()')`.
- Shared by: 3 live consumers, 1 CSS rule. Cost: S to M. Risk: the repo's fade is a `mask-image` with data attributes; the guide's mask uses `no-clip subtract`. Visual change is small but real. Confidence: verified by reading.

### A16. Capacity bar is a styled `div` with `role="progressbar"` and no name
- Files: `components/details/RegistrationSection.tsx:97-106`; also `app/events/[id]/checkin/Scoreboard.tsx:100-107` (this one has `aria-label`)
- Snippet: `<div className="bg-primary h-full w-full origin-left ..." style={{ transform: scaleX(...) }} role="progressbar" aria-valuenow={pct} aria-valuemin={0} aria-valuemax={100} />`
- User sees: a "37% registered" bar. A screen reader gets "progress bar 37" with no label, because the role and the value sit on the inner fill with no `aria-label` and no `aria-labelledby`. [V] (The visible text "x of y registered" is a separate `<p>` and not linked.)
- Why dated: progress guide: use native `<progress>` with `max`/`value` and a label; `border-radius`/`background` need the guide's `appearance: none` + `::-webkit-progress-value` / `::-moz-progress-bar` rules (each in its own rule). `<meter>` may be more apt for a capacity fill (it is a measurement, not task completion) [I].
- Replacement: native `<progress>` or `<meter>` with the guide's CSS. `components/actions/MultiStepRunButton.tsx:48` (LIBRARY) already uses native `<progress>`.
- Shared by: 2 live places. Cost: S. Risk: Scoreboard animates `scaleX` over 500ms; a native element would change the animation. Confidence: verified by reading.

### A17. `title=` tooltips on `<abbr>` and two spans: hover-only
- Files: 18 `<abbr title=...>` in 12 live files (e.g. `app/about/page.tsx:31`, `components/RegisterCard.tsx:326`, `components/shell/SiteFooter.tsx:27`, `app/account/profile/ProfileClient.tsx:381`); spans at `app/account/profile/ProfileClient.tsx:637` and `app/events/[id]/details/page.tsx:626`.
- Snippet: `<abbr title="Continuing professional development">CPD</abbr>` and `title="Primary licence at this body — used when multiple licences ..."`
- User sees: the expansion of CPD and CME appears only on mouse hover. On a touch screen and for keyboard users it never appears. [V] The shared `Tip` component says it "Replaces the browser `title=`" (`ui/tooltip.tsx:10`), so these are leftovers.
- Why dated: interest-triggered-tooltips guide covers hover, focus and long-press, but its mechanism (interest invokers, `popover="hint"`) is Limited availability, so do not copy it. The repo's base-ui `Tip` already handles hover and focus.
- Replacement: spell out the term at first use on each page (cheapest, no JS, no new component), or wrap the two spans in `Tip` (they need a focusable trigger, which a span is not). For `abbr`, plain text is better than a tooltip.
- Cost: S per place. Risk: copy changes need Ivan's approval (instruction-surface copy). Confidence: verified by reading; the touch behaviour is a known platform fact [I].

### A18. Two export buttons are text-only while all their siblings use an icon + label
- Files: `components/ExportRegistrantsButton.tsx:50-52` ("Export registrants (CSV)"), `components/DownloadQrButton.tsx:44-46` ("Download QR"), `components/PrintPosterButton.tsx` ("Print poster")
- Snippet: `{isLoading ? 'Preparing…' : 'Download QR'}` with no icon, against `app/events/[id]/details/CollegeExportButton.tsx:57-59`: `<span className="material-symbols-outlined ..." aria-hidden>download</span>`
- User sees: on `events/[id]/edit`, the export/download buttons look different from the same actions on the details page. Icon+label siblings: `CollegeExportButton:58`, `AttendanceExportButton:58`, `EvidenceExportButton:73`, `ExportAnalyticsCsv:45`, `EventsHome.tsx:388`. [V]
- Why dated: not a platform issue. It is repo-convention drift (convention beats novelty).
- Replacement: add the `download` / `print` icon with `gap-xs`, like the siblings.
- Cost: S. Risk: the `edit` page layout. Confidence: verified by reading.

### A19. Downloads go through base64 server-action payloads and a synthetic anchor
- Files: `components/ExportRegistrantsButton.tsx:29-37`, `components/DownloadQrButton.tsx:25-33` (both with the same inline `document.createElement('a')` block), and `CollegeExportButton.tsx:44`, `AttendanceExportButton`, `EvidenceExportButton` (via a `downloadDataUrl` helper). 16 hits for the base64 pattern in 8 live files.
- Snippet: `const href = \`data:text/csv;base64,${res.csvBase64}\`; const a = document.createElement('a'); a.href = href; a.download = res.filename; document.body.appendChild(a); a.click();`
- User sees: it works. For a big registrant list the file crosses the wire as base64 (about one third larger) inside a server-action response and is built in browser memory. A failed download is an in-page error only. [I]
- Why dated: `app/(public)/events/[id]/calendar.ics/route.ts` and `app/auth/callback/route.ts` show the repo already uses route handlers. A plain `<a href download>` to an authenticated route handler is the platform way [I, not in a guide].
- Replacement: GET route handler returning `Content-Disposition: attachment`, linked from a normal anchor styled as a button. The repo's auth rule 3 (`requireStaff()` on staff actions) and the `p_actor_override` pattern must be re-applied in the handler.
- Cost: L (auth and audit must be re-proved per export). Risk: high compared with the benefit; these are staff-only exports. I would not do this unless files grow. Confidence: verified by reading the client side only; I did not read the actions.

### A20. `focus:ring` instead of `focus-visible:` on hand-built controls
- Files: 46 occurrences in 8 live files: `ui/Dialog.tsx`, `ui/AccountMenu.tsx`, `event-form/AgendaSection.tsx`, `event-form/DatePicker.tsx`, `event-form/TimePicker15.tsx`, `app/events/new/NewEventForm.tsx`, `app/events/[id]/checkin/RosterClient.tsx`, `ScanAndManual.tsx`. 71 more in LIBRARY files.
- Snippet: `focus:outline-none focus:ring-2 focus:ring-primary` (`AccountMenu.tsx:84`) versus the shared `Button`/`Input`: `focus-visible:border-ring focus-visible:ring-3 focus-visible:ring-ring/50`.
- User sees: after a mouse click on a button or link, the ring stays on it. The shared components do not do this. Text inputs behave the same either way. [V] for the counts and the sibling convention; [I] for the click behaviour (not observed in a browser).
- Why dated: `:focus-visible` is Widely available (platform fact, not in a guide I retrieved).
- Replacement: swap `focus:` for `focus-visible:` on buttons and links only.
- Cost: S (mechanical, 8 files). Risk: low; the per-file `ui-primitive-allow` comments mean a `check:ui-*` script may scan these. Confidence: verified counts, inferred behaviour.

### A21. Empty modal backdrops do not stop page scroll (all hand-built modals)
- Files: `ui/Dialog.tsx:134`, `ui/ConfirmDialog.tsx:59`. No `overscroll-behavior`, no `scrollbar-gutter`, no `body.style` anywhere (grep returned only `Sheet.tsx`'s `overscroll-contain`).
- User sees: scrolling over the scrim or inside a short dialog scrolls the page behind. [I] I did not observe it in a browser; the code has nothing that prevents it.
- Why dated: prevent-page-scroll-under-modal-dialog and the dialog guide: `dialog:modal { overscroll-behavior: contain }` and `dialog::backdrop { overflow: hidden; overscroll-behavior: contain }`. Baseline: Limited (Safari unsupported), so progressive enhancement only. The guide forbids `overflow: hidden` on `body`.
- Replacement: comes with A1/A2 (native modal). Counted separately only because it is a user-visible symptom.
- Cost: included in A1/A2. Confidence: inferred.

### A22. Tables: scroll wrappers are not focusable, no caption, hidden columns on small screens
- Files: `app/participants/ParticipantsClient.tsx:70`, `app/settings/team/TeamClient.tsx:45`, `components/details/EmailDeliveryStrip.tsx:111`; LIBRARY `admin/ManagementTable.tsx`, `admin/UserManagementTable.tsx`
- Snippet: `<div className="overflow-x-auto rounded-card border ...">` ... `<th ... max-lg:hidden">Email</th>`
- User sees: a keyboard user cannot scroll a wide table (the wrapper has no `tabindex="0"` and no `role="region"` with a name). Columns disappear below `lg` (Email, Attended, Last registration). [V] 3 tables, 0 `<caption>`.
- Why dated: responsive-table guide wants a focusable named region wrapper and a caption; its stacked layout is phone work.
- Replacement: `tabIndex={0} role="region" aria-labelledby=...` on the wrapper and a `<caption class="sr-only">`. The column-hiding part is phone-only: out of scope per your phone rule, so I list it, not recommend it.
- Cost: S. Risk: low. Confidence: verified by reading.

### A23. Required-field markup: `required` set, but `noValidate`/server errors decide the experience
Dropped as a finding. Folded into A13.

(Numbering note: A23 intentionally unused. Total live findings: 22.)

---

## Not a problem (checked and cleared)

- **`ui/Sheet.tsx`** uses base-ui `Drawer`: focus trap, Escape, swipe-down, scrim tap, `overscroll-contain`, reduced motion. Correct, modern. [V]
- **`ui/tooltip.tsx` (`Tip`)** uses base-ui `Tooltip` with a shared 600ms provider and `data-instant`. Correct; this is the repo's own replacement for `title=`. [V]
- **`<details>` and `::details-content`** (`app/login/page.tsx:159`, `app/account/sign-in/page.tsx:98`, `NeedsAttention.tsx:129`) with `interpolate-size: allow-keywords` and `transition-behavior: allow-discrete` in `app/globals.css:1022-1028`. Modern, native, reduced-motion handled. (`interpolate-size` is Limited per the accordion guide; failure mode is no animation.) [V]
- **`VenueSearchBox`** is a correct combobox: `role="combobox"`, `aria-activedescendant`, arrow keys, Escape, abort on stale queries. The 150ms `setTimeout` in `onBlur` (line 120) is redundant next to `onMouseDown preventDefault` (line 143), but harmless. Not a popover candidate because focus stays in the input. [V]
- **`WorkspaceSwitcher`** has correct combobox keyboard handling (LIBRARY, unmounted). Its only gap is the shared outside-click effect (A8).
- **Viewport units**: `dvh` is used (`StaffShell`, `Sheet`, `Dialog`). The only `min-h-screen` is the print poster (`app/(public)/events/[id]/poster/page.tsx:133`), which is deliberate. [V]
- **Hover-only reveals**: no `group-hover` / `peer-hover` reveal patterns, no `opacity-0 hover:` content. The two `onMouseEnter` handlers only set a highlight inside already-open lists. [V]
- **Sticky**: `StickyLiveBar` uses an `IntersectionObserver` sentinel. The modern alternative (`@container scroll-state(stuck)`) is Limited availability, so the current code is correct for today. Other sticky uses are layout-only. [V]
- **Sliding underline in `EventsListClient.tsx:49-70`** (JS-measured, `resize` listener). The CSS replacement (anchor-positioning tab underline) is Limited (Firefox unsupported). Not dated yet; revisit when anchor positioning is Baseline.
- **Carousels** (`ServiceCardCarousel`, `TestimonialCarousel`): LIBRARY, unmounted. Not assessed.
- **`window.confirm` / `alert` / `prompt`**: none in `app/`, `components/`, `lib/`. [V]
- **Native `<select>`**: correct primitive; only the inconsistency is flagged (A12). Do not move to `appearance: base-select` (Limited).
- **`aria-live` regions**: 44 `role="status"` uses, toast uses `aria-live="polite"`. Fine. `ariaNotify()` (Newly available since 2026-09-14) could replace some, but it is an enhancement, not a defect.
- **`@base-ui` forms of `Button`**: shared `Button`/`Input` already use `focus-visible` and 44px targets. Good baseline; A20 is about hand-built siblings.
- **Date formatting in tables** (`toLocaleDateString()` with no locale, `ParticipantsClient.tsx:84`): out of this sweep's scope (not a UI primitive).

## Counts and method

- Hand-built modal implementations: 3 live-or-library copies (`Dialog`, `ConfirmDialog`, `ExpandableEventCard`), plus base-ui `Drawer` (correct).
- `role="dialog"` hits: 3 files. `<dialog>`: 0. `popover` attribute: 0 (all 23 grep hits for "popover" are class names or comments).
- `fixed inset-0`: 5 hits, 4 files. `role="menu"`: 5 hits, 4 files. `role="listbox"`: 4 files. `role="combobox"`: 3 files.
- Native `<select>`: 20 elements in 7 live files; base-ui `Select`: 4 files.
- `title=` on DOM elements: 18 `abbr` plus 2 `span` (the rest of the 120 `title=` hits are component props such as `title="..."` on cards and dialogs).
- Busy text labels: 45 in 31 live files (54 total including library). `aria-busy` used once. `animate-spin` used once.
- `<progress>`: 1 (LIBRARY). `role="progressbar"` on a `div`: 2 (live).
- `<table>`: 5 (3 live). `navigator.clipboard`: 2 call sites, 2 behaviours.
- Method: Grep for leads, then read each file named above. The live/library split comes from a throwaway import-graph script in the scratchpad (`reach.mjs`, `count.mjs`), not from reading every importer. Where a runtime effect needs a browser (focus ring after mouse click, page scroll behind a modal, toast layering), I marked it `[I]`.
- Not done: no browser check, no jsdom check of `showModal`, did not read the export server actions, did not compare the rendered pixels of the 3 select variants.


---

# Sweep B: the two findings still open (B9, B11)

### B9. Landing page says the same claim in four places
- **Where:** `app/page.tsx:41-63` (6 paragraphs), `:116-127` (2 subs), `components/landing/LandingHero.tsx:64`, `HowItWorks.tsx:50-92` (5 sentences), `WhyEventar.tsx:26-45`. The claim "a running log alongside iCMECPD and your college, not a replacement" appears at `app/page.tsx:49`, `LandingHero.tsx:64`, `HowItWorks.tsx:65`, `RecordClient.tsx:42`. "That scan is the moment attendance becomes a fact" appears twice (`HowItWorks.tsx:55`, `:82`). **Verified.**
- **User goal:** decide in seconds whether Eventar is for them.
- **Why prose is wrong:** `HowItWorks` is already an icon stepper, but each step still carries a 15-25 word sentence. `FeatureBand` repeats what `WhyEventar` and `HowItWorks` already said. 18 marketing sentences on one page.
- **Pattern:** keep the five-icon stepper and cut each step to a title plus at most 8 words. Remove `FeatureBand` or fold it into `<details>` (guide `accordion`). Say the iCMECPD relationship once, as a footnote line (regulator-facing, required wording).
- **Cost:** M. Marketing copy needs Ivan's sign-off (Frontend Design Standard). Hold this behind a render.
- **Required wording:** the "not a replacement / not college-verified" disclaimers.

### B10. Published event "Edit" page: six cards each describe a link, plus a three-sentence lock paragraph
- **Where:** `app/events/[id]/edit/page.tsx:428, 442, 456, 475, 491` (ActionCard `body=` lines) and `:382-391`. **Verified.**
- **Text:** "Registration progress, attendance, and live event status." / "Registrations, attendance, and post-event survey results." / "Anyone who scans this lands on the public registration page." / "Tablet-friendly roster, QR scanner, manual mark-attended." / "Available once registration closes." and "Details are locked after publishing. You can still change accreditation above and the registration close date on Event Manager. To stop this event, cancel it from Events."
- **User goal:** go to the next place, or learn that details cannot be edited.
- **Why prose is wrong:** each card body paraphrases the link label next to it. The details page already navigates the same destinations with `ActionToolbar` (`details/page.tsx:635`, icon plus label). The lock fact is already drawn as a lock icon with a title in `details/page.tsx:622-632`.
- **Pattern:** reuse `ActionToolbar` for navigation and the `LockIcon` plus a "Locked" chip. Put the lock exceptions in a toggletip or a two-link row ("Close date → Event Manager", "Cancel → Events"). Keep only the capacity and the registrant-export reason lines (`:412`, `:491`): they carry state or a disabled reason.
- **Cost:** M.
- **Required wording:** no.


### B11. Complete-profile step 1: the consent says the same thing twice
- **Where:** `app/account/complete/CompleteClient.tsx:333-334`, `:344`, `:350`. **Verified.**
- **Text:** "Eventar uses your professional identity to release CME/CPD credit for events you attend. By continuing you agree to Eventar using your details for this. The full terms and privacy policy are not published yet. We will show them to you before launch." then the checkbox: "I agree to Eventar using my details this way. I know the full terms and privacy policy are not published yet." then "Tick the box above to continue."
- **User goal:** consent and continue.
- **Why prose is wrong:** the paragraph and the label state the same agreement and the same "terms not published" fact. The disabled-button reason (`:350`) is kept by the repo rule.
- **Pattern:** use `ConsentCheckbox` (bold label plus small description). Label: the agreement. Description: the purpose sentence. Delete the paragraph's second and third sentences.
- **Cost:** S.
- **Required wording:** **YES.** This is consent. Deduplicate only after Ivan or legal confirms which text counts as the record of consent. The explicit-consent sentence must stay visible. Do not hide it in a disclosure. Do not delete `:350` without Ivan's ruling (skill `disabled-control-explains-why`).


