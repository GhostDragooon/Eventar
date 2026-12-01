# Walk r5: attendee-state

| Row | Verdict | Evidence |
|---|---|---|
| 1 A5 upcoming + register | PASS with findings | [X] prac1 signed in at 375. /account/registrations: "Upcoming / ZZ-R5 main / Check-in opens at 05 Dec 2026, 19:01 (GMT+8) / Find more events". History empty state populated with copy + links. Registered on pass via Events list: "You are registered. It is under Registrations." DB one row, user_id=prac1, code 26HJHK; Registrations lists both. scrollWidth 375=375. Findings F1, F2 |
| 2 check-in before/inside/after | PASS with findings | [X] walk-window on pass; snapshots of Registrations, /account/check-in, event page, pass, self_serve off (all 3) and on (fixture set by SQL, not UI). Before: "Opening soon / Show my pass", no confirm button, "Check-in opens at 00:16 on Tue 1 Dec". Inside off: "please see reception with this pass"; on: "Confirm I'm here" (44px). After unchecked: "Check-in for this event has closed. Please see a member of staff.", no button, History "Registered". Wrong codes ZZZZZZ / 26hjhk (known) / bad / none: refusal pages, 0 check-in rows. Click: "You're checked in. at 30 Nov 2026, 20:17 · via self-scan"; DB 1 row method qr, status attended; revisit keeps 1 row. F3, F4, F5 |
| 3 stale confirm page | PASS | [X] guest Y3WB69 (user_id NULL) registered on pass; confirm page loaded inside, window moved to after, clicked: "Check-in for this event has closed. Please see a member of staff.", button and "Tap when you arrive" removed; DB status registered, 0 check-ins; reload same refusal. |
| 4 History after check-in | PASS with NIT | [X] While live: Registrations "Happening now / You are checked in", History still empty. After end: History "ZZ-R5 pass / Attended / Checked in 30 Nov 2026, 20:17 · via self-scan / Points not on record yet"; Registrations drops it. Way back = bottom nav; history row is not a link. |
| 5a A6 organiser entry while signed in | PASS with NIT | [X] Landing as prac1 shows no organiser log-in (Organiser tab: "Talk to sales" only); signed out the tab header offers "Organiser log in" /login. /login, /dashboard, /events/new as prac1: "You're signed in as zz-r5-prac1@example.test. Organiser log in is for organiser emails only." + "Back to my registrations" + "Sign out and use another email"; session kept (/account/registrations loads). F6 |
| 5b cold start sign-in | PASS | [X] signed out, /account/sign-in without next, link opened: lands /account/registrations. Signed out /account/record redirects to sign-in?next=%2Faccount%2Frecord. |
| 6 A7 staff on public page | PASS with MINOR | [X] admin2 on main: "You're signed in as an organiser. This creates a guest registration.", fields not prefilled; guest registered ("Registered as a guest"), DB 6C4JVZ user_id NULL registered. Rows for staff auth id 0 before and after in professional_profiles, practitioner_licences, consent_records, participation_evidence, additional_appointments, society_memberships, credit_ledger, registrations; /account/record, /account/registrations, /account/complete redirect to /dashboard. F7 |
| Cleanup | done | [X] prac1 and admin2 signed out by app Sign out; protected pages redirect to door. pass restored: self_serve false, window before (now+5h); its one check-in (26HJHK) remains. Added regs: 26HJHK (prac1), Y3WB69 (zz-r5-attstate-g1), 6C4JVZ on main (zz-r5-attstate-g2). |

## Findings

Tags [X] executed. No BLOCKER, no MAJOR.

- F1 MINOR [X]. Registered signed-in attendee gets no registered state on the event page. Steps: register on pass, Registrations, tap "ZZ-R5 pass". Page: "Registering ... Register / Registering as Zed ZZ-R5 Prac". Only after tapping Register: "That email is already registered for this event." No pass link there. DB: 1 row, code 26HJHK. The Registrations row links only to this page; "Show my pass" appears there only once the window is open (Check-in tab shows it earlier, "Opening soon").
- F2 MINOR [X]. Success panel says "You're registered. We couldn't send email; show this screen to staff." but shows no code or QR; guest (Y3WB69) gets only "Sign up" and cannot reopen the screen from any link. Staff variant: "Registered, but the confirmation email did not send. Check the address and contact the guest another way." (no code). Email is the local stub; same copy path on a real send failure [R] RegisterCard.tsx:455-479.
- F3 MINOR [X]. Live event page for a registered attendee, both before and after check-in: "Event in progress / Registration has closed. If you're at the venue, please see the event staff at check-in." No pass link; tells a checked-in person to see check-in staff. DB: attended, 1 check-in.
- F4 known [X]. Closed pass still shows QR and "Present your personal QR code below..." above "Check-in for this event has closed. Please see a member of staff."
- F5 MINOR [X]. Pass page has no link in its body and no phone bottom bar; header Account menu offers History, Profile, Account, Sign out (no Registrations, no Check-in). After self check-in the only body link is "Browse events".
- F6 NIT [X]. /login while signed in as attendee: header still shows "Log in" (opens /account/registrations).
- F7 MINOR [X]. Staff on a public event page at 375: bottom bar has two items both labelled "Events" (grey to /events, highlighted blue to /dashboard, which is not the current page). Shot: scratchpad/r5/shots/attendee-state-a7.png.
- F8 NIT [X]. History: row is not a link; non-CPD event shows "Points not on record yet"; an ended, never-checked-in event sits under Attendance as "Registered". Footer links 21px and logo link 30px high on public shell.
- Known re-observed [X]: lowercase code 26hjhk rejected ("Code not recognised"), 0 check-ins.
- Environment note [X]: local /events lists leaked "F1-F5 Fixture ..." and "Eligibility Fixture ..." events above the ZZ-R5 ones (not product behaviour; another session's test data).

## Not run

- Registrations empty state (prac1 already had a registration).
- Turning self check-in on through the organiser UI (set by SQL on the ZZ fixture).
- Multi-occurrence events, desktop and mid widths.
