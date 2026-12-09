# CRM and omnichannel: exploration (planning only)

Date: 2026-11-30. **Revision 2** (review applied the same day). Status: exploration. Not a decision, not admitted to the block map, no code, no migrations.
Start condition: after the RAG engine (B9) has shipped. See section 2.
This document has no agent cards on purpose. Cards written now would be stale at kick-off. Write them then.

**Standalone.** This document asks nothing of the current build, the B9 work or any active plan. Nothing in it applies before the gates in section 2 open.

**Changed in revision 2:** sections 1, 3, 4.2, 4.4 (new), 5.1 to 5.3, 6 to 10, 11 (moved from 5.4), 12, 13 to 14 (new) and 15. Section 14 records the verdict on each review point.

## 1. Recommendation

1. Build the CRM as a thin layer inside Eventar's own Postgres. Postgres is the only system of record for contacts, permissions and messages.
2. Treat every messaging vendor as a pipe. Keep no contact list or consent state only at a vendor.
3. Add one new block, **B11 Relationships**. Extend **B5 Communications** to all channels. B10 stays reserved for Commercial.
4. Email first (Resend, already integrated). WhatsApp second (Meta Cloud API), utility messages only at first.
5. Each organiser sends from its own identity (email domain, WhatsApp number). Eventar's identity sends only service messages.
6. Borrow libraries, not platforms. Write custom code only for the domain core: controller isolation, purpose-gated permissions, suppressions, and send-time checks (section 13).

## 2. Entry gates (all before the first CRM card)

| # | Gate | Why |
|---|---|---|
| G-1 | B9 shipped | Ivan's ordering, 2026-11-30 |
| G-2 | Deployed, with live email for at least one real event | `RESEND_API_KEY` is unset and no scheduler target exists today |
| G-3 | One society agrees to share member data, with a signed data processing agreement | Vault GTM note: expansion is "Not now", gated by trust and a DPA |
| G-4 | Solicitor-reviewed direct marketing text, and a new privacy policy version | Privacy policy draft §12 says no direct marketing today |
| G-5 | Decisions Log entry and block admission for B11 | `BLOCK-ARCHITECTURE.md` guardrail |

## 3. What exists today

| Area | Today | Gap for a CRM |
|---|---|---|
| Contact list | `/participants`: one row per email and name for the organisation, search, CSV export. Database function `get_org_participants`, `service_role` only | **C1 starts here.** No stable contact, no history view, no roster. Export checks `requireStaff()` only, no role |
| UI parts | `ParticipantsClient`, `ManagementTable`, `Pagination`, `MultiSelectCombobox` | Reuse before adding a table library |
| Sending | `lib/email/eventEmails.ts`, Resend facade, templates in `emails/` on `@react-email/components` | Email only, three purposes. That package is deprecated on npm |
| Send ledger | `email_log`, row first, unique per event, registration and purpose | Provider message id is discarded. No delivery webhooks. A `queued` row is terminal |
| People | `registrations` (`event_id`, `email`, nullable `user_id`) | No per-organisation contact across events |
| Membership | `society_memberships` | Self-declared profile data, readable by the person and the platform operator only. Not an organisation's roster |
| Consent | `consent_records`, type `marketing` exists | Keyed on user only. No organisation, channel or address |
| Read access | Q43: organisation staff have no session read of `users`, `consent_records`, profiles | A CRM view must use column-limited `service_role` functions after `requireStaff()` |
| Scheduler | `/api/cron/dispatch` behind a shared secret | Sequential sends, no batch claim |

## 4. Structure

```mermaid
flowchart TB
  subgraph Surfaces
    SO[S-Organiser: contacts, campaigns]
    SP[S-Public: preference and unsubscribe page]
    SI[S-Integration: provider webhooks]
  end
  subgraph Domain
    B11[B11 Relationships: contacts, identities, roster, segments, campaigns, notes]
    B5[B5 Communications: senders, templates, permissions, messages, adapters]
    B1[B1 Events and Attendance]
    B9[B9 Source Evidence]
  end
  K[Kernel K1 identity, K2 audit, K3 security]
  SO --> B11
  SO --> B5
  SP --> B5
  SI --> B5
  B11 -- reads --> B1
  B11 -- requests sends --> B5
  B5 -. draft assist, later .-> B9
  B11 --> K
  B5 --> K
```

Rules that carry over unchanged: one owner per table, cross-block writes only through definer functions, only B5 sends, `organisation_id` plus RLS plus the grant matrix with `42501` tests, audit insert last.

### 4.1 The controller boundary

- The organiser is the data user for its contacts. Eventar is its processor.
- Contacts are private to one organisation. The same person in two organisations is two contact rows. No cross-organisation contact graph.
- A contact is built from the organisation's own registrations and its own imports. It never reads the global profile.
- `registrations.user_id` may link a contact to an account server-side. That link must not reveal profile data, licences or credits. Q42: an organisation can manufacture a registration link.
- No screen or API says whether an email address has an Eventar account.

### 4.2 Data model (outline)

Every table carries `organisation_id`, except `platform_suppressions`.

| Block | Table | Purpose | Notes |
|---|---|---|---|
| B11 | `contacts` | One person as one organisation knows them | Pseudonymisable |
| B11 | `contact_identities` | Endpoints of a contact: email, E.164 phone, WhatsApp user id | Many contacts may share one endpoint. Flag it `shared` |
| B11 | `contact_registrations` | Contact to B1 registration | B11 owns the link. No new column on B1 |
| B11 | `memberships` | Member number, grade, status, validity | From roster import. No payment processing |
| B11 | `contact_merges` | Merge and unmerge record | Merges are reversible |
| B11 | `tags`, `contact_tags`, `notes` | Manual organisation | |
| B11 | `segments` | Stored typed filter | Evaluated at send time, not a stored member list |
| B11 | `campaigns` | Content, segment, purpose, approver | Frozen at approval |
| B5 | `sender_identities` | Domain or WhatsApp number per organisation | Verification state. Secrets stay outside the database |
| B5 | `message_templates` | Versioned per channel | WhatsApp rows hold provider approval state and category |
| B5 | `channel_permissions` | Append-only grant and withdrawal | **Keyed on the endpoint**, section 4.4 |
| B5 | `suppressions` | Never send, per organisation | Keyed on the endpoint |
| B5 | `platform_suppressions` | Hard bounces, all organisations (D10) | `service_role` only. Organisers see only "undeliverable" |
| B5 | `outbound_messages` | **The single send ledger** | Unique idempotency key, lease, endpoint hash, provider message id |
| B5 | `message_events` | Delivered, bounced, complained, read, failed | Append-only |
| B5 | `webhook_receipts` | Verified inbound call | Deduplicated, section 5.2 |

The contact timeline is a `security_invoker` view over registrations, attendance and messages. Add a stored table only if the view is measured slow.

Audit chain: write `audit_events` for permission changes, merges, imports, exports and campaign approval. Do not write one per message. The chain's advisory lock would serialise all sending.

### 4.3 Purpose classes

| Class | Examples | Permission needed |
|---|---|---|
| Service | Confirmation, reminder with QR pass, post-event survey (privacy policy draft calls these not marketing) | None beyond registration. Hard-bounce suppression still applies |
| Relationship | Membership renewal notice | Solicitor decides the class per message type |
| Marketing | Invitation of past attendees to a new event | Explicit consent per organisation, channel and endpoint |

The purpose is a column on the template and is copied to the message row. A staff member cannot change it at send time.

### 4.4 Permissions and suppressions belong to the endpoint

A secretary's address can serve several doctors. An opt-out from that address must cover all of them. So neither table keys on a contact or identity row.

- Permission key: `organisation_id`, `channel`, `endpoint_hash`, `purpose`. The newest row wins. `contact_id` is stored as provenance only.
- Suppression key: `organisation_id`, `channel`, `endpoint_hash`, with a `scope`.
- `purpose` and `scope` are required. Without them a marketing unsubscribe would also block the QR pass.
- `endpoint_hash` is HMAC-SHA-256 of the normalised endpoint, with a server-held key and a key version. A plain hash of an email address can be guessed. The hash survives erasure.
- Normalisation: email is trimmed and lower-cased, with dots and `+` parts kept. Phone is E.164. A WhatsApp user id is stored as received.

| Trigger | Blocks | Reach |
|---|---|---|
| Marketing unsubscribe or STOP | Marketing, and relationship if the solicitor says so | That organisation |
| Spam complaint | Marketing. Staff are told | That organisation |
| Hard bounce | Everything on that endpoint | All organisations, through `platform_suppressions` |
| Erasure request | Marketing, kept as a hash | That organisation |

A marketing grant on a `shared` endpoint is blocked by default. A solicitor decides whether one person may consent for a shared address.

## 5. Data flows

### 5.1 Outbound

```mermaid
flowchart LR
  A[Campaign approved] --> B[Expand segment into message rows, status pending]
  B --> C[Dispatcher claims a batch in one DB function]
  C --> D{Permission, suppression, quiet hours, rate cap}
  D -- no --> E[Row blocked, reason stored]
  D -- yes --> F[Channel adapter calls provider]
  F --> G[Store provider message id, status sent]
  F --> H[Error: failed, retry with limit]
  F --> I[Timeout: unknown, reconcile]
```

- Insert the row first, send second (Hard Rule 2).
- Check permission inside the claim function, at send time. A withdrawal after approval must stop the send.
- For WhatsApp, block if any known endpoint of the recipient (phone or user id) is withdrawn or suppressed.
- Idempotency key scope: organisation, campaign, endpoint, channel. One shared address gets one campaign message.
- Claim with `for update skip locked` and a lease that expires. This removes the terminal `queued` state.
- An `unknown` result is retried only where the provider honours an idempotency key. Otherwise a person decides.
- Report blocked, failed and unknown counts to the organiser (rule 12).
- Start with the existing cron endpoint plus the claim function. Add `pgmq` only when measured volume needs it. A queue still needs a consumer.

**Segments.** Version 1 is a typed filter (events, attendance, membership grade and status, tags), validated with Zod and run by one SQL function with fixed parameters. The dispatcher has no user session, so row-level security does not protect it. The function filters on an organisation id derived server-side, with a two-organisation negative test. A nested rule builder comes later (section 8.1). It compiles from an allowlist of fields and operators. Never pass client-built SQL to the database, and never build dynamic SQL from client text inside a definer function.

**One ledger.** `email_log` is retired into `outbound_messages`. Keeping both is rejected.

1. From the first C2 send, event emails also check `suppressions` and `platform_suppressions`. This closes the blind spot before the migration.
2. After the C2 exit tests pass, copy `email_log` rows with the same key (`event:purpose:registration`). Map `queued` rows to a terminal state, so none is sent late.
3. Move the dispatcher and the delivery screens. Keep `email_log` read-only for one release, then drop it.
4. Exit test: a dispatcher run straight after the copy sends nothing.

### 5.2 Inbound and delivery events

```mermaid
flowchart LR
  P[Provider] --> W[POST /api/webhooks/provider]
  W --> V{Signature valid on raw body}
  V -- no --> X[401]
  V -- yes --> R[Insert webhook receipt, duplicate ignored]
  R --> ACK[200]
  R --> N[Process: normalise]
  N --> S[Delivery event, bounce or complaint to suppression]
  N --> T[Message: organisation from receiving number, contact by exact endpoint]
  T --> K{STOP or unsubscribe}
  K -- yes --> U[Withdraw permission and suppress]
  K -- no --> Q[No action: the organiser answers in their own tools]
```

| Provider | Verification | Note |
|---|---|---|
| Resend | `resend.webhooks.verify`, already installed. It uses Standard Webhooks internally | No new package |
| Meta | `X-Hub-Signature-256`, HMAC-SHA-256 with the app secret, compared with `crypto.timingSafeEqual` | Not Standard Webhooks |

- Meta retries for up to 36 hours and can batch many updates in one call. Deduplicate each update, not only each request.
- Webhooks arrive late and out of order. Derive status from events, and never move a status backwards.
- The receiving number or address identifies the organisation. A shared Eventar number cannot do this reliably.
- An unmatched sender is never attached to a contact by name.
- **No inbox (D9).** Email replies go to the organiser's own mailbox through `Reply-To`. Eventar keeps no reply text. It reads a WhatsApp message only to detect an opt-out, and drops the body.
- Inbound text and attachments are untrusted. Render as text, scan or block attachments, and never let message content trigger an action.

### 5.3 Identity resolution

- Version 1: exact match on endpoint or member number, inside one organisation.
- **A WhatsApp phone number can be absent.** With usernames, Meta omits it from webhooks unless there was recent contact or a contact-book entry. The business-scoped user id (BSUID) is always present, is scoped to one business portfolio, and changes when the user changes number. Phone is nullable everywhere. Handle the number-change system webhook, or an opt-out can be lost.
- Shared endpoints never merge people.
- Duplicate suggestions: `pg_trgm` on names, only together with a second signal (same domain, phone fragment or member number). A person approves each merge. "Measurements act, inference flags."

Tested on the local database (Postgres 17.6, rolled back):

| Pair | `pg_trgm` similarity |
|---|---|
| Same person, hyphen or word order | 1.00 |
| Same person, initials (`t m chan`) | 0.50 |
| Same person, English name (`peter chan`) | 0.28 |
| **Different** people (`wong ka yan`, `wong ka yin`) | 0.60 |
| **Different** Chinese names (`陳大文`, `陳大明`) | 0.33 |
| Chinese and romanised form of one name | 0.00 |

No threshold separates same from different. `fuzzystrmatch` is rejected: Double Metaphone matched `wong ka yan` with `wong ka yin`. Hosted database locale is not tested.

## 6. Channels

| Channel | Provider | Order | Main constraints |
|---|---|---|---|
| Email, service | Resend (existing) | Now (Stage 8) | Own sending subdomain |
| Email, marketing | Resend send API | C2 | Separate subdomain, SPF, DKIM, DMARC, `List-Unsubscribe` headers |
| Email, replies | Organiser's own mailbox | C2 | `Reply-To` only. No inbound processing |
| WhatsApp utility | Meta Cloud API, direct | C3 | Opt-in, approved templates, per-message price |
| WhatsApp marketing | Meta Cloud API | Not before a policy review | See below |
| SMS | Not planned | Only on customer demand | Hong Kong sender ID registration (`#` prefix) |
| Web push, in-app | Not planned | S-Attendee era | |
| WeChat | Not planned | Only on customer demand | Not researched |

Do not use Resend Broadcasts or Audiences as the contact or consent store.

WhatsApp facts that shape the design (policy page dated 2026-09-23):

- Business-initiated contact requires opt-in.
- **Prohibited:** drugs, prescription or otherwise, and medical and healthcare products. Over-the-counter drugs are allowed in listed countries, Hong Kong included, on the Business Platform only, not to people under 18.
- Health information must not be sent or requested where regulation prohibits it.
- The policy does not mention medical education events. A sponsored CME invitation that promotes a product is a real rejection and account risk. Get a view before any marketing template.
- **Utility templates must be non-promotional.** Mixed content is classed as marketing, and Meta can reclassify a template. Confirmations, QR passes and schedule changes fit the test. Meta does not name them as examples.
- Since 2026-10-01, utility messages inside the 24-hour window are charged. Service messages are charged from the 1,001st per number per month. Show cost before approval.
- Automation inside the window is allowed, with a clear route to a person. General-purpose AI assistants from AI providers are restricted since 2026-01-15.
- Each organiser needs its own business account and number. Onboarding at scale likely needs Meta Tech Provider status and Embedded Signup. Check this first in C3.
- Use only the official API. Baileys, `whatsapp-web.js` and other unofficial clients are excluded.

Direct provider or reseller (BSP such as Twilio or 360dialog): decide at C3. Direct has one less processor of personal data. A reseller may shorten onboarding.

## 7. Compliance (Hong Kong)

- PDPO Part 6A: tell the person and get consent before using personal data in direct marketing. Silence is not consent. Do not bundle it with terms. Offer a free opt-out.
- No statutory business-to-business exemption was found. Treat professionals' work contacts as in scope until a solicitor says otherwise.
- UEMO: commercial electronic messages need sender information and an unsubscribe facility, honoured within 10 working days. Receipts for agreed transactions are exempt. Whether event confirmations qualify is not stated.
- **Cross-border transfer is not a statutory gate.** PDPO §33 is not in force. The duties that apply to transfers to the database host, Resend and Meta are:
  - Notice of who receives the data (DPP1(3)) and an open policy (DPP5).
  - Use only for the stated purpose (DPP3).
  - Contractual or other means over processors for retention (DPP2(3)) and security (DPP4(2)). These belong in the DPA.
  - The privacy policy draft cites the PCPD model clauses. Keeping them is good practice.
- Roster import: record the source and the organiser's declaration of its legal basis. An imported row has **no** marketing permission by default.
- Erasure: pseudonymise the contact, delete message bodies past retention, keep the suppression hash.
- Retention periods for message bodies and webhook payloads: set before C2.
- Roles: export and campaign approval for `organiser_admin` only.

## 8. Libraries and platforms (read 2026-11-30)

### 8.1 Components

Version and licence from the npm registry. "Add" means add in that phase, not now.

| Need | Choice | Licence | Verdict |
|---|---|---|---|
| Email components | `react-email` 6.x | MIT | Replaces `@react-email/components`, which is deprecated on npm |
| Email authoring | `@react-email/editor` 1.8 | MIT (npm) | Evaluate in C2. Built on Tiptap, exports email HTML. Avoids writing a Tiptap or Lexical mapping. Allowlist template variables |
| Webhook signatures | `resend` (installed), `node:crypto` for Meta | MIT | No `standardwebhooks` dependency |
| Phone numbers | `libphonenumber-js` | MIT | Add in C1. Default country comes from the organisation, never hard-coded |
| CSV import | `papaparse` | MIT | Add in C1. Export stays on `lib/csv.ts` (formula-injection guard) |
| Excel import | `read-excel-file` | MIT | Only if a society cannot send CSV. **Do not install `xlsx` from npm:** 0.18.5 is the latest there, with two high advisories and no patched npm version |
| Contact table | Existing components first, then `@tanstack/react-table` 9 | MIT | Add when server-side sort and column filters are needed. Check shadcn examples match v9 |
| Rule builder | `react-querybuilder` 8 | MIT | After version 1. Its parameterised export uses `?` placeholders, which `supabase-js` cannot run. Use its JSON tree, compile with an allowlist |
| Queue | `pgmq` (available locally, 1.5.1) | PostgreSQL | On measured need |
| Duplicates | `pg_trgm` (available locally, 1.6) | PostgreSQL | C1, suggestions only |
| Duplicates, later | [Splink](https://github.com/moj-analytical-services/splink) (Python, offline) | MIT | Only if `pg_trgm` is measured insufficient (D11) |
| WhatsApp client | `@chat-adapter/whatsapp` ([vercel/chat](https://github.com/vercel/chat)) or plain `fetch` | MIT | Decide in C3. Meta's own Node SDK is archived |
| Durable jobs | Trigger.dev or Hatchet | Apache-2.0, MIT | Only if journeys outgrow cron plus claim |
| Rejected | Graphile Worker | MIT | Needs a running Node worker (inference), which the planned serverless host does not give |
| Rejected | `fuzzystrmatch` | PostgreSQL | Section 5.3 |
| Ideas only | [marmelab/atomic-crm](https://github.com/marmelab/atomic-crm) | MIT | Sampled policies use `using (true)`: no tenant isolation to copy |

### 8.2 Platforms: do not embed

The shared reason: each is a second system of record, outside Eventar's row-level security and grant matrix, so consent can drift. Licence and language differ per platform.

| Platform | Licence | Language | Extra reason |
|---|---|---|---|
| Twenty | AGPL-3.0, some enterprise files | TypeScript | Network copyleft on modifications |
| SuiteCRM, EspoCRM | AGPL-3.0 | PHP | Copyleft, second runtime |
| ERPNext, Frappe CRM | GPL-3.0, AGPL-3.0 | Python | Copyleft |
| Odoo | LGPL-3.0 | Python | ERP scope |
| Axelor | Custom, not reviewed | Java | Second runtime |
| Mautic, listmonk | GPL, AGPL-3.0 | PHP, Go | Own contact store |
| Chatwoot | MIT outside `enterprise/` | Ruby | Excluded by directive: own database and Redis |
| Novu | MIT core, proprietary enterprise | TypeScript | Duplicates B5, more services |
| Dittofeed | MIT, multi-tenancy under a closed licence | TypeScript | The needed part is not open |
| Laudspeaker | Non-standard | TypeScript | README says unmaintained |
| erxes, RudderStack, Inngest | AGPL plus no competing SaaS, Elastic 2.0, SSPL | | Licence terms |

The rule is about platforms (D11). It does not ban a library in another language: B9 already runs a Python service.

## 9. Build or not

| Option | What | Gain | Cost |
|---|---|---|---|
| **A (recommended)** | Native B11 and B5 | One record, one security model | Eventar builds the screens |
| D | No CRM. CSV and webhook export to the organiser's own tool | Smallest | No retention moat. The GTM expansion thesis is dropped |

Options B (Chatwoot beside A) and C (Twenty synced) were removed by the 2026-11-30 directive. Choose D if no society asks for a CRM at the G-3 gate.

## 10. Phases

Durations are rough guesses for agent-assisted work, excluding legal and Meta approval waits.

| Phase | Content | Exit test | Guess |
|---|---|---|---|
| C1 Contacts | Grow `/participants` into contacts: stable records, CSV roster import, exact matching, duplicate suggestions, timeline. No new sending | Two organisations cannot see each other's contacts (negative tests). Re-import creates no duplicate | 2 to 3 weeks |
| C2 Email | Endpoint permissions and suppressions, preference page, sender domains (service mail on its own subdomain), campaigns, claim dispatcher, delivery webhooks | Withdrawal between approval and send blocks the row. Opt-out on a shared address blocks every contact on it. A marketing opt-out does not block a QR pass. Replayed webhook changes nothing | 3 to 4 weeks |
| C2b One ledger | Retire `email_log` (section 5.1) | Dispatcher run after the copy sends nothing | About 1 week |
| C3 WhatsApp utility | First check coexistence (below). Onboarding, utility templates, BSUID handling, opt-out, cost display | One real number sends, the organiser answers a reply in their own app, and a STOP with no phone number is honoured | 2 to 3 weeks |

**Removed by D9:** the inbox phase (C4) and AI reply drafts (C5), which need an inbox. If they return, Q53 must change first: it limits B9 to `eventar_staff` and `body_admin`, with local models.

**C3 entry check.** Confirm that one number can run the WhatsApp Business app beside the API, and that Meta policy allows this organiser to message from the app. The policy forbids regulated-vertical messaging there. If either fails, reopen D9 before building.

## 11. Preference and unsubscribe page

- Public, no login, signed token, one organisation per page. No organiser links (two paths rule).
- A GET changes nothing, because mail scanners open links. One-click unsubscribe is a POST (RFC 8058).
- Honour withdrawal immediately.

## 12. Decisions

| # | Decision | State |
|---|---|---|
| D1 | Build or not (section 9) | Recommend A |
| D2 | Block layout | Recommend new B11, B5 extended |
| D3 | Send ledger | **Resolved by review:** one ledger, `email_log` retired in C2b |
| D4 | Sender identity | Recommend per organiser |
| D5 | What `organiser_member` sees | Today `/participants` shows the whole organisation to staff. Recommend deciding at C1: keep that, or limit to own events |
| D6 | Pricing of the CRM | Decide under B10. WhatsApp cost passes through |
| D7 | WhatsApp direct or reseller | Decide at C3 after checking Tech Provider approval |
| D8 | Q number for the CRM decision | Take the next free number at kick-off (Q55 is the highest today) |
| D9 | Where replies are handled | **Resolved, Ivan 2026-11-30:** no inbox. Organiser mailbox and WhatsApp Business app. Eventar processes opt-outs only. Risk: C3 entry check |
| D10 | Hard-bounce suppression across organisations | **Resolved, Ivan 2026-11-30:** yes, hard bounces only |
| D11 | Scope of the no-monolith rule | **Resolved, Ivan 2026-11-30:** platforms only |

## 13. Engineering directive for the agent that picks this up

1. Do not embed a monolithic CRM, ERP or inbox platform (section 8.2). A second record store breaks tenant isolation and lets consent drift. Do not build an inbox (D9).
2. Do not rebuild solved plumbing. Before writing a utility or a complex control, check the repo first, then installed packages, then a maintained MIT or Apache-2.0 library, or a Postgres extension.
3. Check each package on the day: licence, deprecation flag, advisories, and a fit with serverless hosting and `supabase-js`.
4. Layers to check: phone parsing, CSV import, duplicate flagging, filter trees, email authoring and rendering, provider SDKs, webhook verification, queueing.
5. Keep custom code to the domain core: `organisation_id` isolation, purpose-gated `channel_permissions` keyed on normalised endpoints, hashed suppressions, and audited send-time claim checks.

## 14. Review verdicts (2026-11-30)

| Review point | Verdict | Change made |
|---|---|---|
| Key permissions and suppressions by address | Adopted, extended | Added purpose and scope, keyed hash, WhatsApp user id, shared-address rule |
| Replace the §33 framing | Adopted, corrected | Processor duties are DPP2(3) and DPP4(2). Notice is DPP1(3) and DPP5 |
| WhatsApp medical and pharma restriction | Adopted, stronger | It is a prohibition for drugs and medical products, with an over-the-counter exception |
| Retire `email_log` | Adopted | Added interim suppression check and migration steps |
| Sharper reasons against monoliths | Partly | Twenty is TypeScript, Chatwoot is MIT, Odoo is LGPL. Reasons now per platform |
| TanStack Table | Adopted, later | Existing components first |
| Query builder to parameterised SQL | Changed | Typed filter first. No client-built SQL. RLS does not cover the dispatcher |
| Tiptap or Lexical | Changed | `@react-email/editor` already joins Tiptap and React Email |
| `@react-email/components` | Changed | Deprecated. Use `react-email` |
| `standardwebhooks` | Rejected | Resend SDK covers it. Meta uses another scheme |
| `libphonenumber-js` | Adopted | Per-organisation default country |
| `papaparse` / `xlsx` | `papaparse` adopted, npm `xlsx` rejected | Advisories |
| `pgmq` or Graphile Worker | `pgmq` adopted, Graphile Worker rejected | Serverless fit |
| `pg_trgm` and `fuzzystrmatch` | `pg_trgm` as a weak signal, `fuzzystrmatch` rejected | Local test |
| Exclude Chatwoot | Adopted | D9 resolved: no inbox |

## 15. Verification status

`verified` = page, file or command output read on 2026-11-30. `snippet` = search result text only. `inference` = reasoning.

| Claim | Label and source |
|---|---|
| Repo state, section 3 | verified: code and migrations. Not executed, except the test in 5.3 |
| `pg_trgm`, `fuzzystrmatch` results, extension availability | verified: local database, transaction rolled back |
| Package versions, licences, `@react-email/components` deprecation | verified: npm registry |
| `xlsx` advisories | verified: GitHub advisory database |
| Resend `verify` uses Standard Webhooks | verified: installed `resend` 6.12.4 |
| React Email 6 package move, editor HTML export | verified: [upgrade guide](https://react.email/docs/getting-started/updating-react-email.md), [changelog](https://react.email/docs/changelog.md) |
| Platform licences and languages | verified: GitHub API. Axelor, Mautic and listmonk terms not reviewed |
| WhatsApp prohibited goods, health information | verified: [policy](https://whatsappbusiness.com/policy/) |
| Utility templates non-promotional | verified: [template categories](https://developers.facebook.com/documentation/business-messaging/whatsapp/templates/template-categorization) |
| BSUID behaviour | verified in part: [Meta page](https://developers.facebook.com/documentation/business-messaging/whatsapp/business-scoped-user-ids/), truncated, latest changelog not read |
| Meta signature, retries, duplicates | verified: [Graph webhooks](https://developers.facebook.com/docs/graph-api/webhooks/getting-started), the general page, not the WhatsApp one |
| WhatsApp pricing, opt-in, volume limits, AI provider rule | verified: [pricing](https://developers.facebook.com/docs/whatsapp/pricing), [AI providers](https://developers.facebook.com/documentation/business-messaging/whatsapp/pricing/ai-providers). Country rates not read |
| `react-querybuilder` parameterised export | verified: [export docs](https://react-querybuilder.js.org/docs/utils/export) |
| Graphile Worker unfit for serverless | inference. Its docs do not state a requirement |
| PDPO §33 not in force | snippet: law-firm and commentary pages from 2026. e-Legislation text not loaded |
| DPP2(3) and DPP4(2) processor duties | snippet: PCPD documents in search results. Principle page text did not load |
| PDPO Part 6A and business contacts | snippet. **Solicitor must confirm** |
| UEMO sender, unsubscribe, 10 days, receipt exemption | verified: [OFCA FAQ](https://www.ofca.gov.hk/en/consumer_focus/guide/others/uemo/faq_uemo/general_information_uemo/index.html) |
| UEMO covers WhatsApp | snippet: third-party report of a 2013 OFCA reply |
| Tech Provider and Embedded Signup need | inference |
| Bulk sender thresholds | snippet: vendor guides |
| WhatsApp coexistence | snippet |
| Phase durations | inference |
