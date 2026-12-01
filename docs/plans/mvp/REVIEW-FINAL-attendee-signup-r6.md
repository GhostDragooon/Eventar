# REVIEW-FINAL attendee-signup, r6

| Row | Verdict | Evidence |
|---|---|---|
| A1 | PASS [X] | 1280x800, signed out. Landing "Sign up" opens /account/sign-up; header "Log in" opens /account/sign-in. Doors link each other ("New here? Sign up" / "Already have an account? Log in"). Event page: "Log in or sign up" to /account/sign-in?next=/events/71b6367e…. |
| A2 sign-up, wizard steps 1-3 | PASS with known [X] | New account zz-r6-signup-a. Bad email "Please enter a valid email address." (field cleared, known). Link to /account/complete. Consent unticked: Continue disabled, "Tick the box above to continue."; tick writes tos-0.1-draft + pp-0.2-draft (known). Reload keeps step 2. Whitespace disabled; phone "abc" enables Continue (known); first_name saved "  Sig " (known). professional_profiles row read back (medicine, resident). |
| A2 wizard reload step 4 | PASS [X] | Reload stays on "4 Licence" with form, upload, Back, Done. Fixed since r5, holds. |
| A2 licence declaration | PASS [X] / cut save FAIL | Whitespace number: Declare disabled. HKCP ZZR6-M1 declared: card shows, practitioner_licences row status declared. "Done" to /account/registrations (practitioner nav, "No upcoming events", Find events). Cut declare: whole page becomes error screen (F1). |
| R14-6 cut photo upload (SIMULATED, route abort of POSTs) | PASS [X] | 3 POSTs aborted: "Could not upload right now. Please try again." under Upload, button enabled, avatar_url null. Retry stored avatar_url. shots/attendee-signup-R14-6.png |
| A3 | PASS [X] | Registrations (a) nav link to /events, practitioner nav (seen on account b2), 31 event links, ZZ-R6 main opened by click; event page "← Back to my registrations". Local list full of test fixtures (not a product finding). |
| A4 guest + claim | PASS with known [X] | Empty / whitespace name: Register disabled. "abc@x": "Please enter a valid email address.", values kept, no row. Success: guest row user_id null; "couldn’t send email; show this screen to staff" (known). Duplicate in capitals refused, 1 row. Second guest b2: "Sign up" to /account/sign-up?next=/account/claim, page says use same email; magic link, wizard (next kept), licence skipped, /account/claim: "Linked 1 past registration to your account."; row user_id = b2, profile_snapshot set. Listed under Registrations. |
| A4 signed in | PASS with known [X] | a: form prefilled "Registering as Sig ZZ-R6 Signup · …"; row user_id = a, snapshot set, source self_registration; "You are registered. It is under Registrations." + link works. Revisit shows Register again (known); resubmit "That email is already registered for this event.", 1 row. |
| A4 cut guest submit (SIMULATED) | PASS [X] | In-place "We couldn’t complete the registration just now. Try…" , 0 rows. |
| Capacity race | PASS [X] | Two browsers at 1/2 clicked Register together. Guest won; signed-in a got "This event is at capacity." DB count 2. Reload both: "2/2 registered. This event is full." + "Browse 18 open events". Third visitor sees full panel, no form. |
| R14-5 | PASS [X] | Registrations banner "Add a licence" to /account/profile#licences: scrollY 1305, #licences top 120px in 800px viewport. shots/attendee-signup-R14-5.png |
| Sign out | PASS [X] | a and b2 to /; /account/registrations then redirects to sign-in with next. |
| Cut saves outside photo (SIMULATED) | FAIL [X] | Consent, identity, wizard declare, profile declare: error screen (F1, F2). |

## Findings

No BLOCKER. 1 MAJOR. Local build, 1280x800.

- F1 MAJOR [X]+[R]. "Try again" on the error screen does nothing. Steps: wizard consent step, tick, abort POSTs (Playwright route, simulated), Continue; restore network; press "Try again" twice. Page text stays "Something broke / We hit an unexpected error. / Your data is safe. Try again. If it keeps happening, tell the organiser." Each press logs PAGEERROR "u is not a function". Cause: app/error.tsx (lines 36, 39, 106) calls `unstable_retry`; installed next 16.4.5 passes `retry` (node_modules/next/dist/client/components/error-boundary.js:113-114; docs error.md "retry"). Upgrade commit 73361e3 (2026-11-04). app/error.test.tsx supplies `unstable_retry` itself, so it passes. app/error.tsx is the only error boundary file, so organiser pages are affected too [I]. Recovery today: browser reload or Home (goes to /).
- F2 MINOR [X]. A cut save replaces the whole page with that error screen and drops typed values: wizard consent, identity, licence declare, and /account/profile licence declare. No row written (identity first_name still null; 0 licences). Photo upload and guest register handle it in place. [R] CompleteClient.tsx has one catch only (upload, line 301). Professional step and other profile saves: not run [I].
- F3 MINOR (seen r3) [X]. Capacity race loser: "This event is at capacity." with Register still enabled and no next step until reload.
- F4 NIT [X]. /account/claim after "Linked 1 past registration to your account." still shows the "Link past registrations" button.

Known, re-observed [X]: sign-up door clears bad email; phone "abc" enables Continue (not saved with abc this round); first name saved untrimmed ("  Sig "); consent records terms_of_service while unpublished; registered user still sees Register; "show this screen to staff" shows no code; mixed date formats.
Fixed since r5, holds [X]: wizard keeps step 4 on reload.

## Not run

- Phone rows (by brief).
- "Trouble logging in?", expired or reused magic link.
- Cut save on professional step and non-licence profile saves.
- Duplicate licence declaration (card replaced the form after declare).

Data left: users zz-r6-signup-a, zz-r6-signup-b2; registrations main: zz-r6-signup-a, -b, -b2; capacity: zz-r6-signup-race (event now 2/2). Licence HKCP ZZR6-M1 on a. Both personas signed out.
