# Walk r6: organiser-door (O6-O9, S7, S8, R14-3)

Tags: [X] executed, [R] read in code, [I] inferred. Desktop 1280x800, local production build :3100.

| Row | Verdict | Evidence |
|---|---|---|
| O6 | PASS | [X] desk. Details has "Registrations", "Check-in" and "Open check-in" links; no "Roster". Registrations: "To check people in, open Check-in."; only Chair / Presenter / Edit controls, no check-in button. Check-in: "To edit a person’s details or roles, open Registrations."; no edit control. Tabs All 3 / Registered 3 / Attended 0 / Cancelled 0 = DB. |
| O7 before | PASS | [X] "Not open yet", "Check-in has not opened yet. It opens 60 minutes before the event starts." Scan, Enter code, row and speaker buttons disabled; Walk-in opens form with same sentence, submit disabled. DB 0 attended, 0 check-ins. |
| O7 inside | PASS with MINOR (F2) | [X] Enter code R6DSKA: "ZZ R6 Guest One is checked in."; again "Already attended at 01 Dec 2026, 08:32."; ZZZZZZ "Code not recognised."; row button checks in Guest Three; DB rows manual. A code of another ENDED event (R6ENDA): "Check-in is closed. This event has ended." (about the other event, not named). A code of another OPEN event (R6CAPS typed on desk; R6DSKB typed on capacity staff) is written to that other event; dialog says only "... is checked in." |
| O7 after | PASS | [X] Stale page: row click twice, speaker, Enter code, walk-in submit: refused / disabled, "Check-in is closed. This event has ended."; toast still there at 4.5 s; DB unchanged (6 attended, 6 check-ins). Stale header still "Live / Check-in is open" (r5 F1, MINOR, re-observed). Reload: "Closed", all entry controls disabled. Details: "1 attendee had no usable pass." (r5 dead-end fixed). |
| O7 two desks | FAIL (F1) | [X] Two browser contexts. Attendee rows: desk 2 updated with no reload (count and row, under 2 s) for code and row check-in: PASS. Speaker tick: desk 2 stays stale (10 s and 20 s); its "Check in" press clears desk 1's tick, no message, DB NULL; reproduced twice. |
| O8 | PASS with MINOR (F3) | [X] Blank / spaces name: submit disabled, no write; bad email: native and "Please enter a valid email address."; upper-case duplicate: "This email is already registered. Use code entry to check them in."; 130-char name: "Too big: expected string to have <=100 characters"; DB unchanged each time. Valid (spaces, mixed case) and staff's own email: toast "Registered & checked in ...", DB source=walk_in, status=attended, user_id NULL, profile_snapshot NULL, trimmed/lowercased, 1 registration_checkins row, email_log skipped, no staff.id or staff auth id anywhere in the row. |
| S8 | PASS | [X] capacity staff, max 2, 1 taken, two desks press "Register & check in" together: one walk-in written; other desk "This event is at capacity." and its roster updated live to 2 / 2. DB 2 regs, 2 check-ins. Reopened form gives no full-event hint before submit; submit refused, DB unchanged (r5 F3, MINOR, re-observed). |
| O9 | PASS | [X] History ("3 completed events") opens "ZZ-R6 ended" Analytics; "Export CSV" downloads (Registered 2, Attended 0, Responded 0). Completed desk: "Attendance (CSV)" downloads the checked-in rows; "Send survey invites" confirms "goes to 6 checked-in attendees", then "Email is off on this server. Nothing was sent."; email_log unchanged (3 confirmation skipped). Sidebar Check-in lands on "Check-in: choose an event". Sign out lands /login; desk URL then redirects to /login?next=... |
| S7 | PASS | [X] ended, Edit page "Export registrants (CSV)": registrants-zz-r6-ended-20261201.csv. Name cell: "'=HYPERLINK(""http://example.test"",""x"")" (leading apostrophe). 2 rows = DB. Zone mix (+08:00 header, +00:00 rows) known. |
| R14-3 | PASS with MINOR (F4) | [X] ended empty details: "nobody registered", "0 no responses", three exports disabled "No attendance was recorded.", "Send survey invites" disabled "No one checked in, so there is no survey to send." Same wording on "ended" (2 regs, 0 attended). Live (capacity staff): "Survey Armed", "Send reminders now", "Attendance (CSV)" enabled, credit exports "Available once credit is posted." [I] unchanged against r5 wording. Analytics page of ended empty still promises arrivals (F4). |

## Findings

All [X] unless tagged. No BLOCKER. 1 MAJOR, 3 MINOR, 1 NIT (new).

### F1 MAJOR: a stale second desk silently clears a speaker check-in
Steps: two browser contexts on `/events/aea843fa-53a8-44e5-b657-e74c6a643d9a/checkin`, "Dr ZZ Six" unticked. Desk 1 presses "Check in": "1 / 1 ... Checked in at 01 Dec 2026, 08:34", DB stamped. Desk 2, 10 s later, still "0 / 1 ... Check in". Desk 2 presses "Check in": no message, desk 2 still "Check in"; DB `checked_in_at` NULL; desk 1 still shows "✓ Checked in". Reproduced twice. Attendee rows update live; the speaker card does not.
[R] `speakerActions.ts` toggles on server state, not on the caller's intent; `SpeakersCard.tsx` seeds state once (`useState`) and `RosterClient.tsx` subscribes only to `registrations`. [R] Reverse case (stale "✓ Checked in" press re-ticks a cleared speaker) not executed. Also: one press unticks, no confirm.
Screenshots: `W/shots/organiser-door-O7-speaker-d1.png`, `-d2.png`.
Proposed fix [I]: send the wanted state (tick or clear) instead of "toggle", and return the server value.

### F2 MINOR (by design, copy gap): a code from another event is accepted or refused without saying whose event
Typed R6CAPS on the desk page of "ZZ-R6 desk": dialog "Checked in / ZZ R6 Staff Cap is checked in."; DB: capacity staff registration attended; desk count unchanged 2 / 3. Reverse (R6DSKB on capacity staff) same; toast "Marked ZZ R6 Guest Two attended (ZZ-R6 desk)." names the event, the dialog does not. R6ENDA on the live desk: "Check-in is closed. This event has ended." (the desk's event is live; no event named, no row written).
Cross-event success is documented as intentional (`docs/plans/2026-05-22-eventar-phase-4-checkin-design.md:185,429`, mitigation = title in toast). Screenshot `organiser-door-O7-crossevent.png`.

### F3 MINOR: walk-in long name shows raw validator text
130-character name, submit: "Too big: expected string to have <=100 characters". No write.

### F4 MINOR: finished event Analytics promises future data
`/events/dbafaadc-6bfc-4c0c-9a84-cfe1e558d436/analytics` (ended empty; same text on ended): "No check-ins recorded yet. The page will fill in once attendees arrive and submit feedback." Check-in is closed, so neither can happen.

### F5 NIT: "No arrivals yet." on completed event details (ended, ended empty)

### Known, re-observed
- "Live" before start ("Starts in 28m"; details "00h 00m elapsed").
- r5 F1 stale desk header stays "Live / Check-in is open." after refusal (toast itself now still visible at 4.5 s).
- r5 F3 no full-event hint on walk-in form.
- r5 F5 completed event Edit page "Live and accepting registrations."
- r5 F8 "Use code entry to check them in." (button is "Enter code").
- Registrant CSV mixes zones.

### Fixed since r5, held
Second desk updates live (attendee rows); finished-event pass delivery copy ("had no usable pass").

## Not run
- Camera scan (Scan badge): state only.
- Page loaded before the window, left open until it opens.
- S8: which layer refused the loser (server pre-check or DB trigger).
- Evidence and College export contents (disabled, no credit); real survey send (email off).

## Fixture state left behind
desk: window after; 7 regs (3 fixtures, walk-ins door walk / staffmail (zz-r6-admin2 email) / toast, SQL row R6DRPD pending); 6 attended, one of them (R6DSKB) from the capacity staff desk; speaker unticked. capacity staff: window inside; 2/2 attended (R6CAPS checked in from the desk page, walk-in "door race a").
