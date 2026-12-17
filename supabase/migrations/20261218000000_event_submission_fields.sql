-- Phase 1 (accreditation application): the event-level facts an accreditor's form asks for that no table held, and a
-- writer for occurrences. Design record: this session's brief + Ivan's rulings 2026-12-17 (occurrence writer RPC;
-- organiser = exactly one organized_by entry).
--
-- 1. events gains: delivery_mode, learning_objectives, co_organiser, sponsor, contact_{title,name,tel,fax,email},
--    submitter_{name,post,organisation}, attachments. All nullable (null = not answered). attachments is ONE column:
--    null = unanswered, the JSON string "none" = the organiser said there are none, a non-empty list = the files. A list
--    and "none" can not both be stored because there is one value (event_record_v1 allows the same two shapes).
-- 2. The new columns are NOT in authenticated's UPDATE allow-list. The only write path is set_event_submission_details():
--    SECURITY DEFINER, same-organisation (or eventar_staff), draft events only (UPD-01), one audit event written last
--    (payload = changed field names, never values: contact data is PII, Hard Rule 10).
-- 3. event_occurrences had no writer but the default-occurrence trigger, so every event had exactly one occurrence for
--    its whole window and per-session eligibility was inexpressible. add/update/remove_event_occurrence fill that gap:
--    organiser_admin owner or eventar_staff (the accreditation CRUD gate), draft events only, inside the event window,
--    never the last occurrence. Overlap, ordinal and points rules stay the table's own (EXCLUDE, UNIQUE, CHECK).
-- 4. FOUND, not asked for: moving a draft event's window left its single occurrence on the old dates (proved by an
--    UPDATE in a rolled-back transaction before this migration). events_sync_default_occurrence moves the occurrence only
--    when it is the sole one and still spans exactly the old window.
--
-- Operations: ALTER TABLE ADD COLUMN (no rewrite), function creates, one trigger. `supabase db push` runs this in one
-- transaction; the self-check at the end raises, and the push rolls back, if a piece did not land. Idempotent for the
-- functions; the columns use IF NOT EXISTS.
-- Rollback: supabase/rollbacks/20261218000000_event_submission_fields.down.sql (drops the trigger, functions, columns).

create or replace function app_private.text_ok(p text, p_max integer)
returns boolean language sql immutable as
$$ select p is null or (p = btrim(p) and length(p) between 1 and p_max and p !~ '[[:cntrl:]]') $$;

-- A JSON array of 1..p_max strings, each non-blank, trimmed, without control characters.
create or replace function app_private.text_list_ok(p jsonb, p_max integer)
returns boolean language sql immutable as
$$
  select jsonb_typeof(p) = 'array'
     and jsonb_array_length(p) between 1 and p_max
     and not exists (
       select 1 from jsonb_array_elements(p) e
        where jsonb_typeof(e) <> 'string' or not app_private.text_ok(e #>> '{}', 500)
     )
$$;

alter table public.events
  add column if not exists delivery_mode         text,
  add column if not exists learning_objectives   jsonb,
  add column if not exists co_organiser          text,
  add column if not exists sponsor               text,
  add column if not exists contact_title         text,
  add column if not exists contact_name          text,
  add column if not exists contact_tel           text,
  add column if not exists contact_fax           text,
  add column if not exists contact_email         text,
  add column if not exists submitter_name        text,
  add column if not exists submitter_post        text,
  add column if not exists submitter_organisation text,
  add column if not exists attachments           jsonb;

alter table public.events
  add constraint events_delivery_mode_check check (delivery_mode in ('online', 'face_to_face', 'hybrid')),
  add constraint events_learning_objectives_check check (learning_objectives is null or app_private.text_list_ok(learning_objectives, 10)),
  add constraint events_submission_text_check check (
    app_private.text_ok(co_organiser, 200) and app_private.text_ok(sponsor, 200)
    and app_private.text_ok(contact_title, 40) and app_private.text_ok(contact_name, 120)
    and app_private.text_ok(contact_tel, 60) and app_private.text_ok(contact_fax, 60)
    and app_private.text_ok(submitter_name, 120) and app_private.text_ok(submitter_post, 120)
    and app_private.text_ok(submitter_organisation, 200)),
  add constraint events_contact_email_check check (
    contact_email is null or (app_private.text_ok(contact_email, 200) and contact_email ~ '^[^@[:space:]]+@[^@[:space:]]+$')),
  add constraint events_attachments_check check (
    attachments is null or attachments = '"none"'::jsonb
    or (app_private.text_list_ok(attachments, 10) and not (attachments @> '["none"]'::jsonb)));  -- a list never carries the word 'none'

-- ---------------------------------------------------------------------------
-- set_event_submission_details
-- ---------------------------------------------------------------------------
create or replace function public.set_event_submission_details(
  p_event_id uuid,
  p_details jsonb,
  p_actor_override uuid default null
) returns public.events
language plpgsql security definer set search_path = public, pg_temp as $$
declare
  actor    public.staff%rowtype;
  v_row    public.events;
  v_org    uuid;
  v_status text;
  v_key    text;
  v_keys   constant text[] := array['delivery_mode', 'learning_objectives', 'co_organiser', 'sponsor', 'contact_title', 'contact_name',
                                    'contact_tel', 'contact_fax', 'contact_email', 'submitter_name', 'submitter_post',
                                    'submitter_organisation', 'attachments'];
  v_set    text[] := '{}';
begin
  actor := app_private.resolve_actor(p_actor_override, 'organiser_admin', 'organiser_member', 'eventar_staff');
  if p_details is null or jsonb_typeof(p_details) <> 'object' then
    raise exception 'set_event_submission_details: p_details must be a JSON object' using errcode = '22023';
  end if;
  for v_key in select jsonb_object_keys(p_details) loop
    if v_key <> all(v_keys) then
      raise exception 'set_event_submission_details: unknown field %', v_key using errcode = '22023';
    end if;
  end loop;

  select organisation_id, status into v_org, v_status
    from public.events where id = p_event_id and deleted_at is null for no key update;
  if not found then
    raise exception 'set_event_submission_details: event % not found', p_event_id using errcode = 'P0002';
  end if;
  if actor.role <> 'eventar_staff' and v_org is distinct from actor.organisation_id then
    raise exception 'set_event_submission_details: event % is not in your organisation', p_event_id using errcode = '42501';
  end if;
  if v_status <> 'draft' then
    raise exception 'event_not_draft: event % is % and its details cannot be edited yet', p_event_id, v_status using errcode = '22023';
  end if;

  -- An absent key leaves the column alone; a key present with null or '' clears it.
  update public.events e set
    delivery_mode          = case when p_details ? 'delivery_mode' then nullif(p_details->>'delivery_mode', '') else e.delivery_mode end,
    learning_objectives    = case when p_details ? 'learning_objectives' then nullif(p_details->'learning_objectives', 'null'::jsonb) else e.learning_objectives end,
    co_organiser           = case when p_details ? 'co_organiser' then nullif(p_details->>'co_organiser', '') else e.co_organiser end,
    sponsor                = case when p_details ? 'sponsor' then nullif(p_details->>'sponsor', '') else e.sponsor end,
    contact_title          = case when p_details ? 'contact_title' then nullif(p_details->>'contact_title', '') else e.contact_title end,
    contact_name           = case when p_details ? 'contact_name' then nullif(p_details->>'contact_name', '') else e.contact_name end,
    contact_tel            = case when p_details ? 'contact_tel' then nullif(p_details->>'contact_tel', '') else e.contact_tel end,
    contact_fax            = case when p_details ? 'contact_fax' then nullif(p_details->>'contact_fax', '') else e.contact_fax end,
    contact_email          = case when p_details ? 'contact_email' then nullif(p_details->>'contact_email', '') else e.contact_email end,
    submitter_name         = case when p_details ? 'submitter_name' then nullif(p_details->>'submitter_name', '') else e.submitter_name end,
    submitter_post         = case when p_details ? 'submitter_post' then nullif(p_details->>'submitter_post', '') else e.submitter_post end,
    submitter_organisation = case when p_details ? 'submitter_organisation' then nullif(p_details->>'submitter_organisation', '') else e.submitter_organisation end,
    attachments            = case when p_details ? 'attachments' then nullif(p_details->'attachments', 'null'::jsonb) else e.attachments end
  where e.id = p_event_id
  returning * into v_row;

  select coalesce(array_agg(k order by k), '{}') into v_set from jsonb_object_keys(p_details) k;
  -- last statement before commit (the audit chain holds an advisory lock until then)
  perform public.write_audit_event(
    p_event_type := 'event_submission_details_set', p_actor_user_id := auth.uid(), p_actor_role := actor.role,
    p_organisation_id := actor.organisation_id, p_subject_type := 'event', p_subject_id := p_event_id,
    p_payload := jsonb_build_object('fields', to_jsonb(v_set))
  );
  return v_row;
end;
$$;
revoke execute on function public.set_event_submission_details(uuid, jsonb, uuid) from public, anon;
grant execute on function public.set_event_submission_details(uuid, jsonb, uuid) to authenticated, service_role;

-- ---------------------------------------------------------------------------
-- Occurrence writers
-- ---------------------------------------------------------------------------
create or replace function app_private.occurrence_event_guard(p_fn text, p_event_id uuid, p_actor public.staff)
returns public.events language plpgsql security definer set search_path = public, pg_temp as $$
declare
  v_event public.events;
begin
  select * into v_event from public.events where id = p_event_id and deleted_at is null for update;
  if not found then
    raise exception '%: event % not found', p_fn, p_event_id using errcode = 'P0002';
  end if;
  if p_actor.role <> 'eventar_staff' and v_event.created_by is distinct from p_actor.id then
    raise exception '%: not the owner of event %', p_fn, p_event_id using errcode = '42501', detail = 'not_owner';
  end if;
  if v_event.status <> 'draft' then
    raise exception 'event_not_draft: event % is % and its occurrences cannot be edited yet', p_event_id, v_event.status using errcode = '22023';
  end if;
  return v_event;
end;
$$;
revoke all on function app_private.occurrence_event_guard(text, uuid, public.staff) from public, anon, authenticated;

create or replace function app_private.occurrence_window_check(p_fn text, p_event public.events, p_starts timestamptz, p_ends timestamptz)
returns void language plpgsql immutable as $$
begin
  if p_starts < p_event.start_time or p_ends > p_event.end_time then
    raise exception '%: the occurrence runs outside the event window', p_fn using errcode = '23514';
  end if;
end;
$$;
revoke all on function app_private.occurrence_window_check(text, public.events, timestamptz, timestamptz) from public, anon, authenticated;

create or replace function public.add_event_occurrence(
  p_event_id uuid, p_starts_at timestamptz, p_ends_at timestamptz,
  p_type text default 'session', p_points integer default 1, p_actor_override uuid default null
) returns public.event_occurrences
language plpgsql security definer set search_path = public, pg_temp as $$
declare
  actor   public.staff%rowtype;
  v_event public.events;
  v_row   public.event_occurrences;
begin
  actor := app_private.resolve_actor(p_actor_override, 'organiser_admin', 'eventar_staff');
  v_event := app_private.occurrence_event_guard('add_event_occurrence', p_event_id, actor);
  perform app_private.occurrence_window_check('add_event_occurrence', v_event, p_starts_at, p_ends_at);
  insert into public.event_occurrences (event_id, ordinal, occurrence_type, starts_at, ends_at, attendance_points)
  values (p_event_id, coalesce((select max(ordinal) from public.event_occurrences where event_id = p_event_id), 0) + 1,
          p_type, p_starts_at, p_ends_at, p_points)
  returning * into v_row;
  perform public.write_audit_event(
    p_event_type := 'event_occurrence_added', p_actor_user_id := auth.uid(), p_actor_role := actor.role,
    p_organisation_id := actor.organisation_id, p_subject_type := 'event_occurrence', p_subject_id := v_row.id,
    p_payload := jsonb_build_object('event_id', p_event_id, 'ordinal', v_row.ordinal, 'starts_at', p_starts_at, 'ends_at', p_ends_at,
                                    'occurrence_type', p_type, 'attendance_points', p_points)
  );
  return v_row;
end;
$$;

create or replace function public.update_event_occurrence(
  p_occurrence_id uuid, p_starts_at timestamptz, p_ends_at timestamptz,
  p_type text default 'session', p_points integer default 1, p_actor_override uuid default null
) returns public.event_occurrences
language plpgsql security definer set search_path = public, pg_temp as $$
declare
  actor   public.staff%rowtype;
  v_event public.events;
  v_row   public.event_occurrences;
  v_eid   uuid;
begin
  actor := app_private.resolve_actor(p_actor_override, 'organiser_admin', 'eventar_staff');
  select event_id into v_eid from public.event_occurrences where id = p_occurrence_id;
  if not found then
    raise exception 'update_event_occurrence: occurrence % not found', p_occurrence_id using errcode = 'P0002';
  end if;
  v_event := app_private.occurrence_event_guard('update_event_occurrence', v_eid, actor);
  perform app_private.occurrence_window_check('update_event_occurrence', v_event, p_starts_at, p_ends_at);
  update public.event_occurrences
     set starts_at = p_starts_at, ends_at = p_ends_at, occurrence_type = p_type, attendance_points = p_points
   where id = p_occurrence_id returning * into v_row;
  perform public.write_audit_event(
    p_event_type := 'event_occurrence_updated', p_actor_user_id := auth.uid(), p_actor_role := actor.role,
    p_organisation_id := actor.organisation_id, p_subject_type := 'event_occurrence', p_subject_id := p_occurrence_id,
    p_payload := jsonb_build_object('event_id', v_eid, 'starts_at', p_starts_at, 'ends_at', p_ends_at,
                                    'occurrence_type', p_type, 'attendance_points', p_points)
  );
  return v_row;
end;
$$;

create or replace function public.remove_event_occurrence(p_occurrence_id uuid, p_actor_override uuid default null)
returns void
language plpgsql security definer set search_path = public, pg_temp as $$
declare
  actor public.staff%rowtype;
  v_eid uuid;
begin
  actor := app_private.resolve_actor(p_actor_override, 'organiser_admin', 'eventar_staff');
  select event_id into v_eid from public.event_occurrences where id = p_occurrence_id;
  if not found then
    raise exception 'remove_event_occurrence: occurrence % not found', p_occurrence_id using errcode = 'P0002';
  end if;
  perform app_private.occurrence_event_guard('remove_event_occurrence', v_eid, actor);
  if (select count(*) from public.event_occurrences where event_id = v_eid) = 1 then
    raise exception 'event_needs_an_occurrence: event % would have none left', v_eid using errcode = '22023';
  end if;
  delete from public.event_occurrences where id = p_occurrence_id;  -- a linked occurrence is refused by its foreign key (23503)
  perform public.write_audit_event(
    p_event_type := 'event_occurrence_removed', p_actor_user_id := auth.uid(), p_actor_role := actor.role,
    p_organisation_id := actor.organisation_id, p_subject_type := 'event_occurrence', p_subject_id := p_occurrence_id,
    p_payload := jsonb_build_object('event_id', v_eid)
  );
end;
$$;

revoke execute on function public.add_event_occurrence(uuid, timestamptz, timestamptz, text, integer, uuid) from public, anon;
revoke execute on function public.update_event_occurrence(uuid, timestamptz, timestamptz, text, integer, uuid) from public, anon;
revoke execute on function public.remove_event_occurrence(uuid, uuid) from public, anon;
grant execute on function public.add_event_occurrence(uuid, timestamptz, timestamptz, text, integer, uuid) to authenticated, service_role;
grant execute on function public.update_event_occurrence(uuid, timestamptz, timestamptz, text, integer, uuid) to authenticated, service_role;
grant execute on function public.remove_event_occurrence(uuid, uuid) to authenticated, service_role;

-- ---------------------------------------------------------------------------
-- A moved event window carries its sole, still-whole occurrence with it
-- ---------------------------------------------------------------------------
create or replace function public.sync_default_occurrence()
returns trigger language plpgsql security definer set search_path = public, pg_temp as $$
begin
  if (select count(*) from public.event_occurrences where event_id = new.id) = 1 then
    update public.event_occurrences set starts_at = new.start_time, ends_at = new.end_time
     where event_id = new.id and starts_at = old.start_time and ends_at = old.end_time;
  end if;
  return null;
end;
$$;
revoke all on function public.sync_default_occurrence() from public, anon, authenticated;

create trigger events_sync_default_occurrence
  after update of start_time, end_time on public.events
  for each row when (old.start_time is distinct from new.start_time or old.end_time is distinct from new.end_time)
  execute function public.sync_default_occurrence();

-- ---------------------------------------------------------------------------
-- Self-check: grants and write paths landed as designed
-- ---------------------------------------------------------------------------
do $$
declare
  f text;
  c text;
begin
  foreach f in array array['public.set_event_submission_details(uuid,jsonb,uuid)', 'public.add_event_occurrence(uuid,timestamptz,timestamptz,text,integer,uuid)',
                           'public.update_event_occurrence(uuid,timestamptz,timestamptz,text,integer,uuid)', 'public.remove_event_occurrence(uuid,uuid)'] loop
    if has_function_privilege('anon', f::regprocedure, 'EXECUTE') or has_function_privilege('public', f::regprocedure, 'EXECUTE') then
      raise exception 'self-check: anon or PUBLIC can execute %', f;
    end if;
    if not has_function_privilege('authenticated', f::regprocedure, 'EXECUTE') then
      raise exception 'self-check: authenticated cannot execute %', f;
    end if;
  end loop;
  foreach c in array array['delivery_mode', 'learning_objectives', 'co_organiser', 'sponsor', 'contact_title', 'contact_name', 'contact_tel', 'contact_fax',
                           'contact_email', 'submitter_name', 'submitter_post', 'submitter_organisation', 'attachments'] loop
    if has_column_privilege('authenticated', 'public.events', c, 'UPDATE') then
      raise exception 'self-check: authenticated can write events.% directly', c;
    end if;
  end loop;
end $$;
