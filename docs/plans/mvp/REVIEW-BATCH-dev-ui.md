# REVIEW-BATCH: developer review, uncommitted UI behaviour changes

Scope: diff against HEAD in components/, app client components. Read from source only; nothing applied.

## Findings

Counts: BLOCKER 0, MAJOR 0, MINOR 7, NIT 5. Nothing was run: no browser, tests or build.

### 1. MINOR: fresh server rows can overwrite a newer Realtime row
`app/events/[id]/checkin/RosterClient.tsx:109-111`
- Scenario: desk A checks in a person, and the action revalidates the page. The server reads the roster. Desk B then checks in a second person, and the Realtime UPDATE reaches A before A applies the response. `setRoster(initialRoster)` puts the second person back to pending. No later event corrects it until another revalidation. Speaker check-in revalidations would do the same if they refresh this route (not checked).
- Verified: replace read from source; the ordering is inference.
- Fix: when replacing, keep the local row if it is `attended` with a `check_in_at` and the incoming row is `registered`. If an undo of attendance exists, compare a row version instead.

### 2. MINOR: a thrown error in the photo upload reaches the error boundary
`app/account/complete/CompleteClient.tsx:273-297`
- Scenario: the connection drops after the Storage upload, and `saveAvatar()` (line 289) rejects. `isPicture` (line 277) can also reject if the file can no longer be read. The async transition has no `try`, so React sends the error to the route error boundary. Step 4 state, including a half-typed licence, is lost. The new test covers only the `getUser` offline case.
- Verified: no `try` read from source; boundary behaviour is React 19 inference.
- Fix: wrap the transition body in `try/catch` and call `refuse('Could not upload right now. Please try again.')`.

### 3. MINOR: row role chips stay live when roles failed to load
`app/events/[id]/registrations/RegistrationsClient.tsx:189` (compare line 207)
- Scenario: the roles read fails. The banner says chair and presenter are not shown. From `lg` up, every row still shows both chips as unpressed toggles, and a click writes. The Edit window now hides the Roles group, so the two surfaces disagree.
- Verified: read from source. HEAD passed the same value to the row, so the row part is not new.
- Fix: `canEditRoles={canEditRoles && !rolesUnavailable}` at line 189.

### 4. MINOR: role errors are announced again after the window closes
`app/events/[id]/registrations/RegistrationsClient.tsx:142-147, 452-456`
- Scenario: a role change fails inside the window, and `role="alert"` speaks it. On close, the page copies mount as new alert nodes, so every stored error is spoken again, old ones included. Opening the window repeats this person's errors too.
- Verified: mount logic read from source; screen reader behaviour is inference.
- Fix: keep the page copies mounted and use `role="alert"` only on the newest, unannounced message; or accept and record it.

### 5. MINOR: "Last registration" cannot be seen below `lg`
`app/participants/ParticipantsClient.tsx:77, 88-90`
- Scenario: on a phone or tablet the column is `max-lg:hidden`. The folded row and its opened state show only name, email and counts. HEAD showed the date (by sideways scroll).
- Verified: read from source. May be an intended pick; confirm.
- Fix: add the date as a third line in the `lg:hidden` cell, or show it when the row is open.

### 6. MINOR: a refused `saveAvatar` leaves the replaced object unchecked
`app/account/actions.ts:849` with `CompleteClient.tsx:284-289`
- Scenario: the browser has already upserted over the old photo. `saveAvatar` then hits the rate limit and returns before the download check. The user reads "Too many attempts", but the stored photo is already the new one, served at the old URL once caches expire.
- Verified: order read from source. Server file, noted because the client flow depends on it. No surface shows avatars yet.
- Fix: run the byte check before the rate limit, or word the message and DEFERRED note to match.

### 7. MINOR: "Go to <section>" scrolls but leaves focus on the button
`app/events/new/NewEventForm.tsx:600`
- Scenario: a keyboard or screen reader user presses "Go to Basics". The view scrolls; focus and reading position stay in the bar. The next Tab can scroll back.
- Verified: read from source.
- Fix: give the section `tabIndex={-1}` and call `focus({ preventScroll: true })` before scrolling.

### 8. NIT: an open participant row closes when the search changes
`app/participants/ParticipantsClient.tsx:83`: the key holds the filtered index, so filtering remounts `PersonRow`. Verified from source. Fix: key on the index in the unfiltered list, or a stable id.

### 9. NIT: focus drops to the body after a final check-in refusal
`app/(public)/checkin/confirm/ConfirmButton.tsx:47`: the focused button unmounts. The alert is still spoken. Inference. Fix: focus the alert paragraph.

### 10. NIT: phone focus order differs from visual order
`components/shell/StaffShell.tsx:245`: Sign out sits in the top header but follows the bottom-bar links in the DOM. Verified DOM order; the effect is inference.

### 11. NIT: calendar days can be narrower than 44px on narrow phones
`components/event-form/DatePicker.tsx:172`: `w-full max-w-11` in seven columns shrinks when form padding leaves under 308px. Inference, needs a 320/375 measurement.

### 12. NIT: the "N of 6 typed" hint is not announced
`app/events/[id]/checkin/ScanAndManual.tsx:259-268`: no live region, so a screen reader user with an older 4-character code is not told to press Check in. Verified from source. Fix: `aria-live="polite"` on the hint.

## Checked, no finding
- `lib/utils.ts` registers the type scale, so `cn()` does not evict colour classes. No added `text-*` type or `max-w-*` container class lacks a token.
- Removed `min-h-11` sites sit on primitives that are now 44px. No native `<button>` with a small fixed height was found under the new global minimum.
- `PersonRow` callers have no interactive controls in child cells.

## Not reached
- Round 13 items (skipped on purpose).
- Class-only diffs file by file: profile, record, claim, settings, onboarding, analytics components, event-discovery, event-form (other than DatePicker, PartnersSection), landing, marketing, auth, details sections, survey, public event pages.
- Server action and route diffs (outside client scope).
- Test files beyond case names, except `PersonRow.test.tsx`, `recordRows.test.ts` and part of `CompleteClient.test.tsx`; "would pass without the change" was not proved for the others.
- Any rendered, contrast, spacing or runtime check.
