# Review: pending migrations 20261122100000..20261126140000, production-apply safety

Reviewer: code-reviewer subagent, 2026-12-01. Read-only file review; no DB connection. Pre-state assumed: hosted Seoul has every migration through 20261121100000.

Skipped: `20261126150000_rag_forms_revision_unlink.sql` (being written by another session; NOT reviewed — it must not ride along in a push without its own review).

## 20261122100000_door_rights_ux_r8.sql — GO

- Dependencies (read from source): `app_private.event_of_row`, `can_write_event`, `current_staff_id`, `resolve_actor` and the `event_writer_guard` triggers all come from `20261107100000_role_rights_q51.sql` (on hosted). `public.staff`, `events`, `event_occurrences`, `rate_limit_check`, `record_participation_evidence`, `write_audit_event` predate it.
- `mark_attended`: diffed against the 20261107 body (read from source). Only three changes: `body_admin` added to `resolve_actor`, `can_write_event` -> `can_run_door` (L137), and `set_config('app.door_registration', ..., true)` (L191). Same signature and `RETURNS TABLE`, so `CREATE OR REPLACE` works and keeps the existing EXECUTE ACL.
- `enforce_event_writer`: `CREATE OR REPLACE` keeps owner, ACL (revoked in 20261107 L122) and the 9 triggers. No table rewrite, no row change. Lock: brief `AccessExclusive` on the two `pg_proc` rows only.
- `can_run_door` (L13-27): definer, `search_path = ''`, fully qualified, EXECUTE revoked from public/anon/authenticated. Good.
- Re-apply: idempotent (all `create or replace`).
- Security: widens the door to `body_admin` and non-writer org members. That is the product decision (UX-R8), not a regression. `app.door_registration` is a custom GUC: no exposed function lets a client set it (inference: PostgREST does not expose `set_config`; authors note the transaction-scope ceiling in 20261122110000 L7-9).
- Rollback: restore both functions from 20261107100000 and drop `can_run_door`. Fully reversible; no data changes.

## 20261122110000_door_rights_ux_r8_hardening.sql — GO

- L14, L19: `drop policy` without `if exists`. The names exist on hosted, created in `20260910000000_authority_sweep_org_scope.sql` L152/L160 (read from source). Safe on hosted unless someone renamed them in the dashboard; pre-flight Q2 checks.
- `app_private.is_eventar_staff()` exists since 20260704 and policies already use it.
- `speaker_checkins` has no `updated_at` column (20260613000000 L6-13), so dropping `updated_at` from the UPDATE whitelist (L82) is harmless. The 20261121 BEFORE trigger `speaker_checkins_inside_window` fires after `event_writer_guard` (alphabetical), so it does not break the guard's comparison.
- App fit (read from source): `app/events/[id]/checkin/speakerActions.ts` L116-145 writes only `checked_in_at` and `updated_by: staff.id`, with `new Date()` from the app server.
- MINOR (inference): L80/L84 require `checked_in_at` within 300 s of DB `now()`. App-server clock skew above 5 minutes would make a non-writer door role fail with 42501. Vercel and Supabase use NTP, so the risk is low.
- Lock: `DROP/CREATE POLICY` takes `AccessExclusive` on `speaker_checkins` for milliseconds. The table is small.
- Rollback: recreate the two policies from 20260910000000 and `enforce_event_writer` from 20261122100000.

## 20261125100000_avatar_bucket_limits.sql — GO (with pre-flight Q3)

- Hosted path: 20260916010000 already created `avatars_public_read` and other `storage.objects` policies on hosted through the same `db push` role. So `drop policy`/`create policy` on `storage.objects` and `update storage.buckets` should work there (inference from history; not executed).
- L26-36 self-check raises if the bucket is missing. The whole migration then rolls back and the push stops. Pre-flight Q3 confirms the bucket exists.
- Existing rows: existing objects are not touched. Objects over 6 MB or of other MIME types stay; only new uploads are limited.
- Behaviour change: `avatars_public_read` was `to anon, authenticated` for SELECT. The public bucket URL still serves files. Anon can no longer list or download through the API. App check (read from source): `CompleteClient.tsx` L286 uploads `${uid}/avatar` with `upsert: true` (needs SELECT, covered by `avatars_self_read`). `app/account/actions.ts` L863-865 downloads its own path with the user client (covered). origin/main uses only `getPublicUrl` (covered).
- MINOR: an upload in a MIME type outside JPEG/PNG/WebP (for example HEIC from an iPhone) now fails at the bucket. Check the UI error copy.
- Re-apply: the `update` and `drop if exists` are idempotent; `create policy avatars_self_read` is not (fails on a second run). The migration tracker prevents that.
- Rollback: set both bucket columns to null, drop `avatars_self_read`, recreate `avatars_public_read`.

## 20261125110000_revoke_open_function_execute.sql — CONDITIONAL GO (pre-flight Q4, Q5)

- MAJOR (inference, hosted-only risk): L18-26 revoke EXECUTE on every trigger function in `public`/`app_private` that is not an extension member. Then L28-36 raise an exception if anon or authenticated can still execute one. A `REVOKE` by a role that does not own the function (and holds no grant option) only emits a WARNING. If any trigger function in those schemas on hosted is owned by a role other than the migration role (for example `supabase_admin`, from a dashboard-created trigger), the self-check raises and the migration fails. The push then stops part-way, and every earlier migration in this batch stays committed. Locally everything is owned by `postgres`, so the local replay cannot show this. Pre-flight Q4 must return 0 rows.
- L11: the exact signature `compute_accreditation_credit(uuid, uuid, text[], public.event_accreditation_groups)` must exist, or the statement errors. It was created in 20260829120000 L50. Pre-flight Q5 confirms it.
- App fit (read from source): no code in `lib`, `app` or `scripts` calls `compute_accreditation_credit`. Triggers fire without an EXECUTE check, so revoking EXECUTE on trigger functions does not change runtime behaviour.
- Re-apply: idempotent. Rollback: re-grant EXECUTE. No data changes.

## 20261125120000_users_disputes_column_grants.sql — GO (with pre-flight Q6)

- Existing rows: unchanged. Grants only.
- App fit, working tree and origin/main (read from source): the user-client writes to `public.users` are in `app/account/actions.ts`: `updateProfile` L170 (keys from `accountUpdateSchema`, `app/account/schema.ts` L19-39, plus `full_name`) and `saveAvatar` L870/L885 (`avatar_url`). Every key is in the L12-13 grant list. A BEFORE trigger that sets `updated_at` needs no column privilege. No app code inserts into `credit_disputes` with the user client.
- L12-13 names 12 columns. If any one is missing on hosted, the GRANT errors and the push stops. Pre-flight Q6 confirms all 12 exist.
- Hosted default ACL gives `authenticated` table-level UPDATE/INSERT, so the table-level revoke first (L11, L16) is needed there too, and the migration does it. The self-check uses `has_column_privilege`, which matches CLAUDE.md rule 11's "verify, never read the migration".
- Rollback: `grant update on public.users to authenticated; grant insert on public.credit_disputes to authenticated;`.

## 20261125130000_magic_link_backoff.sql — GO

- New function only. Definer, `search_path = public, pg_temp`, unqualified names resolve to `public` first. EXECUTE is limited to `service_role` and checked by L49-56. Good.
- Uses `public.rate_limits` (20260601100000, `key` primary key, so `on conflict (key)` works). The key prefix `magicLink.wait:` (`lib/doorRateLimit.ts` L35) does not collide with `rate_limit_check` keys.
- origin/main does not call it. The working tree calls it with the admin client and fails open if it is missing (`lib/rateLimit.ts` L119-125). Deploy order is therefore free.
- Re-apply: `create function` (not `or replace`) errors on a second run; the tracker prevents that.
- MINOR (inference): `rate_limits` rows for this key never expire. That is the same as the existing limiter.
- Rollback: `drop function public.rate_limit_backoff(text)`.

## 20261126100000_rag_forms_schema.sql — GO if B9 forms are meant to ship (see MAJOR-1)

- Dependencies (read from source): `documents`, `document_versions`, `chunks`, `processing_jobs`, `retrieval_traces`, `rag_can_read_version` come from 20261117110000-160000 (on hosted).
- L2-13: drop and re-add three CHECK constraints. The auto-generated names match the 20261117 inline checks (`documents.family` L10, `processing_jobs.job_type` L10, `retrieval_traces.use_case` evaluation L34). Each new value list is a strict superset of the old one, so existing hosted rows pass validation. Lock: `AccessExclusive` plus a full scan of each table. The RAG tables are small or empty on hosted (inference), so this is a non-issue. Pre-flight Q7 confirms the names.
- New tables: RLS enabled, all privileges revoked from `public, anon, authenticated, service_role`, then SELECT granted to `authenticated, service_role`. The self-check (L126-145) proves it with `has_table_privilege`. This meets CLAUDE.md rule 5 and rule 11 (permanent append-only/definer-only). The tables are in `tests/rls/rag_audited_table_writes.rls.test.ts` L40 and `scripts/ci/replay-and-verify.sh` L84.
- MINOR (rule conflict, read from source): the three tables have no `organisation_id` column. The pivot rule says "every new domain table carries organisation_id + RLS". Scope comes through `document_versions -> documents.owner_organisation_id` and `rag_can_read_version`, the same pattern as the 20261117 RAG tables. Flag for Ivan; do not change it now.
- MINOR (inference): `retrieval_index_assignments.document_family` (20261117130000 L34) still allows only two families. That is fine while template forms are not embedded.
- Re-apply: not idempotent (`create table`, `drop constraint` without `if exists`); the tracker prevents a second run. Rollback: drop the three tables (no data on day one) and restore the three old CHECK constraints.

## 20261126110000_rag_forms_definer_functions.sql — GO (same condition)

- Five new functions, all `security definer set search_path to 'public','pg_temp'` with qualified names. The four callable ones: EXECUTE for `service_role` only. `rag_citation_eligible`: revoked from everyone including `service_role`. The self-check covers all of this (L297-315).
- `rag_citation_eligible` is `language sql`. Its body is checked at create time against `parse_runs`, `chunks`, `documents.body_id/scope_type/owner_organisation_id`, and `document_versions.lifecycle_status/effective_*`. All of these come from 20261117 (inference from the local replay passing).
- The audit write is the last statement before return in every callable function (pivot rule "audit insert last"). `audit_events.event_type` has only a non-blank check (20260704130400 L10), so the new event names are accepted.
- MINOR (design, read from source): authorisation is the caller-supplied string `p_actor_role = 'eventar_staff'` (L163, L216). Any `service_role` holder can claim it. This is acceptable only because `service_role` is the trust boundary (the Python service passes the verified JWT). Record this in the threat model.
- Rollback: drop the five functions.

## 20261126120000_rag_forms_approval_guards.sql — GO (same condition)

- `create or replace` on two functions from 110000, same signatures, so the grants are kept. `content_sha256` now hashes the chunk text itself (L44). No new objects, no data.
- Rollback: re-create both functions from 20261126110000.

## 20261126130000_rag_forms_version_order.sql — GO (same condition)

- `create or replace public.rag_approve_form_map` only. 20261126140000 replaces it again, so only the 140000 body is live after the push.

## 20261126140000_rag_forms_revision_link.sql — GO (same condition)

- New: `rag_form_chain` (SQL, SECURITY INVOKER, EXECUTE revoked from everyone; only definer bodies call it, as owner) and `rag_link_form_revision` (definer, `service_role` only, global advisory lock, audit last).
- L238: revokes INSERT/UPDATE/DELETE on the existing `public.document_relationships` from `service_role`. 20261117160000 had left `service_role` writes on this non-audited table. App check (read from source, working tree and origin/main): no code in `app`, `lib`, `services` or `scripts` writes `document_relationships`, so nothing breaks. `supabase/seed.sql` L261 restates the revoke for the local stack. The self-check uses `has_any_column_privilege`, which also catches column grants.
- `rag_approve_form_map` L221-225: `update ... returning t.id into v_previous` raises "query returned more than one row" if a chain ever holds two approved maps. The functions keep that invariant (one approved map per chain), so this is safe today (inference). Any future direct SQL fix that approves a second map would break approvals.
- Rollback: re-grant the writes on `document_relationships` to `service_role`, drop `rag_link_form_revision` and `rag_form_chain`, and restore `rag_approve_form_map` from 20261126130000.

## Not reviewed

- `20261126150000_rag_forms_revision_unlink.sql`: another session was writing it during this review. See MAJOR-2.

---

## Findings, ranked

### BLOCKER

None found in the 11 files.

### MAJOR

1. **The push applies more than the runbook names** (read from source). Runbook `docs/plans/stage8-launch-runbook.md` step 3.3 names only the `20261122*` and `20261125*` files. `supabase db push --linked` applies every pending file in the directory: the five `20261126*` B9 RAG-forms migrations, and `20261126150000` if it is present. Ivan must decide whether B9 forms ship to hosted now, and the runbook must name every file. To ship only 20261122/20261125, the 20261126* files must not be in the directory at push time (inference: `db push` has no "up to version" option; check the CLI help).
2. **20261126150000 is unreviewed and is in the migrations directory** (read from source). Do not push until that file has its own review, or until it is out of the directory.
3. **20261125110000 L18-36 can fail on hosted only** (inference). A REVOKE by a non-owner only warns. The L28 self-check then raises if any trigger function in `public`/`app_private` is not owned by the migration role. The local replay cannot show this. Pre-flight Q4 must return 0 rows. If the push fails here, 20261122100000 to 20261125100000 are already committed. That is safe but partial: fix the owner and re-push.

### MINOR

- 20261122110000 L80/L84: the 300 s clock window for a speaker tick (inference).
- 20261125100000: HEIC and other image types are now rejected at the bucket; check the UI error copy.
- 20261126100000: no `organisation_id` on the form tables (pivot multi-tenancy rule; same pattern as the existing RAG tables).
- 20261126110000: the role is a caller-supplied string; `service_role` is the trust boundary.
- Several files use `create`/`drop` without `if exists` guards. The migration tracker makes this irrelevant unless someone applies a file by hand (CLAUDE.md already forbids `psql -f`).

### Irreversibility

- Nothing in the 11 files deletes or rewrites existing rows. Every change can be rolled back with a forward migration (see each file's rollback line).
- Audit events written by the new functions after go-live are permanent (rule 11). That is by design, not a migration risk.

---

## Pre-flight SQL (read-only, run on hosted before `db push`)

The role is assumed: `db push` runs as `postgres` on hosted (inference). Q4 uses that.

```sql
-- Q1 hosted head is exactly 20261121100000, nothing newer applied, and the history count matches the 179 local files <= that version
select max(version) as head,
       count(*) filter (where version > '20261121100000') as newer,
       count(*) as total
  from supabase_migrations.schema_migrations;
-- SAFE: head = 20261121100000, newer = 0, total = 179

-- Q2 the speaker policies 20261122110000 drops without IF EXISTS
select policyname from pg_policies
 where schemaname = 'public' and tablename = 'speaker_checkins'
   and policyname in ('speaker_checkins_org_member_insert','speaker_checkins_org_member_update');
-- SAFE: 2 rows

-- Q3 avatars bucket exists; new policy name free
select id, public, file_size_limit, allowed_mime_types from storage.buckets where id = 'avatars';
select count(*) from pg_policies where schemaname = 'storage' and tablename = 'objects' and policyname = 'avatars_self_read';
-- SAFE: 1 row (public = true); count = 0

-- Q4 trigger functions the migration role cannot revoke on
select p.oid::regprocedure, pg_get_userbyid(p.proowner) as owner
  from pg_proc p join pg_namespace n on n.oid = p.pronamespace
 where n.nspname in ('public','app_private')
   and p.prorettype = 'trigger'::regtype
   and not exists (select 1 from pg_depend d where d.objid = p.oid and d.deptype = 'e')
   and pg_get_userbyid(p.proowner) <> 'postgres';
-- SAFE: 0 rows

-- Q5 exact signatures that get REVOKEd or called
select to_regprocedure('public.compute_accreditation_credit(uuid, uuid, text[], public.event_accreditation_groups)') is not null as credit_fn,
       to_regprocedure('public.rag_can_read_version(uuid)') is not null as rag_read_fn,
       to_regprocedure('app_private.event_of_row(text, jsonb)') is not null as event_of_row,
       to_regprocedure('app_private.can_write_event(uuid, uuid)') is not null as can_write_event;
-- SAFE: all true (if event_of_row is false, look its signature up in 20261107100000 before deciding)

-- Q6 every column 20261125120000 grants on
select (select count(*) from information_schema.columns where table_schema='public' and table_name='users'
         and column_name in ('full_name','locale','timezone','preferred_name','display_language','first_name','last_name',
                             'salutation','phone','phone_country_code','country_code','avatar_url')) as users_cols,
       (select count(*) from information_schema.columns where table_schema='public' and table_name='credit_disputes'
         and column_name in ('ledger_entry_id','raised_by','reason')) as dispute_cols;
-- SAFE: users_cols = 12, dispute_cols = 3

-- Q7 constraint names 20261126100000 drops without IF EXISTS
select conrelid::regclass, conname from pg_constraint
 where conname in ('documents_family_check','processing_jobs_job_type_check','retrieval_traces_use_case_check');
-- SAFE: 3 rows, on public.documents, public.processing_jobs, public.retrieval_traces

-- Q8 nothing to be created already exists (no dashboard hand-applies)
select to_regclass('public.form_templates') as t1, to_regclass('public.form_fields') as t2,
       to_regclass('public.form_field_citations') as t3,
       to_regprocedure('app_private.can_run_door(uuid, uuid)') as f1,
       to_regprocedure('public.rate_limit_backoff(text)') as f2,
       to_regprocedure('public.rag_form_chain(uuid, boolean)') as f3,
       to_regprocedure('public.rag_link_form_revision(uuid, uuid, uuid, text)') as f4;
-- SAFE: all null
```

## Post-apply checks (read-only)

```sql
-- P1 history
select max(version) from supabase_migrations.schema_migrations;
-- EXPECT: 20261126140000 (or 20261126150000 if that reviewed file was included)

-- P2 door function + guard
select has_function_privilege('authenticated','app_private.can_run_door(uuid, uuid)','execute') as auth_door,     -- false
       has_function_privilege('authenticated','app_private.enforce_event_writer()','execute') as auth_guard; -- false
select policyname, qual from pg_policies where schemaname='public' and tablename='speaker_checkins'
   and policyname like 'speaker_checkins_org_member_%';   -- 2 rows, qual contains is_eventar_staff

-- P3 avatars
select file_size_limit, allowed_mime_types from storage.buckets where id='avatars';  -- 6291456, {image/jpeg,image/png,image/webp}
select policyname from pg_policies where schemaname='storage' and tablename='objects' and policyname like 'avatars_%' order by 1;
-- avatars_self_delete, avatars_self_read, avatars_self_update, avatars_self_write; no avatars_public_read

-- P4 trigger functions closed; credit fn closed
select count(*) from pg_proc p join pg_namespace n on n.oid=p.pronamespace
 where n.nspname in ('public','app_private') and p.prorettype='trigger'::regtype
   and (has_function_privilege('anon',p.oid,'EXECUTE') or has_function_privilege('authenticated',p.oid,'EXECUTE'))
   and not exists (select 1 from pg_depend d where d.objid=p.oid and d.deptype='e');                     -- 0
select has_function_privilege('authenticated',
  'public.compute_accreditation_credit(uuid, uuid, text[], public.event_accreditation_groups)','execute'); -- false

-- P5 column grants
select has_column_privilege('authenticated','public.users','deleted_at','UPDATE')            as a, -- false
       has_column_privilege('authenticated','public.users','pseudonymised_at','UPDATE')      as b, -- false
       has_column_privilege('authenticated','public.users','avatar_url','UPDATE')            as c, -- true
       has_column_privilege('authenticated','public.credit_disputes','status','INSERT')      as d, -- false
       has_column_privilege('authenticated','public.credit_disputes','reason','INSERT')      as e; -- true

-- P6 backoff
select has_function_privilege('service_role','public.rate_limit_backoff(text)','execute') as sr,  -- true
       has_function_privilege('anon','public.rate_limit_backoff(text)','execute') as anon;        -- false

-- P7 B9 forms tables: RLS on, no writes for API roles (rule 11)
select c.relname, c.relrowsecurity,
       has_table_privilege('service_role', c.oid, 'INSERT,UPDATE,DELETE,TRUNCATE') as sr_write,
       has_table_privilege('authenticated', c.oid, 'SELECT') as auth_read,
       has_table_privilege('anon', c.oid, 'SELECT') as anon_read
  from pg_class c where c.oid in ('public.form_templates'::regclass,'public.form_fields'::regclass,'public.form_field_citations'::regclass);
-- EXPECT per row: relrowsecurity true, sr_write false, auth_read true, anon_read false
select has_any_column_privilege('service_role','public.document_relationships','INSERT') as ins,  -- false
       has_table_privilege('service_role','public.document_relationships','DELETE') as del;      -- false

-- P8 B9 functions
select f, has_function_privilege('service_role', f, 'execute') as sr, has_function_privilege('authenticated', f, 'execute') as auth
  from unnest(array['public.rag_create_form_template(uuid, text, integer, text, text, jsonb, uuid, text)',
                    'public.rag_add_form_field_citation(uuid, uuid, text, text, uuid, text, text, text, uuid, text)',
                    'public.rag_review_form_item(text, uuid, text, uuid, text)',
                    'public.rag_approve_form_map(uuid, uuid, text)',
                    'public.rag_link_form_revision(uuid, uuid, uuid, text)',
                    'public.rag_citation_eligible(uuid, uuid)',
                    'public.rag_form_chain(uuid, boolean)']) f;
-- EXPECT: sr true / auth false for the first five; sr false / auth false for the last two
```

Rule 11 asks for a negative test with SQLSTATE 42501. That test writes, so it cannot run read-only on hosted. The local `tests/rls/rag_audited_table_writes.rls.test.ts` and the `scripts/ci/replay-and-verify.sh` grant gates are the proof for it.
