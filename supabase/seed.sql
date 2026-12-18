-- Seed data for local development / fresh-project rebuilds.
-- Inserts the first platform operator who can log in.
--
-- ── LOCAL-ONLY grant restore (2026-07-15) ────────────────────────────────────
-- This file runs ONLY on `supabase db reset` (local); the live Seoul project is
-- migration-only and never executes it. Supabase CLI 2.109.1 applies migrations
-- as the `postgres` role, whose default privileges grant the API roles only
-- Dxtm (no SELECT/INSERT/UPDATE/DELETE) — unlike `supabase_admin`'s defaults
-- (full arwdDxtm) that the platform uses on live. Result: a fresh local reset
-- leaves every postgres-owned public table with NO DML grant for anon /
-- authenticated / service_role, so the app can't even read events and the demo
-- seed can't write staff. (Pre-2.109.1 CLI granted these, which is why the app
-- ran against local before.) Restore the standard grants here so local matches
-- live, then RE-ASSERT the Hard Rule 11 audited-table write revokes so this
-- blanket grant doesn't silently undo them. Keep this list in sync with the
-- migrations' table-level revokes — a new audited table must be added here too.
-- The checks are tests/rls/seed_grant_posture.rls.test.ts (runs this file and
-- compares with what the migrations leave) and audited_table_writes.rls.test.ts.
-- DML only, on purpose: never widen this to ALL. That hands TRUNCATE and TRIGGER back to the API roles
-- (20261010175112_revoke_truncate_and_trigger_from_api_roles.sql); the sweep in
-- tests/rls/audited_table_writes.rls.test.ts fails if it does.
grant select, insert, update, delete on all tables in schema public
  to anon, authenticated, service_role;
grant usage, select on all sequences in schema public
  to anon, authenticated, service_role;

-- Re-assert Hard Rule 11 (mirror the migrations exactly):
--   audit_events           — 20260704130400_init_audit_chain.sql
--   credit_ledger          — 20260709260000_credit_ledger_hardening.sql
--   practitioner_licences  — 20260709300000_practitioner_licences_append_only.sql
--                            + 20260709320000 re-grants service_role DELETE
--   professional_profiles  — 20260829130000_professional_profiles_no_delete_from_authenticated.sql
--                            (only DELETE is revoked; INSERT/UPDATE stay for RLS self-write)
--   data_subject_requests  — 20261010000725_dsr_authority_scoped_to_subject_org.sql
--                            (app roles cannot write it; authenticated keeps only a column-limited
--                            INSERT so a person can file their own request; service_role keeps DML)
revoke insert, update, delete on public.audit_events          from anon, authenticated, service_role;
revoke insert, update, delete on public.credit_ledger         from anon, authenticated, service_role;
revoke insert, update, delete on public.practitioner_licences from anon, authenticated, service_role;
grant  delete                  on public.practitioner_licences to service_role;
--   consent_records        — 20261114100000_consent_records_definer_only.sql (grant_consent / withdraw_consent
--                            are the only writers; service_role keeps DELETE for erasure and teardown)
revoke insert, update, delete on public.consent_records       from anon, authenticated, service_role;
grant  delete                  on public.consent_records       to service_role;
--   event_application_snapshots — 20261218040000_event_application_snapshots.sql (create_event_application_snapshot,
--                            service_role execute only, is the sole writer; the table is SELECT only for authenticated and service_role)
revoke all    on public.event_application_snapshots from anon, authenticated, service_role;
grant  select on public.event_application_snapshots to authenticated, service_role;
revoke delete                  on public.professional_profiles from anon, authenticated, service_role;
grant  delete                  on public.professional_profiles to service_role;
-- data_subject_requests: transition_dsr (audited) is the only way an app role changes a request.
-- The blanket grant above re-granted full DML to anon and authenticated; take it back, then give
-- authenticated back only the three columns a person chooses when filing their own request. The
-- other columns (status, resolver_staff_id, resolved_at, due_at, submitted_at, id, resolution_notes)
-- take their defaults, so nobody can file a request that is already completed or stamped with an
-- operator's staff id. service_role keeps the blanket DML (the future console path).
revoke insert, update, delete on public.data_subject_requests from anon, authenticated;
grant  insert (subject_user_id, request_type, request_notes) on public.data_subject_requests to authenticated;
-- staff.role is definer-only (set_staff_role, migration 20260716150855). The
-- blanket grant above re-granted table-level UPDATE on staff, which would
-- re-expose the role column locally — re-assert the revoke + non-role column
-- grant so local matches live. anon is intentionally EXCLUDED from the grant-back
-- (20260723000000_staff_grant_narrow_anon, LOW-2): anon has no legitimate staff
-- write and staff RLS is SELECT-only, so re-granting it here would re-widen the
-- footgun that migration closes.
revoke update                                     on public.staff from anon, authenticated, service_role;
grant  update (email, full_name, organisation_id, status) on public.staff to authenticated, service_role;
-- Four events columns are definer-only for the app roles:
--   · accrediting_body_id / cpd_hours — the credit-minting columns (migration
--     20260725144446, review finding HIGH-1). events_organizer_update_own lets
--     an organiser write their own event with no column restriction, so a table
--     grant means they can bind the event to ANY accrediting body and every
--     registrant with a verified licence there earns a permanent credit that
--     body never authorised. Written only by set_event_cpd_config().
--   · status / published_at — the publish fact (migration 20260802182411).
--     Written only by publish_event(), so every publish lands in the audit
--     chain; create_event_with_blocks routes a create-time publish through it.
-- INSERT is locked as well as UPDATE: the 2026-07-25 migration closed UPDATE
-- only, leaving the same hole reachable by POSTing a brand-new row.
-- The blanket grant above re-granted table INSERT+UPDATE on events, silently
-- re-opening both — caught by a local `db reset` immediately after the 07-25
-- migration landed, which is exactly what this block exists to prevent.
-- anon is excluded from the grant-back: it has no write policy on events, so
-- its grant was always inert. service_role is deliberately NOT revoked (mirrors
-- the migrations, which only revoke anon+authenticated): it is the trusted
-- server-side path — seed-demo.ts sets accrediting_body_id/cpd_hours through it,
-- the dashboard's bulk cancel sets status through it, and the edit admin actions
-- use it too. Revoking service_role here broke `seed-demo.ts` with a 42501 on
-- first run.
--   · organisation_id — the tenancy root (migration 20260804030000). It was
--     writable by authenticated while events_organizer_update_own constrains
--     only created_by, so an organiser could PATCH their own event into the
--     default organisation — which holds every body authorisation — and then
--     self-accredit, walking straight around the DEFERRED-56 gate. Nothing in
--     app/, lib/ or scripts/ ever writes it; the set_event_organisation
--     BEFORE INSERT trigger is its only writer.
-- `format` (migration 20260906010000) — whole-event format, same footing as
-- `category`: an ordinary organiser-writable column, added here too per this
-- block's own "keep the list in sync" rule.
revoke insert, update on public.events from anon, authenticated;
grant  insert (
  id, title, topic, start_time, end_time, timezone, description, poster_path,
  max_attendees, created_by, created_at, updated_at, venue_name,
  venue_address, city, region, country, latitude, longitude,
  registration_close_at, hosted_by, organized_by, hero_image_url, category,
  format, deleted_at, checkin_modes, registration_open_at
) on public.events to authenticated;
-- SEC-02 (20261023160000_events_authenticated_cannot_update_identity_columns.sql): UPDATE excludes id,
-- created_by, created_at, updated_at and deleted_at (INSERT keeps them; created_by is written at INSERT only).
grant  update (
  title, topic, start_time, end_time, timezone, description, poster_path,
  max_attendees, venue_name,
  venue_address, city, region, country, latitude, longitude,
  registration_close_at, hosted_by, organized_by, hero_image_url, category,
  format, checkin_modes, registration_open_at
) on public.events to authenticated;
-- SEC-03 (20261024120000_events_authenticated_cannot_delete.sql): no API role hard-deletes an event. A delete is a
-- soft delete (deleted_at, service_role); the blanket grant above gives DELETE back, so it is re-asserted here.
revoke delete on public.events from anon, authenticated;
-- organisation_body_authorisations (migration 20260804000000) — the registry
-- allow-list deciding which organisation may claim which accrediting body.
-- Writable ONLY service-role-side until the Stage 10 approval workflow; if the
-- blanket grant above stands, an organiser can authorise their own organisation
-- and the DEFERRED-56 gate becomes decorative. Read stays org-scoped via RLS.
revoke insert, update, delete on public.organisation_body_authorisations
  from anon, authenticated;
revoke select on public.organisation_body_authorisations from anon;
--
-- Re-assert the email_log / rate_limits lock (migration 20260803090000, found by
-- the 2026-08-03 backend review). Both tables are written only by the service
-- role and have RLS enabled with ZERO policies, so RLS alone already denies the
-- API roles — but email_log holds recipient_email (PII, Hard Rule 10), and the
-- blanket grant above hands anon/authenticated a table-level SELECT, leaving RLS
-- as the single control. Same failure shape as the events block above: without
-- this, every `db reset` — and therefore CI replay-from-zero and the future
-- Singapore provisioning — would produce a database with the PII grant re-opened.
revoke all on table public.email_log from anon, authenticated;
revoke all on table public.rate_limits from anon, authenticated;
--
-- event_occurrences / registration_checkins (migration 20260815000000,
-- Task 10.8/10.9 sub-task C1) — definer-only: C2 hasn't built the check-in
-- writer RPCs yet, so no app role (including service_role — BYPASSRLS means
-- RLS gives it no protection) gets a direct write grant. Unlike
-- practitioner_licences, no role retains a DELETE here.
revoke insert, update, delete on public.event_occurrences      from anon, authenticated, service_role;
revoke insert, update, delete on public.registration_checkins  from anon, authenticated, service_role;
--
-- participation_evidence (migration 20260912000000, ADR-0003 Weekend MVP
-- Step 1) — lifecycle, definer-only INSERT/UPDATE, service_role DELETE
-- retained for cleanup/erasure (same posture as practitioner_licences).
revoke insert, update, delete on public.participation_evidence from anon, authenticated, service_role;
grant  delete on public.participation_evidence to service_role;
--
-- event_accreditation_groups / event_accreditations /
-- event_accreditation_occurrences / registration_roles (migration
-- 20260815020000, Task 10.8/10.9 sub-task C3) — same posture as the
-- event_occurrences block above: definer-only (the compatibility bridge
-- inside set_event_cpd_config is the sole writer today), no role — including
-- service_role — gets a direct write grant, no role retains a DELETE.
revoke insert, update, delete on public.event_accreditation_groups      from anon, authenticated, service_role;
revoke insert, update, delete on public.event_accreditations            from anon, authenticated, service_role;
revoke insert, update, delete on public.event_accreditation_occurrences from anon, authenticated, service_role;
revoke insert, update, delete on public.registration_roles              from anon, authenticated, service_role;
--
-- Seed drift closed 2026-10-17 (MVP DB-01). The blanket grant above re-granted
-- DML that these migrations had revoked, so local RLS runs saw more than hosted.
-- service_role is deliberately NOT revoked on any of them (the migrations only
-- revoke anon/authenticated), except invite_tokens (SEC-01, below). Guard: tests/rls/seed_grant_posture.rls.test.ts
-- runs this file in a rolled-back transaction and compares with the migrations.
--   invite_tokens          — 20260911000000: definer-only writes (I/U/D revoked)
--   credit_disputes        — 20260804040000: authenticated keeps SELECT+INSERT only
--                            (a person raises a dispute); anon keeps nothing
--   professions, positions, degrees, specialties, societies — 20260916000000:
--                            read-only for anon/authenticated. This supersedes that
--                            migration's note that lookup tables are not re-narrowed
--                            here because RLS already denies the write: RLS was the
--                            only control locally, and the grant layer is the one
--                            hosted relies on.
--   professional_profiles, additional_appointments, society_memberships —
--                            20260829090000 / 20260916040000: anon holds nothing
revoke insert, update, delete on public.invite_tokens from anon, authenticated;
revoke update, delete on public.credit_disputes from anon, authenticated;
revoke select, insert on public.credit_disputes from anon;
-- 20261125120000: a user files a dispute with three columns only, and updates profile columns only on users
-- (never deleted_at / pseudonymised_at). The blanket grant above restores the table grant, so restate both.
revoke insert on public.credit_disputes from anon, authenticated;
grant insert (ledger_entry_id, raised_by, reason) on public.credit_disputes to authenticated;
revoke update on public.users from anon, authenticated;
grant update (full_name, locale, timezone, preferred_name, display_language, first_name, last_name, salutation,
              phone, phone_country_code, country_code, avatar_url)
  on public.users to authenticated;
revoke insert, update, delete on public.professions   from anon, authenticated;
revoke insert, update, delete on public.positions     from anon, authenticated;
revoke insert, update, delete on public.degrees       from anon, authenticated;
revoke insert, update, delete on public.specialties   from anon, authenticated;
revoke insert, update, delete on public.societies     from anon, authenticated;
revoke select, insert, update, delete on public.professional_profiles   from anon;
revoke select, insert, update, delete on public.additional_appointments from anon;
revoke select, insert, update, delete on public.society_memberships     from anon;
--
-- SEC-01 (2026-10-23, 20261023140000_revoke_anon_dml_and_invite_tokens_service_role_writes.sql): anon holds no
-- INSERT, UPDATE or DELETE on any table or view in public, and invite_tokens is definer-only for service_role
-- (DELETE retained). The blanket grant above hands anon DML on every table again; this takes it back in one
-- statement, so a new table cannot be forgotten. Guard: tests/rls/seed_grant_posture.rls.test.ts (sweep) and
-- tests/rls/audited_table_writes.rls.test.ts.
revoke insert, update, delete on all tables in schema public from anon;
revoke insert, update on public.invite_tokens from service_role;
-- SEC-01 part 2 (20261023150000_revoke_authenticated_insert_registrations.sql): registration is service_role-only;
-- authenticated keeps SELECT (RLS limits it); DELETE has no policy.
revoke insert on public.registrations from authenticated;
-- DB-05 (20261025100000_audited_roster_edit_and_registrations_update_closed.sql): nothing signed in UPDATEs registrations
-- directly; the roster edit is update_registration_contact and check-in is mark_attended / self_check_in (definers).
-- DELETE goes with it: no policy admits it, and nothing signed in deletes registrations. The blanket grant above gives
-- both back, so they are re-asserted here.
revoke update, delete on public.registrations from anon, authenticated;
-- ─────────────────────────────────────────────────────────────────────────────
--
-- For production / pre-seeded projects: skip this file (the live Seoul project
-- was pre-seeded directly, which is why this file never ran there — and why its
-- pre-pivot staleness went unnoticed until the first clean replay-from-zero on
-- 2026-07-10).
-- For a fresh project: replace MANAGER_EMAIL below with a real address before running.
--
-- Idempotent: re-running is safe (no-op if the (email, organisation_id) already
-- exists). Kept current with the post-Sprint-1 schema:
--   - conflict target is (email, organisation_id): Sprint 1's staff_org_scope
--     migration dropped the email-only unique (staff_email_key) for
--     staff_email_org_key on (email, organisation_id).
--   - role is 'eventar_staff': the platform-operator role in the post-Sprint-3a
--     5-role vocabulary ('manager' no longer passes staff_role_check).
--   - organisation_id defaults to the seeded default org.
insert into public.staff (email, role, full_name)
values ('MANAGER_EMAIL', 'eventar_staff', 'First Operator')
on conflict (email, organisation_id) do nothing;

-- B9 RAG. Mirror of 20261117160000_rag_grants_rls.sql: no API role writes a B9
-- table directly, except service_role on the non-audited tables (the B9 revision links
-- block below takes document_relationships out of that set).
revoke all on
  public.documents, public.document_versions, public.document_relationships, public.document_approvals,
  public.processing_jobs, public.parse_runs, public.parsed_elements, public.chunks,
  public.embedding_indexes, public.retrieval_index_assignments,
  public.pack_versions, public.pack_sources, public.pack_source_passages,
  public.evaluation_cases, public.retrieval_traces,
  public.emb_0b6e00f0, public.emb_0b6e0001, public.emb_0b6e0002, public.emb_0b6e0003, public.emb_0b6e0004, public.emb_0b6e0005
  from anon;
revoke insert, update, delete on
  public.documents, public.document_versions, public.document_relationships, public.document_approvals,
  public.processing_jobs, public.parse_runs, public.parsed_elements, public.chunks,
  public.embedding_indexes, public.retrieval_index_assignments,
  public.pack_versions, public.pack_sources, public.pack_source_passages,
  public.evaluation_cases, public.retrieval_traces,
  public.emb_0b6e00f0, public.emb_0b6e0001, public.emb_0b6e0002, public.emb_0b6e0003, public.emb_0b6e0004, public.emb_0b6e0005
  from authenticated;
revoke insert, update, delete on
  public.processing_jobs, public.document_approvals, public.embedding_indexes,
  public.retrieval_index_assignments, public.pack_versions, public.pack_sources,
  public.pack_source_passages
  from service_role;
-- B9 Stage 4 embedding tables: service_role inserts and deletes, never updates.
revoke update on public.emb_0b6e00f0, public.emb_0b6e0001, public.emb_0b6e0002, public.emb_0b6e0003, public.emb_0b6e0004, public.emb_0b6e0005 from service_role;

-- B9 forms. Mirror of the forms migration: no API role writes these tables directly.
revoke all on public.form_templates, public.form_fields, public.form_field_citations from anon;
revoke insert, update, delete on public.form_templates, public.form_fields, public.form_field_citations from authenticated;
revoke insert, update, delete on public.form_templates, public.form_fields, public.form_field_citations from service_role;

-- B9 revision links. rag_link_form_revision is the one write path (20261126140000).
revoke insert, update, delete on public.document_relationships from service_role;

-- B9 review status. document_versions.review_status moves only through rag_record_document_approval (20261203100000).
-- The table-level grant goes first: a column-level REVOKE does nothing against it.
revoke insert, update on public.document_versions from service_role;
do $$
declare
  cols text;
begin
  select string_agg(quote_ident(column_name), ', ' order by ordinal_position) into cols
    from information_schema.columns
   where table_schema = 'public' and table_name = 'document_versions' and column_name <> 'review_status';
  execute format('grant insert (%s), update (%s) on public.document_versions to service_role', cols, cols);
end $$;
