# REVIEW-FINAL organiser-build r6

Persona: zz-r6-admin@example.test. Local prod build :3100, 1280x800.

| Row | Verdict | Evidence |
|---|---|---|
| O1 | PASS [X] | `/login` "Organiser log in", one submit, "Check your inbox (...) for a log-in link." Mailed link lands `/dashboard`, heading "Events", sidebar email + "Organiser Admin" (raw role: known), "New event" is main action. |
| O2 | PASS [X] | `/events/new`, venue picked from search list, 12 Dec 09:00-12:00. Wrong turn (no name): "Still needed to continue: event name.", URL unchanged, org events 14 before/14 after; name field not marked (known). With name: Save draft lands `/events/9da50153-aa5e-44e4-9177-b33abeb3745a/edit`, "Draft saved. Review and publish when you are ready.". DB: status draft, published_at null, Asia/Hong_Kong, 01:00Z to 04:00Z, created_by admin. Drafts findability in O5. |
| O3 | PASS [X] | Keynote, Lecture, Workshop added and filled by clicks/typing, Save changes: "Saved.", 3 rows a95f7f29 / 3bf636a3 / 8ae2b093 with hosts, topics, speakers. Reload shows all 3. Rename block 2 + save: only that title changed. Remove Workshop (instant, no confirm; DB still 3 until Save), Save: 2 rows. Title, venue, description, times unchanged. Six buttons all named "Remove" (known). |
| S6 | PASS [X] | Same 3 ids after rename save and a second no-change save on the same page (no duplicates); a95f7f29 / 3bf636a3 same after removal save. |
| S5 | PASS [X] | Three refusals: Panel 12:30-1:00 PM on 09:00-12:00 event ("ZZ late panel" (12:30 PM to 01:00 PM) must sit inside the event's time window, 09:00 AM to 12:00 PM.); Panel 08:00-09:00 (before start, same sentence form); event end shrunk to 10:30 around the Lecture. Inline "This block runs outside the event's start/end window.", focus moves to the banner, typed values kept. DB after each: event times, updated_at and both block rows unchanged. |
| R14-2 | PASS [X] | Draft edit page, both "Hosted by" and "Organised by": too long link: "... 1 link: use a web address of 500 characters or fewer."; link without name: "... add a name for this link, or clear the link."; non-URL: "... enter a full web address ...". Each time focus on that URL input (aria-invalid, described by the message, in view); message and mark clear on editing URL or name, and on removing the row. DB: md5 of whole event row, hosted_by, organized_by, updated_at unchanged after all six refusals. |
| O4 | PASS [X] | Unsaved partner then Publish: no dialog, "You have changes that are not saved. Save them first, then publish.", DB draft. Save: button reads "Saving…", "Saved." after 2.6 s. Dialog "Publish this event?" lists page live, registration opens now, check-in 08:00, "Details cannot be edited after publishing yet". "Keep editing" and Escape: DB draft, focus back on Publish. Confirm: DB published, published_at 2026-12-01 00:38:43Z; lands `/details` "Published. Your registration page is live." + "What to do next" (Copy link, Open registrations, check-in time). |
| O5 | PASS [X] | Tabs Active 11 / Drafts 1 / Cancelled 0 match SQL for ZZ-R6 org (3 ended excluded; History `/analytics` lists "3 completed events"). Drafts shows admin draft (`?tab=drafts`, deep link holds). Search "organiser-build" returns only that card, its public page shows host, agenda; no-match: "Nothing in Active matches this search."; "No cancelled events." Published edit page: "Details are locked after publishing. ... cancel it from Events.", no Save changes. Events nav returns to `/dashboard`. App Sign out lands `/login`; `/dashboard` then `/login?next=%2Fdashboard`. |

## Findings

No BLOCKER or MAJOR.

- **F1 MINOR [X]** Over-length text gives a raw schema error. Steps: `/events/cef71ba6-dca6-427b-bbd5-a8925240a768/edit`, put 81 characters in "Hosted by 1 name" (or 201 in "Event name*", 81 in "Topic tag"), press "Save changes". Page text, exact: `hosted_by.0.name: Too big: expected string to have <=80 characters`; `title: Too big: expected string to have <=200 characters`; `topic: Too big: expected string to have <=80 characters`. No field gets `aria-invalid`, focus goes to the banner, not the field; no input has a length limit. DB: md5 of the event row unchanged all three times, so no data change. Source [R]: `zodErrors` joins `path: message` in `app/events/[id]/edit/updateAction.ts:34` and `app/events/new/actions.ts:24` (create path not walked). Partner link errors are plain (R14-2); other length limits are not. Shot: `shots/organiser-build-R14-2-longname.png`.
- **F2 NIT [X]** `/events/new`: after "Still needed to continue: event name.", typing the name does not clear the message; it stays until the next press of Save draft.

### Known, re-observed [X]
- Missing required field on `/events/new` not marked (0 `aria-invalid`; org events 14 before, 14 after).
- Venue search input has no label (placeholder only).
- Six buttons named "Remove" with 3 agenda blocks; block Remove acts at once (nothing written until Save).
- Mixed date formats: "12 Dec 2026, 09:00 ... (Asia/Hong_Kong)" on edit, "Sat 12 Dec · 09:00–12:00" public, "09:00 GMT+8" on Events, "09:00 AM" in agenda errors.
- r5 organiser F3: searching a draft's name on Active says "Nothing in Active matches this search." with no pointer to Drafts.

### Fixed since r5
- Partner link error is plain: holds [X].

## Not run
- Organiser browser in a timezone other than the venue's.
- Multi-day events.
- Direct "Publish event" from `/events/new` (own event was saved as draft, then published from edit).
- R14-2 on the create page (row names the edit page); over-length errors on create, description, agenda fields.
- Phone and mid widths (brief: desktop only).

Left in place: event `9da50153-aa5e-44e4-9177-b33abeb3745a` "ZZ-R6 organiser-build event" (published, Hosted by "ZZ Host", 2 agenda blocks). "ZZ-R6 admin draft" unchanged. `member draft` and `draft two` showed as published during this walk (not touched by this lens).
