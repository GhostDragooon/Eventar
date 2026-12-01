# Walk r5: organiser-door (O6-O9, S7, S8)

Tags: [X] executed, [R] read in code, [I] inferred.

| Row | Verdict | Evidence |
|---|---|---|
| O6 | PASS | [X] desk. Details has separate "Registrations" and "Check-in" links, no "Roster". Check-in copy: "To edit a person’s details or roles, open Registrations." Registrations copy: "To check people in, open Check-in." Tabs All 3 / Registered 3 / Attended 0 / Cancelled 0 = DB 3,3,0,0. Chair toggle saved at once ("ZZ R5 Guest Three is now chair."); name edit "Saved changes to ZZ R5 Guest Three Edited."; DB read-back matches both. |
| O7 | PASS with MINOR (F1, F2) | [X] before: copy "Check-in has not opened yet. It opens 60 minutes before the event starts."; Scan, Enter code, row Check in, walk-in submit disabled; Walk-in button opens form with same copy; 0 rows. Stale page then after: row click (x2), Enter code, walk-in all refused "Check-in is closed. This event has ended."; 0 rows after each. Fresh after: "Closed", all entry controls disabled (Walk-in opens form). Inside: Enter code (lowercase typed) checked R5DSKB in, 1 row manual; again "Already attended at 30 Nov 2026, 20:13."; ZZZZZZ "Code not recognised."; no extra rows. Speaker tick control NOT RUN: desk has no speakers ("No speakers are listed on this event’s agenda."). |
| O7 two desks | Known, re-observed | [X] Two browser contexts. Desk 1 checked R5DSKA in (DB row). Desk 2, 10 s, no reload: "1 / 3 checked in", "Checked in (1)", Guest One still "Check in →" (truth 2). Click on desk 2: toast "Already attended at 30 Nov 2026, 20:13."; row and counts stay stale; no duplicate row. |
| O8 | PASS | [X] Whitespace name: submit disabled, "Enter the name to register this walk-in."; Enter key writes nothing. "not-an-email": native "missing an '@'"; "zz-r5@nodot": "Please enter a valid email address."; upper-case duplicate: "This email is already registered. Use code entry to check them in."; regs stayed 3. Valid: DB source=walk_in, status=attended, user_id NULL, profile_snapshot NULL, name trimmed, one registration_checkins row, email_log skipped; staff.id and auth id absent from the row. |
| S8 | PASS (MINOR F3) | [X] capacity staff, inside window, max 2 with 1 taken. Form open, second seat filled by SQL (R5RAC2), submit: "This event is at capacity."; form stays; no new row, no check-in (2 regs, 0 checkins). Walk-ins are not exempt. DB trigger race path not exercised (server pre-check answered) [R]. |
| O9 | PASS with findings F4, F5, F7 | [X] History (sidebar, /analytics) lists "ZZ-R5 ended" and opens Analytics ("← Back to Event"). Events lists active only ("Finished events are in History."). Completed details has Analytics, View full analytics, Evidence / College / Attendance exports (disabled with reason: no credit, no attendance), "Send survey invites", Edit. Registrant export is only on the Edit page; enabled and downloaded. |
| S7 | PASS (MINOR F6) | [X] File registrants-zz-r5-ended-20261130.csv. Formula cell: "'=HYPERLINK(""http://example.test"",""x"")" (leading apostrophe). Header "full_name,email,registered_at"; values "2026-11-30T12:01:24.485124+00:00" (UTC, matches DB), while Start/End rows are "+08:00 (Asia/Hong_Kong)". |
| 375x740 + Sign out | PASS (NIT F9) | [X] innerWidth 375. Check-in, walk-in form, code dialog, Registrations, edit dialog: scrollWidth 375 = clientWidth, 0 elements past right edge, 0 sideways scrollers. Sign out lands /login; check-in URL then redirects to /login?next=... |

## Findings

All [X] unless tagged. F4 is the only MAJOR. No BLOCKER.

### F4 MAJOR: completed event gives a dead-end check-in instruction
Steps: open `/events/a7582cfd-e030-4780-bad4-02cba769a3b6/details` (ZZ-R5 ended), section Pass delivery.
Text: "2 attendees have no usable pass. They can still be checked in by name on the Check-in page."
Check-in page says "Check-in is closed. This event has ended."; Scan badge, Enter code and both row "Check in" buttons are disabled.
[R] `components/details/PassDeliveryPanel.tsx:120-121`; `details/page.tsx:514` passes `windowOpen` true for `completed` too.

### F1 MINOR: stale desk keeps saying open after the server refuses
Steps: load desk check-in inside window, move to after (walk-window.sh), click row "Check in".
Toast "Check-in is closed. This event has ended." is present at 1.5 s and gone at 3 s (tried twice). Page still shows "Live", "Check-in is open.", all controls enabled until reload. Enter code dialog and walk-in form keep their error visible, desk behind still says open. DB: 0 check-in rows. Screenshot organiser-door-O7.png (taken after the toast left).

### F2 MINOR: "Live" before the start time
Desk 19 min before start: details shows "Live", "00h 00m elapsed · 02h 49m to wrap", "Elapsed 00m 00s"; check-in page shows "Live" and "Starts in 19m".

### F3 MINOR: capacity refusal has no next step
"This event is at capacity." does not say how to proceed (raise capacity, or none). Roster behind still shows "All (1)" (DB 2) until reload. After reload, the reopened walk-in form gives no full-event hint before submit. DB: 2 regs, 0 check-ins.

### F5 MINOR: completed event Edit page says registration is live
`/events/a7582cfd-.../edit`: Public page card "Live and accepting registrations." Same page, Registrant export: "Registration closed (event ended)." [R] `edit/page.tsx:410` keys on `status === 'published'` and capacity only. Also: registrant CSV has no entry point on completed Details or Registrations, only under "Edit".

### F6 MINOR: CSV mixes timezones
Start/End rows: "2026-11-28T20:01:24+08:00 (Asia/Hong_Kong)". Column `registered_at`: "2026-11-30T12:01:24.485124+00:00", unlabelled UTC. DB value equal. No status or check-in column.

### F7 NIT: completed-event leftovers
"Survey Armed fires 10 min after end" two days after end (cron not wired locally [I]). Attendance (CSV): "Available once attendance is recorded." although none can be recorded now.

### F8 NIT: duplicate walk-in email wording
"This email is already registered. Use code entry to check them in.": button is named "Enter code"; no code given; shown also for an already checked-in guest.

### F9 NIT: tap targets at 375
"Eventar" home link 34 px high; Enter code dialog Close and "Check in" 43 px.

### Known, re-observed
Second desk stays stale (row O7 two desks).

## Not run
- O7 speaker check-in control (F1 known): no speakers on "desk".
- O7 camera scan path (Scan badge): headless, only enabled/disabled state read.
- S8 database-trigger race (insert between pre-check and insert).
- O9 export file contents for Evidence, College, Attendance (all disabled on "ended"); analytics "Export CSV" not downloaded; "Send survey invites" not clicked.

## Fixture state left behind
desk: Guest Three renamed "... Edited" and chair; 3 check-ins incl. walk-in zz-r5-walk1@example.test; window inside. capacity staff: extra reg R5RAC2; window inside.
