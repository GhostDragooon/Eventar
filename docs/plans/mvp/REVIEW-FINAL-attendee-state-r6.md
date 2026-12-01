# Walk r6: attendee-state (check-in and record rows x attendee)

Local production build :3100. Desktop 1280x800. [X] executed, [R] read in code, [I] inferred.

| Row | Verdict | Evidence |
|---|---|---|
| A5 empty states | PASS | [X] new attendee a1: /account/record signed out goes to sign-in?next=; mailed link goes to /account/complete (4-step wizard, each greyed Continue states why); Done lands /account/registrations: "No upcoming events / Find events" + "Add a licence". History: "No past events yet..." + Browse events, Registrations, Account links; "No points in your History yet..." |
| A6 organiser URLs as attendee | PASS | [X] /login, /dashboard, /events/new: "You're signed in as zz-r6-state-a1@example.test. Organiser log in is for organiser emails only." + Back to my registrations + Sign out and use another email. Session kept: /account/registrations loads afterwards. |
| A5 register + upcoming | PASS (known items) | [X] a1 registered on pass (code P39Q3E, user_id = a1, source self_registration, status registered); Registrations "Upcoming / ZZ-R6 pass / Check-in opens at 01 Dec 2026, 12:30 (GMT+8)". Known: success panel "show this screen to staff" shows no code; event page still shows Register to the registered user. |
| Check-in before | PASS | [X] self_serve off and on: pass says "Check-in opens at 12:30 on Tue 1 Dec ...", no confirm button; Check-in tab "Opening soon / Show my pass". DB P39Q3E registered, 0 check-in rows. Wrong codes (ZZZZZZ, lowercase = known, none) refused inside window, 0 rows. |
| Check-in inside | PASS | [X] self_serve off: "Check-in is open — please see reception with this pass.", DB 0 rows. On: "Confirm I'm here" (44px), click: "You're checked in. at 01 Dec 2026, 08:35 · via self-scan". DB attended, qr, exactly 1 row; revisit shows same state. Registrations/Check-in show "You are checked in"; History still empty while live. Event page: see findings. |
| Stale confirm after close | PASS | [X] guest UKC9EB (user_id NULL) confirm page loaded inside, window moved to after, button clicked: "Check-in for this event has closed. Please see a member of staff.", button removed; reload same. DB registered, 0 check-in rows. |
| Check-in after / History | PASS (known items) | [X] History: "ZZ-R6 pass / Attended / Checked in ... · via self-scan / Points not on record yet"; Registrations "No upcoming events / Find events"; Check-in "Nothing here yet / See my registrations"; event page "Completed / Event ended" + back link. Checked-in pass still says checked in; unchecked closed pass still shows QR (known). |
| A6 landing organiser tab | PASS | [X] signed-in attendee, Organiser tab: only "Talk to sales" and "Browse accredited events"; no organiser log-in link. Sign out lands /; /account/registrations then goes to sign-in?next=. |
| A7 staff on public page | PASS | [X] zz-r6-state-staff (own fixture staff row) on pass: "You're viewing the public page" + Events to /dashboard; "You're signed in as an organiser. This creates a guest registration."; fields empty. Guest registered: DB zz-r6-state-g2 registered, self_registration, check_in_method NULL, user_id NULL, profile_snapshot NULL. Rows holding staff or auth id: 0 before and after in professional_profiles, practitioner_licences, consent_records, participation_evidence, additional_appointments, society_memberships, credit_ledger, registrations. /account/record, /registrations, /complete, /sign-in all go to /dashboard. Signed out by app Sign out. |
| R14-1 log-in limit | PASS | [X] zz-r6-state-limit: tries 1-5 "Check your inbox"; try 6 "Too many tries. Use the newest link in your inbox, or wait 1 minute."; zz-r6-state-other accepted next, same browser; tries 7 (/account/sign-in) and 8 (/login) refused, same text. Mailpit: 5 mails for limit, 1 for other. 8 submits total. |
| R14-1 rate_limits keys | PASS | [X] keys are magicLink.ip:::1, magicLink.email:<sha256>, magicLink.wait:<sha256(email,network)>; limit email key count 5 and wait key count 5 (refused tries not counted). 870 keys in table, 0 contain "@", example.test or zz-r6. |

## Findings

No BLOCKER, no MAJOR.

New:
- N1 NIT [X]. Register on an event (local stub send fails). Same panel says "You're registered. We couldn't send email; show this screen to staff." and then "Closer to the event we'll email your personal check-in pass." Staff guest variant: "...the confirmation email did not send..." then "Closer to the event the guest receives their personal check-in pass by email." DB: row written, status registered.
- N2 NIT [X]. Sixth log-in submit: refusal shows, email field is emptied, so the user retypes after the wait. Shot: scratchpad r6/shots/attendee-state-r14-refused.png. (Related to known "sign-up door clears a bad email".)

Unfixed since r5, not in the brief's known list:
- r5 F6 NIT [X]. /login while signed in as attendee: header still shows "Log in" (href /account/sign-in).

Known, re-observed [X]:
- Registered attendee still sees Register on the event page (before window).
- Live event page after check-in: "Registration has closed. If you're at the venue, please see the event staff at check-in."
- Pass page has no link in its body before or inside the window.
- "show this screen to staff" shows no code.
- Closed, unchecked pass still shows the QR text and manual code above "Check-in for this event has closed."
- Lowercase code p39q3e: "Code not recognised", 0 rows.
- "via self-scan" for a button tap (DEFERRED self-serve row); check-in and History times have no zone label.

Fixture note [X]: licence body list in the profile wizard is full of "RLS Test Body" rows; not a product finding.

## Fixtures left

ZZ-R6 pass restored: window before (now+5h), checkin_modes self_serve false, staff true. Registrations: a1 (attended, 1 check-in), g1 and g2 (registered, 0 check-ins). Added: users zz-r6-state-a1/-staff/-limit/-other, staff row zz-r6-state-staff (SQL insert, organiser_admin, ZZ-R6 org).

## Not run

- Phone widths (stopped by Ivan).
- Self check-in toggle through the organiser UI (set by SQL on ZZ fixture).
- Organiser CTA press from a public event page (none exists on it); wait expiry after 1 minute and the 5 and 15 minute steps.
- Multi-day events; QR camera scan.
