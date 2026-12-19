# Eventar inventory: what an organiser must produce, against the running system

Run on 2026-12-19 from branch `rag-build` (commit `f713f5d3`) in a throwaway clone with its own local Supabase stack (project `inventory`), Next dev on port 3100 and the RAG API on port 8100. Requirement list: `requirements.md` (commit `71e770a6`, unchanged). Read only: no fixes. Seoul and the original stack were not touched. Uncommitted edits in the main checkout are not inventoried.

## Status words

| status | meaning |
|---|---|
| tested | An organiser or attendee can do it from the app, and a test fails when the step is broken |
| untested | Reachable from the app, but no test failed when broken, or the step was only run by hand here |
| unreachable | Code exists (API route, database function or table) but no app screen leads to it |
| missing | No code produces it |

## 1. Requirement status

### 1.1 HKCP application form

The DOCX is produced only by the RAG API (`POST /events/{id}/application-snapshots`, then `GET /application-snapshots/{id}/docx`). No app screen calls it, so no form field is reachable from the app. "Filled" below means the value appeared in the generated file for Organisation A.

| id | status | evidence |
|---|---|---|
| F-A01 | unreachable | Filled from `events.title` |
| F-A02 | unreachable | Filled from `events.organized_by` (exactly one entry, else held for review) |
| F-A03, F-A04 | unreachable | Filled from `events.co_organiser`, `events.sponsor`. No app screen writes either column; set here by calling the database function `set_event_submission_details` directly |
| F-B11 to F-B14 | unreachable | Filled: date, start, end and hours from eligible `agenda_blocks` |
| F-B21 to F-B34 | unreachable | Same code path, up to 3 days. Not exercised (one-day meeting) |
| F-C01 | unreachable | Filled from `events.venue_name` + `venue_address` |
| F-C02 | unreachable | Filled from `events.delivery_mode`; no app screen writes it |
| F-D11, F-D12 | unreachable | Filled from `agenda_blocks.topics` speaker name, credential, affiliation |
| F-D21 to F-D62 | unreachable | Same code path, up to 6 speakers. Not exercised |
| F-E01 | unreachable | Filled from `events.learning_objectives`; no app screen writes it |
| F-F01 to F-F05 | unreachable | Name, telephone, fax, email filled from `events.contact_*`; no app screen writes them. Title (F-F01) was not seeded and was not exercised |
| F-G01 to F-G05 | missing | Declarations are left blank. No data is stored for them |
| F-H01 to F-H04 | missing | With an attachment listed, the checklist was identical to the blank form. Code fills H01 to H04 only when the answer is "no attachments" |
| F-I01 to F-I03 | unreachable | Filled from `events.submitter_*`; no app screen writes them |
| F-J01, F-J02 | missing | Signature and date are left blank. No data is stored for them |

### 1.2 Certificate, sign in sheet, event record

| id | status | evidence |
|---|---|---|
| CERT-1 | missing | No code generates a certificate. The only hits are marketing copy on the landing page |
| CERT-2 | missing | No template in the corpus or the repository |
| SHEET-1 | missing | No attendance sheet is generated. An attendance evidence CSV exists (name, email, method, time); it is a log, not a sheet to sign |
| SHEET-2 | tested | Name appears in the attendance evidence CSV (the name typed at registration). Blanking it failed a test |
| SHEET-3 | missing | No signature is captured anywhere |
| REC-1 | untested | College package CSV, read live from the attendee's profile. Only attendees with an account appear |
| REC-2 | tested | College package has "Licence Number", self-declared and unverified. No field is specific to MCHK |
| REC-3 | untested | In the attendance, registrants and participants CSVs. Not in the college package |
| REC-4 | missing | The phone number is stored (`users.phone`) and appears in no export |
| REC-5 | missing | The college package and the attendee record page name no organiser |
| REC-6 | untested | College package "Event Name"; attendee record page |
| REC-7, REC-8 | untested | College package "Event Starts", "Event Ends" |

REC-2 is "tested" because blanking the licence number failed a test. Section 6 lists every break.

### 1.3 Attendance and completion rules

| id | status | evidence |
|---|---|---|
| AR-1 | untested | Credit is the CPD hours the organiser types at event creation, given whole to each attendee. The 8-hour daily cap is applied only in the DOCX path (API only). No 35-point per meeting limit found |
| AR-2 | untested | Check-in by QR, manual entry or venue self check-in writes `participation_evidence`; export is reachable |
| AR-3 | missing | Speaker name, credential and affiliation are stored. No CV field |
| AR-4 | missing | Chairman and presenter roles exist; no limit of 2 points per presentation or session was found |
| AR-5 | untested | A 30-day advisory is shown (`PriorApprovalAdvisory`). Nothing is blocked |
| AR-6 | missing | No field for how participation is ascertained online |
| AR-7 | missing | No attendance sheet |
| AR-8 | untested | Accounts use an emailed link. Guests register and are checked in without identity verification |
| AR-9 | missing | Only a single check-in. No duration or participation measure |
| AR-10 | missing | No online session support |
| AR-11 | missing | No minimum duration or participation setting |
| AR-12 | unreachable | `confirm_credit_entry` marks an entry `body_confirmed`. It works for platform staff by direct database call only |

### 1.4 Product rules

| id | status | evidence |
|---|---|---|
| PR-1 | missing | Approval (body authorisation) and completion (`registrations.status`, credit ledger) are separate. There is no acceptance or rejection state for a record sent to a receiving institution |
| PR-2 | untested | `registrations.profile_snapshot` and application snapshots did not change after a profile change. The college export reads the profile live and showed the new name. Nothing in the app reads `profile_snapshot` |
| PR-3 | missing | Verification is per licence (`declared` status) and per attendance entry (strength), not per attribute |
| PR-4 | missing | `consent_records` has no event column; consent is per account for terms and privacy only |
| PR-5 | untested | Writes were refused everywhere. Published events expose contact and submitter columns to anyone (section 4) |

## 2. Field lineage

| output | field | source and transformation |
|---|---|---|
| HKCP DOCX | activity title | `events.title` |
| | organiser | `events.organized_by[0].name` |
| | co-organiser, sponsor | `events.co_organiser`, `events.sponsor` |
| | day n date, start, end | `agenda_blocks.start_time`, `end_time` in `events.timezone`, eligible blocks only |
| | day n hours | eligible minutes / 60, capped at 8, truncated to two decimals |
| | venue | `venue_name` + ", " + `venue_address` |
| | mode tick | `events.delivery_mode` mapped to the option |
| | speaker n name, qualifications | `agenda_blocks.topics[].speaker_name`; credential + affiliation. Blank when a block has 2 or more speakers |
| | objectives | `events.learning_objectives` |
| | contact name, tel, fax, email, title | `events.contact_*` |
| | submitter name, post, organisation | `events.submitter_*` |
| | declarations, checklist, signature, date | missing |
| Attendance evidence CSV | name, email, code | `registrations.full_name`, `email`, `registration_code` (live) |
| | type, method, source, strength, time, occurrence, chain | `participation_evidence` |
| College package CSV | name, salutation | attendee's profile, live |
| | specialty, position, workplace, profession | `professional_profiles`, live |
| | licence number, status | `practitioner_licences`, live |
| | body | `accrediting_bodies` |
| | points, hours, category, attestation | `credit_ledger` |
| | event name, start, end | `events` |
| | organiser, email, phone | missing |
| Event evidence CSV/JSON | licence, entry, chain fields | `credit_ledger`, `practitioner_licences`, `rule_version_hash` |
| Registrants CSV | name, email, registered at; event header | `registrations`, `events` |
| Participants CSV | email, name, events, attended, last registration | aggregate of `registrations` for the organisation |
| Attendee record page | event title and credit | `events`, `credit_ledger` |
| Certificate | all | missing |
| Sign in sheet | all | missing |

### Markers found where they should not be

| place | what | note |
|---|---|---|
| Next dev server log | names, emails, licence numbers, biography, department, contact email | The dev server prints server action arguments. Production behaviour not determined |
| RAG API log | staff email inside request URLs | `httpx` INFO lines |
| Local API gateway log (Kong) | staff and attendee emails, speaker names in query strings | Hosted log content not determined |
| Local auth log | account emails | |
| Local database log | body reference in a failed statement | Caused by a rejected insert in the test setup; Postgres logs failing rows |
| `rate_limits.key` | registrant IP addresses | No purge job |
| Organisation A outputs | no Organisation B marker in any staff page or export | The public event listing shows both organisations, which is its purpose |
| File store and storage bucket | no marker; 0 storage objects | |

## 3. Scenarios

| scenario | rule tested | expected | observed | status |
|---|---|---|---|---|
| Name changed after the event | PR-2 | Issued records keep the old name | Snapshot and registration name unchanged. College export showed the **new** name. Staff edit of a registration name changes later attendance exports; an audit event records the edit | untested |
| Consent withdrawn | PR-4 | Recorded per event; use stops | Only account consents exist. `withdraw_consent` recorded the time (no app screen calls it). Exports still listed the attendee. The record page redirected to account completion. A later check-in stored evidence and held credit | unreachable |
| Late arrival (10 minutes before the end) | AR-9, AR-11 | No rule in the documents for in person | Full 2.00 hours credited. A second scan is refused. No check-out exists. Check-in after the event ended was refused | missing |
| Accreditation withdrawn | PR-1 | Withdrawal recorded and shown on issued credit | Removing accreditation was refused ("Credits have already been issued... Raise a correction instead"). Revoking the body authorisation (database only) left the ledger and college export unchanged, and a new application snapshot was still generated | missing |
| Record rejected by the receiving institution | PR-1 | A rejected state is stored | No reject state or column. Confirm exists; no reject. Inserting a credit dispute was refused for organiser, attendee and platform staff | missing |
| Correction after credit was issued (no certificate exists) | PR-2 | Old artefact unchanged, difference visible | Submission detail correction was accepted; drift named the changed fields; the old snapshot regenerated byte-identical; overwriting it was refused (403). Hours change was refused with "Raise a correction", and no app screen or callable function raises one | unreachable |

## 4. Tenant isolation

Actor: Organisation A's `organiser_admin` token. Target: Organisation B's rows and ids. After both probes, B's rows were byte-identical.

| surface | read | write |
|---|---|---|
| `events` (published) | B's row is returned, including `contact_name`, `contact_tel`, `contact_email`, `submitter_name`, `submitter_post`, `attachments`. **Also returned to an anonymous caller.** Expected: no contact data | refused (42501) |
| `agenda_blocks` (published) | 2 B rows | update 0 rows, delete 0 rows, insert refused by a draft-only trigger (row-level policy not isolated by this probe) |
| `event_occurrences`, `event_accreditation_groups`, `event_accreditations`, `event_accreditation_occurrences` (published) | B rows returned | refused (42501) |
| `registrations`, `registration_checkins`, `participation_evidence`, `event_application_snapshots`, `credit_ledger`, `audit_events`, `consent_records`, `practitioner_licences`, `professional_profiles`, `users`, `staff`, `organisations`, `organisers`, `organisation_body_authorisations`, `speaker_checkins`, `survey_responses` | 0 B rows | refused or 0 rows |
| `email_log`, `rate_limits` | 403 | refused |
| Other tables (RAG, pack, catalogue) | 0 B rows | no B row exists to test |
| Database functions with B ids | no B data returned | every one refused, or acted in A's own organisation (`create_event_with_blocks` overwrote B's organisation id with A's) |
| Staff pages `/events/B/{details,edit,registrations,analytics,checkin}` | 404 or redirect | n/a |
| Public pages for B: event, poster, calendar, `/survey?code=`, `/checkin/confirm?code=` | show B's published details, by design or by possession of the code | n/a |
| 31 server actions with B ids | refused; participant and team lists held A only | refused |
| RAG API: generate, DOCX, drift, documents, job | 403 or 404 | 403 |

Not covered: the roles `organiser_member`, `body_admin`, `auditor`. `provisionOrganisation` is imported by no page, so it has no callable action.

## 5. Attendance methods, mobile, personal data

| method | data collected | marker trail | retention | consent | verification state | status |
|---|---|---|---|---|---|---|
| Staff QR scan | registration code, staff id, time | `participation_evidence` (`qr_scan`), `registration_checkins`, `audit_events` | none set; no purge | none per event | `standard`, `staff_attestation` | untested |
| Manual / walk-in | name, email typed by staff | same tables (`manual_entry`); `email_log` | none set | none (walk-in has no consent step) | `standard`, `staff_attestation` | untested |
| Venue self check-in | registration code, IP for rate limiting | evidence `self_serve` | none set | account consent if any | `weak`, `live_checkin` | untested |
| BLE | none | none | n/a | n/a | allowed value `ble_proximity` in the table; no code writes it | missing |
| Location | none (the event's own latitude is venue data) | none | n/a | n/a | n/a | missing |

Mobile: the repository has no iOS or Android app, so there are no manifests, permissions or background modes. The web app sends `Permissions-Policy: camera=(self), microphone=(), geolocation=()`.

### Personal data map

| data | stored in | also copied to |
|---|---|---|
| Name | `users`, `registrations`, `registrations.profile_snapshot`, `speaker_checkins`, `agenda_blocks.topics` | CSV exports, staff pages, dev server log |
| Email | `auth.*`, `registrations`, `email_log`, `staff`, `organisers` | CSV exports, logs |
| Phone | `users.phone` | account page only |
| Professional profile, biography | `professional_profiles`, snapshot | college CSV, dev server log |
| Licence number | `practitioner_licences`, snapshot | college and evidence CSVs, dev server log |
| Organiser contact and submitter | `events` | DOCX, application snapshot, **public read** |
| IP address | `rate_limits` | |

### Against the six PDPO data protection principles

This is an engineering reading, not legal advice.

| principle | finding |
|---|---|
| 1 Purpose and manner of collection | The consent step says the terms and privacy policy are not published. Guests and walk-ins get no notice or consent |
| 2 Accuracy and retention | Users can correct profile fields. No purge job enforces any retention period (`docs/legal/README.md` says the same) |
| 3 Use | Consent withdrawal does not stop exports. Organiser contact data is publicly readable |
| 4 Security | Row-level security held for writes and attendee data. Personal data reaches logs |
| 5 Openness | No privacy or terms page exists in the app |
| 6 Access and correction | Account pages show and edit own data. `data_subject_requests` has no screen or route; erasure (`pseudonymise_user`) has no screen |

## 6. Test strength

Each step was broken once in the throwaway clone, then restored. TypeScript breaks ran the related tests (database tests included), then the unit suite if those passed. Database function breaks ran `pnpm test:rls`. Python breaks ran pytest. Baseline: 2725 unit, 830 database, 1013 Python passed.

39 breaks: **18 caught, 21 not caught**.

| built step | break | a test failed? |
|---|---|---|
| Create event | CPD hours replaced; only first block saved | yes, yes |
| Update event | blocks dropped | yes |
| Publish | role gate removed (app) | yes |
| Publish | organisation check removed (database) | **no** |
| Submission details | organisation check removed (database) | **no** |
| Registration | closed-window gate removed | yes |
| Registration | capacity gate removed (app) | **no** (a database trigger is a second layer, not broken here) |
| Registration | profile snapshot not stored | yes |
| Registration snapshot | licence left out (database) | **no** |
| Account | display name not refreshed | **no** |
| Profile | workplace not saved | **no** |
| Licence declaration | number altered | **no** |
| Consent | privacy consent not granted | yes |
| Consent withdrawal | nothing recorded (database) | yes |
| Staff check-in | method always `manual` | **no** |
| Walk-in | recorded as self-registration | **no** |
| Self check-in | client IP not passed | **no** |
| Speaker check-in | name altered | yes |
| Credit award | hours doubled (database) | **no** |
| Contact edit | new name ignored | yes |
| Survey | attended gate removed | **no** |
| Survey | one answer not stored | **no** |
| Invite email | organisation gate removed | yes |
| Attendance export | name blank | yes |
| College export | licence number blank | yes |
| Event evidence export | hours blank | **no** |
| Participants export | attended count wrong | **no** |
| Registrants export | closed gate removed | **no** |
| Event QR | published gate removed | **no** |
| Attendee record | event title blank | **no** |
| Calendar file | venue blank | **no** |
| Tenant guard | `canManageEvent` always true | yes |
| Application snapshot | venue address dropped | **no** |
| Application snapshot | organiser rule relaxed | yes |
| Application snapshot | hours difference not flagged | yes |
| DOCX fill | session hours off by one hour | yes |
| Drift | always reports none | yes |
| Snapshot regeneration | output hash check removed | **no** |

Not broken: the reminder and dispatch job, team invites, soft delete and cancel, the public event pages and the poster.

## 7. Host functions and loose ends

| surface | who can access |
|---|---|
| `/dashboard`, `/analytics`, `/participants` | any active staff of the organisation |
| `/events/{id}/{details,edit,registrations,checkin,analytics}` | staff of the event's organisation, or platform staff (`eventar_staff`) |
| `/settings`, `/settings/team` | staff; team management for `organiser_admin` and `eventar_staff` |
| `/api/cron/dispatch` | bearer `CRON_SECRET`; refuses if unset |
| `/api/security/csp-report` | anyone; writes to the server log |
| `/dev-preview-uiport/*` | anyone on a development server; returns 404 in a production build (not built here) |
| Analytics | in-app page only; no third-party analytics SDK found |
| Monitoring | none found (no error tracking SDK); console logs only |
| Admin console | none. Organisation provisioning and body authorisation have no screen |

**Mock, qwen3 and e5 indexes.** No runtime path uses them in a fresh database: there are no `retrieval_index_assignments` rows, and retrieval without one is lexical only. The mock index has status `active`, the others `draft`. They are used by tests, by `evaluation/pipelines.py`, and by `reproduce.sh` when `ALL_INDEXES` is set.

**`reproduce.sh` and private inputs.** It verifies all 95 manifest files against their hashes, then copies the whole `EVENTAR_PRIVATE_INPUTS` directory (`rsync`), so a file that is not in the manifest is copied unchecked. In two earlier traced runs, every private file opened was either in the manifest or a byte-identical store copy of one (5 files). Embedding and reranker weights come from the local model cache, not from `EVENTAR_PRIVATE_INPUTS`. The index build step was traced only for the default index.

**Trash check recorded in `REPORT.md`** (answer recorded: "No match"):

```
find ~/.Trash -type f -size +100k -exec shasum -a 256 {} + | grep ^369da640
```

## 8. Could not determine

- What a production build logs, and what hosted Supabase or Vercel logs keep.
- Whether the Seoul database matches these migrations (not touched, by rule).
- Whether uncommitted edits in the main checkout change any result.
- The field list of a real certificate and a real sign in sheet.
- Any mobile or BLE work outside this repository.
- Behaviour of `next build` / production mode, including the dev preview 404.
- Isolation for the three other staff roles, and the insert policy on `agenda_blocks` for a draft event.
- Day 2, day 3, speaker 2 to 6 and contact title on the form (not seeded).

## Setup notes (clean room only)

- Organisations, admin staff and body authorisations were inserted by SQL: no screen creates them.
- Event times were moved by SQL to open registration, check in and close the event.
- Two database tests failed before any change, for lack of authorisation rows that migrations and seed do not create. After adding three rows both passed.
