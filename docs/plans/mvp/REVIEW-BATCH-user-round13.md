BLOCKER 0 / MAJOR 0 / MINOR 11 / NIT 4. Rows not reached: none.

# User re-walk, round 13: the six fixes (walk r5 M1-M5 and the staff address row)

## Row 1: finished event a7582cfd (details, Check-in), 375 and 1280, staff

Fix holds. "Pass delivery" shows "0 of 2 delivered", "2 attendees had no usable pass.", per person "not sent / nothing went out to them". It offers no resend. No horizontal overflow.

- MINOR [X] Check-in page of the ended event: "Walk-in" is enabled while "Scan badge" and "Enter code" are disabled. Pressing it opens a "Walk-in registration" form with name and email fields that says "Check-in is closed. This event has ended."; "Register & check in" is disabled. The lead line still says "Live capture only: scan, enter a code or add a walk-in." Expected: Walk-in disabled, lead line gone or past tense.
- MINOR [X] Details page: Survey tile still says "Armed / fires 10 min after end" although the event ended "1d 22h ago". User cannot tell whether it fired. Expected: past state.
- MINOR [X] Details page: three exports say "Available once credit is posted." (two) and "Available once attendance is recorded." Attendance is "final · 0 of 2" and check-in is closed, so neither can happen. Expected: "No attendance was recorded."
- MINOR [X, button not pressed] Details page: "Send survey invites" is enabled under "no attendees", "Response rate 0 of 0".
- NIT [X] "Passes sent 0 / 2 outstanding" still reads as pending work. Status card prints "Status / Status Wrapped". The details page keeps a "Check-in" button to the closed desk.

## Row 2: two desks, event fb025705, staff

Fix holds. Changed data: one row, registration 7238730f ("ZZ R5 Feed C") registered to attended, method manual, 2026-11-30 13:03:41 UTC, via desk A "Check in" button at 375.

[X] Desk B (no reload, same page object, websocket stayed open) showed "Checked in (4) / Pending (1)", status "4 / 5", and removed Feed C from its open Pending tab within about 1.6 s. All / Checked in / Pending tabs on B list the right people; tab buttons 44px. B has no "Check in" button for Feed C afterwards; entering the code on B answers "Already attended at 30 Nov 2026, 21:03." (missing name already recorded in DEFERRED). At 1280 both desks agree, no overflow. Not exercised: tapping a stale button on a disconnected desk (needs a second data change). Live update itself was watched at 375 only.

No findings.

## Row 3: attendee with no licence (prac2), 375 and 1280

Fix holds. /account/complete and reload stay on "Step 4 of 4: Licence" with licence and photo cards. "Back" opens step 3 with saved values filled; "Continue" returns to step 4. "Done" lands on /account/registrations, which says "Account setup is not finished: no current licence is declared..." with "Add a licence". No licence declared, no file uploaded (licence row count unchanged, 2211). No horizontal overflow.

- MINOR [X] "Add a licence" opens /account/profile at the top ("Your professional profile"). The "Declare licence" button sits about 2300px down at 375 (viewport 760). A user who pressed "Add a licence" sees workplace fields and no jump to Licences. Expected: land on the Licences section.
- MINOR [X] 375: after "Back" the page keeps its scroll (y=389); the step heading is cut at the top, the stepper is out of view, focus drops to body. Expected: scroll to the step top.
- NIT [X] /account/complete?next=/events: "Done" goes to /account/registrations, not /events. An event page passed as next does work ([X], both widths); only the list path is dropped. /dashboard and //evil.example correctly fall back to registrations.

## Row 4: bad invite links, signed out, staff, attendee, 375 and 1280

Fix holds for the message: /invite/garbage and 31 letters show "This invite can't be used. This invite link isn't valid. Check that you copied all of it, or ask your admin for a new one." No overflow. (32 letters, signed out, shows the accept card; consistent with the intended answer-after-Accept.)

- MINOR [X] The card has no way out of its own: no link or button. Signed in (staff and attendee) the blue "Log in" (phone bottom bar, desktop header) goes to /login?next=/invite/garbage and returns to the same card, so the most prominent button appears to do nothing. Exits are only "Events" and the logo; nothing says "go to your dashboard / account". Expected: one button in the card that leaves.
- MINOR [X] Signed out: "Log in" on that card opens "Log in to accept your invite ... return you to your invite" for a link just called invalid.

## Row 5: partner link errors on event 2716057a edit, staff, 375 and 1280

Fix holds for the core: Save changes and Save & Preview refuse, no preview tab opens, a banner by the buttons names the row ("Hosted by 1 link: enter a full web address that starts with https:// or http://."), takes focus on first refusal and is on screen. Both bad fields get a red message / aria-invalid. Event, agenda and accreditation rows unchanged (checksum and updated_at 13:01:44 same before and after); Save pressed only with a bad link present.

- MINOR [X] The page does not move to the bad field. After Save the field is about 2500px above the viewport at 375 (1500px at 1280), focus is on the banner, and the banner is not a link. The user scrolls up several screens to find it. Expected: focus and scroll to the first bad field, or a "go to field" link.
- MINOR [X] The banner does not clear while fixing. After the named link is corrected it still shows "Hosted by 1 link: ..."; with all links corrected it still shows the "Organised by 1" error until the next Save.
- MINOR [X for not flagged; the drop is from code read, serializePartners] A bad link on a row with an empty name ("javascript:alert(1)") is not marked, and a successful save would drop the typed link without saying so.
- NIT [X] With two bad links the banner names only the first, no count. A repeat Save leaves focus on the button, so the unchanged banner gives no new signal.

## Row 6: /events/not-a-uuid/{checkin,edit,details,registrations,analytics,poster}, staff, 375 and 1280

Fix holds. All six show "404 / This page doesn't exist." with "Home" and "Upcoming events", no error screen, no overflow.

- NIT [X] Staff on an organiser URL get only public exits: "Home" goes to the landing page and "Upcoming events" to the public list; none goes back to the organiser events list. (Header "Log in" is the known item and is not counted.)

## Coverage

All six rows reached at 375 and 1280. Not exercised: row 2 live update watched at 375 only (1280 shows both desks agreeing afterwards), and no stale tap on a disconnected desk; "Send survey invites" and the accreditation "Save" on row 1 not pressed; a successful partner save not executed. One data change: registration 7238730f checked in. Every walk is headless Chrome on the local stack, port 3100.
