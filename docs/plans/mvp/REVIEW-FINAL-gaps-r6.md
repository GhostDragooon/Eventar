# REVIEW-FINAL r6: lens gaps (never-walked flows; desktop 1280x800)

| Row | Verdict | Evidence |
|---|---|---|
| G1a reused link, /login (fresh context) | PASS | [X] /login?error=missing_code: "This log-in link has expired or was already used. Request a new one below." Form present. |
| G1b reused link, /account/sign-in (fresh context) | PASS | [X] same copy; next=/account/registrations kept; "Sign up" keeps next. |
| G1c reused link clicked again while still signed in, both doors | PASS with NIT | [X] door shows the "expired or already used" log-in form; session intact (/dashboard, /account/complete reachable). F1. |
| G1d unused link first opened in another browser, both doors | PASS | [X] ?error=exchange_failed: "couldn't be completed ... different browser or app ... open it in the same browser." Link then dead in original browser, plain "already used" copy. |
| G1e expired link (token aged 25 h by SQL: simulated), both doors | PASS | [X] same "expired or already used" copy. |
| G1f recovery from error page, both doors | PASS | [X] new request clears error, "Check your inbox", new link signs in; app Sign out works. |
| G2a guest register on New York | PASS (known) | [X] "You're registered. We couldn't send email; show this screen to staff." DB user_id NULL, source self_registration. Screen shows no code (known). F2 NIT. |
| G2b success "Sign up" to /account/sign-up?next=/account/claim | PASS | [X] "Use the same email you just registered with..." Link lands /account/complete?next=/account/claim. user_id still NULL (before and after sign-in, after wizard steps 1-3). |
| G2c claim | PASS | [X] before: user_id NULL. Press "Link past registrations": "Linked 1 past registration to your account." after: user_id = auth.users.id. Shows in /account/registrations. |
| G2d wrong turn: claim again; left wizard at licence step, signed in again with next=/account/claim | PASS | [X] "No past guest registrations found under your email. Back to account." Re-sign-in lands /account/claim. Wizard Done button to next: [R] CompleteClient.tsx:309, not clicked. |
| G3a admin4 generates invite | PASS | [X] "Share this link (expires in 7 days)". DB invite_tokens organiser_member, unaccepted, expires 12-08. |
| G3b new user accepts | PASS | [X] signed-out card, "Log in to accept", door "Log in to accept your invite", link returns to invite, "Accept invite", "You're in! You've joined ZZ-R6 org as ...". DB staff organiser_member active, same org, full_name ''; invite accepted. "Go to dashboard" works. Team row name "—" (F5). Success page header "Log in" links back to the invite while signed in (F4). |
| G3c reuse same link, same member | PASS | [X] live "Accept invite" card first; press: "You're already on this team". DB unchanged. A fresh link pressed by a member stays unconsumed. |
| G3d reuse used link, other user | PASS refusal, MINOR | [X] signed out: live "Join your team" + "Log in to accept"; after full magic-link round trip and press: "This invite link has already been used. Ask your admin for a new one." No staff row written. F3. |
| G3e R14-4 /invite/garbage, signed out and in | PASS | [X] "This invite can't be used ... isn't valid", "Browse events" opens /events; header "Log in" goes to /account/sign-in, no header link to the invite. |
| G4a speaker tick before window | PASS | [X] "Not open yet ... Speaker ticks are locked outside the check-in window." button disabled; speaker_checkins no row. |
| G4b stale page, window moved to before, press | PASS gate, MINOR | [X] toast "Check-in has not opened yet..."; no row. Panel stays "Live ... Check-in is open.", button enabled (F6). |
| G4c inside: tick, reload, untick, re-tick | PASS with NIT | [X] "1 / 1", "Checked in at 01 Dec 2026, 08:43"; row checked_in_at set, updated_by admin4. One more press: checked_in_at NULL, row kept, no confirm or message (F7). Re-tick sets new time. |
| G4d stale page, window moved to after, press untick | PASS gate, MINOR | [X] toast "Check-in is closed. This event has ended."; row unchanged. Same stale panel (F6). |
| G4e after window | PASS | [X] "Closed ... Speaker ticks are locked outside the check-in window." disabled; row unchanged. |
| G5a New York, public / edit / dashboard / list (browser London, LA, HK) | PASS | [X] public "Mon 7 Dec · 19:29–22:29 (America/New_York)", edit "07 Dec 2026, 19:29 → 07 Dec 2026, 22:29 (America/New_York)", lists "19:29 GMT-5". Match DB 12-08 00:29Z. Poster not run for NY. |
| G5b New York, Event Manager (details) | FAIL MINOR | [X] no zone anywhere; "now" marker uses browser zone; React #418 when browser is LA. F9. |
| G5c two days, public and details | FAIL MAJOR | [X] end date 10 Dec absent from both, in HK and LA browser. F8. |
| G5d two days, edit / poster / calendar.ics / check-in header | PASS | [X] both dates and zone; DTSTART 20261209T002906Z, DTEND 20261210T032906Z. |
| G5e edit page Save, untouched (only accreditation is editable once published) | NY FAIL MINOR | [X] event and occurrence times unchanged on both; accreditation DB unchanged. TWO "Accreditation saved."; NY error. F10. |
| G5f check in R6GAPB on two days, day 1 | PASS (simulated window) | [X] multi-day shift by own ZZ-guarded SQL (walk-window.sh would collapse to one day). "Marked ZZ R6 Gap Two attended"; registration_checkins 1 row, occurrence ordinal 1, manual, 00:45:42Z; registrations.status attended. Repeat: "Already attended at 01 Dec 2026, 08:45.", row unchanged. |
| G5g same code on day 2 | OBSERVED | [X] simulated: "Already attended at 01 Dec 2026, 08:45."; still 1 row. A two-day event has one "day" occurrence, so day-2 attendance cannot be recorded. [I] by data model; owner to confirm intent. Original dates restored. |
| G2e wizard step 4: reload, then Done with next=/account/claim | PASS | [X] (zz-r6-gaps-att) step 4 kept on reload; Done lands /account/claim. Supersedes the [R] note in G2d. |

## Findings

**F8 MAJOR. Multi-day event shows only its first date on the public page and Event Manager.**
Steps: open /events/e969a5c9-6071-48bf-9b75-bdca257ca96e (and /details). Public text: "Wed 9 Dec · 08:29–11:29 (Asia/Hong_Kong)". DB: start 2026-12-09 00:29Z, end 2026-12-10 03:29Z. Reads as a 3-hour event. Details: "09 Dec 2026, 08:29", "Runs for 27h 00m", "08:29 start ... 11:29 end". With window shifted to day 2 (simulated), public shows "Mon 30 Nov · 08:45–11:45" beside "Event in progress" on 1 Dec. [R] app/(public)/events/[id]/page.tsx:227-228 formatDate(start) + formatTimeRange(start,end) never prints the end date. Shots gaps-G5-two-public.png, gaps-G5-two-details.png.

**F9 MINOR. Event Manager has no timezone, and its "now" marker is in the browser zone.**
Browser America/Los_Angeles, NY event: "19:29 start / 16:45 now / 22:29 end" (event zone NY, browser LA; correct NY "now" is 19:45 the day before). HK event in LA browser: "08:29 start / 16:45 now / 11:29 end". No Asia/, America/ or GMT text on the page. One page error React #418 per load in LA, none in HK. [R] components/details/LiveScoreboard.tsx:48 formats without timeZone. Shot gaps-G5-ny-details-LA.png.

**F3 MINOR. Used invite looks live until after a full sign-in.**
Accept an invite, open the link signed out: "Join your team ... Log in to accept". Sign in by magic link as another new email, press "Accept invite": only now "This invite link has already been used. Ask your admin for a new one." No staff row written; recovery from /dashboard works ("Sign out and use another email"). Shot gaps-G3-used.png.

**F4 MINOR. Signed-in user on invite pages still sees header "Log in".**
After "You're in!" the header "Log in" goes to /login?next=/invite/<token> (back to the consumed invite). On "already on this team" and "already used" cards it goes to /account/sign-in (attendee door).

**F6 MINOR. Check-in page keeps "Live / Check-in is open." after the server refuses a speaker tick.**
Load page inside window, shift to before (or after), press the speaker button. Toast "Check-in has not opened yet..." / "Check-in is closed. This event has ended.", DB unchanged (gate holds), panel and enabled button unchanged until reload. Shots gaps-G4-stale-before.png, gaps-G4-stale-after.png.

**F10 MINOR. Accreditation Save asks for a choice the org cannot make.**
New York edit as admin4, press Save untouched: hours field is prefilled "3", body list offers "Not accredited" (page says org is not authorised): "Choose both an accrediting body and CPD hours, or clear both." DB: body and hours NULL before and after. On two days (hours empty) the same press says "Accreditation saved."

**NITs.**
- F1: reused magic link clicked while still signed in shows the log-in form with "expired or was already used"; no hint the session is alive.
- F2: guest success shows "We couldn't send email; show this screen to staff." then "Closer to the event we'll email your personal check-in pass."
- F5: invited staff row has full_name ''; Team shows name "—".
- F7: speaker "✓ Checked in" unticks on one press, no confirm or message; checked_in_at set NULL (row kept).

**Known, re-observed:** registered user still sees Register; "show this screen to staff" shows no code; "Live" before start; mixed date formats; raw role names on Team; signed-out invite names no organisation or role; each press makes another invite. Speaker window gate app-layer only (DEFERRED F1 r3; direct insert not retried).
**Fixed since r5, still fixed:** wizard keeps step 4 on reload; invalid invite refused at once.

## Not run
- Admin-role invite; time-expired (7 day) invite.
- Speaker tick by member or body admin; speaker tick at the exact window edges.
- Expired link is simulated (auth timestamps aged 25 h by SQL), not waited out.
- Phone widths (by brief).

## Fixture state left behind
zz-r6-gaps-invitee and -second are now organiser_member in ZZ-R6 org. New York: 1 claimed registration (zz-r6-gaps-guest). Gaps desk: window left "inside", speaker ticked. Two days: R6GAPB attended, dates restored. One unused invite from admin4. Own personas signed out (third: cookies cleared); own state files removed.
