# MVP walk r5: attendee-signup

| Row | Verdict | Evidence |
|---|---|---|
| A1 | PASS [X] | 375px, signed out. Landing "Sign up" to /account/sign-up, "Log in" to /account/sign-in. Event page "Log in or sign up" to /account/sign-in?next=/events/0db8d79f; sign-in has "New here? Sign up". No overflow (375/375) on 5 pages. |
| A2 | PASS with findings [X] | Landing Sign up, magic link, wizard, /account/registrations. Unticked consent: Continue disabled + "Tick the box above to continue." (0 consent rows); after tick 2 rows tos-0.1-draft, pp-0.2-draft. Whitespace names disabled. Bad email refused (field cleared, F3). Phone "abc" saved (F1). Name saved untrimmed (F2). Reload on step 3 drops typed text; step 4 reload lands on Registrations with "Add a licence" (known). note.txt / fake.jpg: "Choose a JPEG, PNG, or WebP picture."; 7.2MB: "That photo is over 6MB. Choose a smaller one."; avatar_url stays null; 64px png: "Photo uploaded.", avatar_url set (2nd account zz-r5-prac1b). Consent copy links no document. Profile row read back. Licence declare NOT RUN. |
| A3 | PASS [X] | Registrations "Find events" to /events with attendee tab bar (Events current), 27 cards, tapped ZZ-R5 main, "← Back to my registrations" on event page. |
| A4 signed in | PASS with findings [X] | ZZ-R5 main, row 8ed50b17: user_id 7bdebd1e, profile_snapshot set, source self_registration, code 78TATA. Success: "It is under Registrations." + Registrations link; list shows the event. Revisit shows empty-state form again (F4); resubmit refused "That email is already registered for this event.", still 1 row. Changing email while signed in made a guest row (zz-r5-other, user_id null, no snapshot): no identity attached. |
| A4 guest | PASS with findings [X] | Empty / whitespace name: Register disabled, "Enter your name to register." (known "no reason" not reproduced). "abc": browser refusal; "abc@x": "Please enter a valid email address.", values kept; duplicate in capitals refused. 0 rows from wrong turns; 1 guest row (user_id null). Success has "Sign up" (/account/sign-up?next=/account/claim) (F5, F6). |
| Capacity race | PASS [X] | Form open at 1/2, SQL filled seat, submit: inline "This event is at capacity.", count stays 2. Reload: "2/2 registered. This event is full." + Browse link. |
| Sign out | PASS [X] | prac1 and prac1b to /; /account/registrations then redirects to sign-in with next. |

## Findings

No BLOCKER. No MAJOR. All local build, 375x740, [X].

- F1 MINOR. Wizard step 2: Phone "abc" enables Continue and saves. DB `users.phone = abc`.
- F2 MINOR. Wizard step 2: First name "  Zed " saved untrimmed. DB `users.first_name = "  Zed "`, also copied into `registrations.profile_snapshot.first_name`; `full_name` is trimmed.
- F3 MINOR. /account/sign-up: enter "abc@x", Next. "Please enter a valid email address." and the typed value is cleared. (Guest register form keeps it.)
- F4 MINOR. Registered user opens the event again (also by tapping it on /account/registrations): page shows "Register", "Registering as Zed ZZ-R5 Prac ... not you? Edit the fields below." and a Register button. No registered state; learns only by submitting: "That email is already registered for this event."
- F5 MINOR. Success with email unsent: "You're registered. We couldn't send email; show this screen to staff." then "Closer to the event we'll email your personal check-in pass." The screen has no name or code to show (shots/attendee-signup-A4-guest.png); a reload loses it. Email is stubbed locally; the failure copy is [X], production frequency [I].
- F6 NIT. Guest success "Sign up" button has no sentence saying why (record / claim this registration). Signed-in user registering another email sees "You're registered" about that other person.
- F7 NIT. Wizard photo: the previous error ("That photo is over 6MB. Choose a smaller one.") stays after a new file is picked, until Upload.
- Known, extended (MINOR): reload at wizard step 4 lands on /account/registrations; "Add a licence" recovers the licence, but no photo upload was seen on /account or /account/profile, and `saveAvatar` is called only by the wizard [R].
- Known open (handoff_20261121 item 2, not re-counted): consent step says terms "are not published yet", yet DB records `terms_of_service tos-0.1-draft` and the checkbox text does not name terms of service. No document is linked, so no dead link.

Fixture note: local /events and the licence body list are full of test rows (F1-F5 Fixture, A2-CUM-... RLS Test Body); not a product finding.

## Not run

- Licence declaration (wizard and profile).
- Guest "Sign up" to /account/claim.
- Door "Trouble logging in?", expired or reused magic link.
- Mid-width and desktop layouts (brief set 375 only).

Data left: users zz-r5-prac1, zz-r5-prac1b; registrations zz-r5-prac1, zz-r5-other, zz-r5-guest (main), zz-r5-race (capacity).
