# REVIEW-BATCH: developer review, Round 13

Code read only. No tests, build, DB, browser run.

## Findings

No BLOCKER or MAJOR found. Counts: BLOCKER 0, MAJOR 0, MINOR 2, NIT 4.

### 1. MINOR (fix 1): a cancelled event still promises future passes
- Where: `app/events/[id]/details/page.tsx:516-517`, `components/details/PassDeliveryPanel.tsx:100-104,127`.
- Scenario: lifecycle `cancelled` gives `windowOpen=false` and `ended=true`. Registrants with no log row (or retrying) are not flagged. The panel says "Nothing needs attention yet — passes go out when check-in opens." That is false for a cancelled event. The known item covers only a completed event with retrying sends.
- Reach: I found no app or migration code that sets an event to `cancelled` (grep of `app`, `lib`, `supabase/migrations`), so it needs a direct DB write today. Tests at `PassDeliveryPanel.test.tsx:109,119` pass `windowOpen` together with `ended`, so they never take this path.
- Verified: read from source.
- Fix: in the empty branch, when `ended`, show past-tense text or the count only (this also closes the known retrying case). Add a test with `ended` and `windowOpen={false}`.

### 2. MINOR (fix 5): a valid link over 500 characters gets the wrong message
- Where: `app/events/new/schema.ts:38,44,49`, `components/event-form/PartnersSection.tsx` (`badLink`, the field line, `partnerLinkProblem`).
- Scenario: an organiser pastes a long tracking URL that starts with `https://`. `partnerLinkOk` fails on `.max(500)`. The banner and field line say "Enter a full web address that starts with https:// or http://." The address already does, so the organiser cannot tell what to change.
- Verified: read from source.
- Fix: put `maxLength={500}` on the URL input, or give `.max(500)` its own message and show the schema's message.

### 3. NIT (fix 5): a second Save with the same bad link gives no new feedback
- Where: `app/events/new/NewEventForm.tsx:338-343,374,435-440`.
- Scenario: `onSubmit` calls `setErr(null)` then `setErr(sameText)` in one batch. State does not change, so the focus and shake effect does not run. The refusal also skips `invalid()`, so the page does not scroll to the marked field in section 2.
- Verified: inference from source (React batching); not run.
- Fix: route it through `invalid('basics', basicsRef, linkProblem)`.

### 4. NIT (fix 2, older behaviour): a fast remount can reuse a leaving channel
- Where: `app/events/[id]/checkin/RosterClient.tsx:152,186`; realtime-js 2.105.4 `RealtimeClient.ts:386-394,469-481`, `RealtimeChannel.ts` `on` / `subscribe`.
- Scenario: the desk unmounts and remounts for the same event before the server acknowledges the leave. `client.channel(topic)` returns the old channel. `.on()` throws only when joined or joining, and `subscribe()` joins only when closed. The leave then removes the channel, so live updates stop with no warning until reload. The older synchronous code had the same window. StrictMode double effects are now safe, because the first run never creates a channel.
- Other cases checked: unmount before auth resolves (`closed` guard), `eventId` change (new topic), token refresh (supabase-js pushes the token to joined channels; the effect's `setAuth()` returns to callback mode). No defect.
- Verified: inference from installed source; not run.
- Fix: add a per-run suffix to the topic.

### 5. NIT (fix 6, sibling actions): some Server Actions still send an unchecked id to a uuid column
- Where: `app/events/[id]/edit/actions.ts:23,53,96`, `details/actions.ts:19`, `details/emailActions.ts:24`, `details/exportAttendanceActions.ts:12`, `details/exportCollegeActions.ts:60`, `details/exportEvidenceActions.ts:123`.
- Scenario: only a hand-built action call reaches these with a non-uuid, because the pages now refuse first. Authorisation is unchanged. The result is a database error instead of "not found".
- Pages and the `calendar.ics` route handler all have the guard. The public `generateMetadata` query is unguarded but swallows the error on purpose.
- Verified: grep for id validation; each error path not traced.
- Fix: none needed for this round.

### 6. NIT (fix 3): the new comment's promise stops once a licence is declared
- Where: `app/account/complete/page.tsx:22-24,80`.
- Scenario: the user declares a licence at step 4, then reloads before adding a photo. The page now redirects. The comment says the photo can be added nowhere else. This is not a regression: before the fix the redirect came earlier.
- Verified: read from source; the "nowhere else" claim was not checked.
- Fix: none, or reword the comment.

## Checked, no finding
- Redirect loops: callers redirect to the wizard only when `!complete`; the wizard redirects only when `complete && licence`.
- Invite: `create_invite_token` (`20260911000000_invite_tokens.sql:73-74`) yields exactly 32 base64url characters, matching the regex. Server and client initial state derive from the same route param.
- Partner validation: client and server use one schema; unnamed rows are skipped by both `badLink` and `serializePartners`.
- Tests read (roster feed, non-uuid pages): both would fail without the fix. The roster mock does not assert `removeChannel` after a join. Other new tests were not all read.
