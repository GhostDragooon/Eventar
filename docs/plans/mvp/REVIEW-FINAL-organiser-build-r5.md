# REVIEW-FINAL organiser-build r5

| Row | Verdict | Evidence |
|---|---|---|
| O1 | PASS | [X] /login "Organiser log in", one submit, "Check your inbox (...) for a log-in link." Mailed link lands /dashboard, tab "Events · Eventar", sidebar shows email + "Organiser Admin". "New event" is the main action. |
| O2 | PASS | [X] Venue picked from search list (HKCEC), Dec 10 09:00-12:00. Wrong turn (no name): "Still needed to continue: event name.", URL unchanged, events 7 before/7 after (field itself not marked: known). With name: lands /events/d7742de4-.../edit, "Draft saved. Review and publish when you are ready.", DB draft, published_at null, tz Asia/Hong_Kong, 01:00Z-04:00Z. Drafts-tab findability checked in O5. |
| O3 | PASS | [X] Keynote, Lecture, Workshop added and filled in UI, Save changes: "Saved.", 3 rows 9c029b88, f7736240, cdd30b4f. Reload shows all 3. Rename block 2, save: title changed. Remove Workshop (no confirm), save: 2 rows, reload shows 2. |
| S6 | PASS [X] | Ids 9c029b88/f7736240/cdd30b4f identical after rename save; 9c029b88/f7736240 identical after removal save. |
| S5 | PASS [X] | Panel 12:30-01:00 PM on event ending 12:00 PM: inline "This block runs outside the event’s start/end window."; Save changes shows "“ZZ Late panel” (12:30 PM to 01:00 PM) must sit inside the event’s time window, 09:00 AM to 12:00 PM." focus moves to it. DB: 3 rows unchanged, events.updated_at unchanged. |
| O4 | PASS | [X] Wrong turn: unsaved name edit then Publish: no dialog, "You have changes that are not saved. Save them first, then publish.", DB draft. Dialog "Publish this event?" lists effects + "Details cannot be edited after publishing yet"; "Keep editing" left DB draft. Confirm: status published, published_at 2026-11-30 12:08:17Z, lands /details "Published. Your registration page is live." + "What to do next" (Copy link, Open registrations, check-in time). Signed-out context: /events/<id> HTTP 200 with title, agenda, Register form. |
| O5 | PASS | [X] Tabs Active 5 / Drafts 2 / Cancelled 0 match SQL for ZZ-R5 org (ended event excluded; History lists "1 completed event", ZZ-R5 ended). Search "walk event" returns only that card; no-match: "Nothing in Active matches this search."; Cancelled: "No cancelled events." |
| O2 draft findable (follow-up) | PASS [X] | Second draft "ZZ-R5 walk draft two" (2716057a): DB draft; Back to Events, Drafts 3, search "walk draft" shows it with Details / Edit. |
| 375x740 /dashboard, draft edit, published edit | PASS with NIT | [X] innerWidth 375, scrollWidth 375 = clientWidth 375 on all three; no element past right edge, no sideways scroller. "Back to Events" returns to /dashboard. Targets under 44px: see F4. |
| Published edit page + Sign out | PASS [X] | "Details are locked after publishing. You can still change accreditation above and the registration close date on Event Manager. To stop this event, cancel it from Events." Sign out lands /login; /dashboard then gives /login?next=%2Fdashboard. |

## Findings

No BLOCKER or MAJOR.

- **F1 MINOR [X]** `/events/new`: venue search input is not tied to its "Venue*" label. `input[role=combobox]` has no label, aria-label or aria-labelledby; accessibility snapshot reads `combobox "Search a venue, building, or address…"` (placeholder only). DB: n/a.
- **F2 MINOR [X]** Draft edit page, 3 agenda blocks: 6 buttons all named exactly "Remove" (3 blocks, 3 topics), no aria-label. Block Remove acts at once with no confirm; nothing is written until "Save changes" (DB read: 3 rows until Save, 2 after).
- **F3 NIT [X]** `/dashboard`, Active tab, search "admin draft": "Nothing in Active matches this search." The event exists under Drafts (SQL: ZZ-R5 admin draft, draft); no pointer to the other tab.
- **F4 NIT [X]** 375px heights: dashboard event title links 30px, "History" text link 18px; published edit page "View public page", "View details", "View analytics", "View poster" 18px, "Open check-in" 34px. (Heights measured on the link box only; larger hit areas via pseudo-elements not checked.)
- **Known, re-observed [X]** Missing required field on `/events/new` not marked: "Still needed to continue: event name." shown, no `aria-invalid` on the name input. DB: org events 7 before, 7 after.

## Not run
- Organiser browser in a timezone other than the venue's. Form copy says "Times are in your local timezone" next to "Timezone follows the venue"; this machine is GMT+8, so not exercised.
- S5 variants: block starting before the event, and shrinking the event window around existing blocks (only end-after-window walked).
- Agenda block 1 and 2 removal; multi-day events.
- Fixtures left for the orchestrator: events d7742de4-5dda-4656-929e-87d872cb18ac (published, "ZZ-R5 walk event") and 2716057a-9248-487c-bb18-164201a303c6 (draft, "ZZ-R5 walk draft two").
