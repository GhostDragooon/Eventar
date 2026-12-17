-- The older create/edit RPCs wrote no audit entry, so title, venue, organiser, window and agenda had no lineage record.
-- create_event_with_blocks and update_event_with_blocks now end with one audit event (event_created / event_details_updated):
-- payload = {fields: changed tracked column names, block_ids: blocks written}. No values (Rule 10); the row itself holds them.
-- Rows saved before this migration have no such entry; the mapper reports "no audit record" for them and invents nothing.
-- The two functions stay SECURITY INVOKER (their authority is unchanged). authenticated can not execute write_audit_event,
-- so a definer helper app_private.audit_event_save writes the entry; it checks the event is in the caller's organisation.
-- Audit is the last statement before commit, except that create-with-publish ends with publish_event's own audit.
-- Bodies below are the live definitions (pg_get_functiondef) plus only the audit lines.
-- Rollback: supabase/rollbacks/20261218010000_event_save_audit.down.sql (restores both bodies verbatim, drops the helper).

create or replace function app_private.audit_event_save(p_type text, p_event_id uuid, p_fields text[], p_block_ids uuid[])
returns void language plpgsql security definer set search_path = public, pg_temp as $$
declare
  v_org  uuid;
  v_role text;
begin
  select organisation_id into v_org from public.events where id = p_event_id;
  if v_org is null then
    raise exception 'audit_event_save: event % not found', p_event_id using errcode = 'P0002';
  end if;
  if auth.role() is distinct from 'service_role' and v_org is distinct from app_private.current_staff_org_id() then
    raise exception 'audit_event_save: event % is not in your organisation', p_event_id using errcode = '42501';
  end if;
  select role into v_role from public.staff where id = app_private.current_staff_id();
  perform public.write_audit_event(p_type, auth.uid(), v_role, v_org, 'event', p_event_id,
    jsonb_build_object('fields', to_jsonb(p_fields), 'block_ids', to_jsonb(p_block_ids)));
end;
$$;
revoke execute on function app_private.audit_event_save(text, uuid, text[], uuid[]) from public, anon;
grant execute on function app_private.audit_event_save(text, uuid, text[], uuid[]) to authenticated, service_role;

CREATE OR REPLACE FUNCTION public.create_event_with_blocks(event_input jsonb, blocks_input jsonb)
 RETURNS uuid
 LANGUAGE plpgsql
 SET search_path TO 'public', 'pg_temp'
AS $function$
declare
  new_event_id uuid;
  block jsonb;
  creator uuid;
  requested_status text;
  v_blocks uuid[];
begin
  creator := coalesce(
    app_private.current_staff_id(),
    case when auth.role() = 'service_role'
         then nullif(event_input->>'created_by','')::uuid
         else null end
  );
  if creator is null then
    raise exception 'no staff identity for create_event_with_blocks';
  end if;

  requested_status := coalesce(event_input->>'status', 'draft');
  if requested_status not in ('draft', 'published') then
    raise exception 'create_event_with_blocks: status % is not creatable (draft or published only)',
      requested_status using errcode = '22023';
  end if;

  insert into public.events (
    title, topic, description, max_attendees,
    start_time, end_time, timezone,
    venue_name, venue_address, city, region, country, latitude, longitude,
    hosted_by, organized_by,
    hero_image_url,
    registration_open_at, registration_close_at,
    category,
    format,
    checkin_modes,
    created_by
  ) values (
    event_input->>'title',
    event_input->>'topic',
    event_input->>'description',
    nullif(event_input->>'max_attendees','')::int,
    (event_input->>'start_time')::timestamptz,
    (event_input->>'end_time')::timestamptz,
    event_input->>'timezone',
    event_input->>'venue_name',
    event_input->>'venue_address',
    event_input->>'city',
    event_input->>'region',
    event_input->>'country',
    (event_input->>'latitude')::double precision,
    (event_input->>'longitude')::double precision,
    coalesce(event_input->'hosted_by',    '[]'::jsonb),
    coalesce(event_input->'organized_by', '[]'::jsonb),
    nullif(event_input->>'hero_image_url',''),
    nullif(event_input->>'registration_open_at','')::timestamptz,
    nullif(event_input->>'registration_close_at','')::timestamptz,
    nullif(event_input->>'category',''),
    nullif(event_input->>'format',''),
    coalesce(event_input->'checkin_modes', '{"staff": true, "self_serve": false}'::jsonb),
    creator
  )
  returning id into new_event_id;

  for block in select * from jsonb_array_elements(blocks_input)
  loop
    insert into public.agenda_blocks (
      event_id, start_time, end_time, kind, title, host, topics, notes, display_order,
      sponsored, sponsor_name
    ) values (
      new_event_id,
      (block->>'start_time')::timestamptz,
      (block->>'end_time')::timestamptz,
      block->>'kind',
      block->>'title',
      block->>'host',
      coalesce(block->'topics', '[]'::jsonb),
      block->>'notes',
      coalesce((block->>'display_order')::int, 0),
      coalesce((block->>'sponsored')::boolean, false),
      nullif(block->>'sponsor_name','')
    );
  end loop;

  select coalesce(array_agg(id order by display_order), '{}') into v_blocks from public.agenda_blocks where event_id = new_event_id;
  perform app_private.audit_event_save('event_created', new_event_id,
    array['end_time', 'organized_by', 'start_time', 'title', 'venue_address', 'venue_name'], v_blocks);

  -- LAST, so the audit insert publish_event() ends with is the last statement
  -- before commit (the chain trigger holds pg_advisory_xact_lock to commit).
  if requested_status = 'published' then
    perform public.publish_event(new_event_id, creator);
  end if;

  return new_event_id;
end;
$function$;

CREATE OR REPLACE FUNCTION public.update_event_with_blocks(event_id_input uuid, event_input jsonb, blocks_input jsonb)
 RETURNS jsonb
 LANGUAGE plpgsql
 SET search_path TO 'public', 'pg_temp'
AS $function$
declare
  v_event_org uuid;
  v_status    text;
  v_rows      integer;
  v_idx       integer := 0;
  v_ids       uuid[]  := '{}';
  v_id        uuid;
  v_gone      record;
  block       jsonb;
  v_out       uuid[]  := '{}';
  v_old       public.events;
  v_fields    text[]  := '{}';
begin
  if blocks_input is null or jsonb_typeof(blocks_input) <> 'array' then
    raise exception 'blocks_input must be a jsonb array' using errcode = '22023';
  end if;

  select organisation_id into v_event_org
  from public.events
  where id = event_id_input;

  if v_event_org is null then
    raise exception 'event % not found or not visible', event_id_input;
  end if;
  if auth.role() is distinct from 'service_role'
     and v_event_org is distinct from app_private.current_staff_org_id() then
    raise exception 'update_event_with_blocks: event % is not in your organisation', event_id_input
      using errcode = '42501';
  end if;

  -- Row lock: publish_event updates this row (a FOR NO KEY UPDATE lock too), so it waits for this save to commit and
  -- a publish can no longer slip in between the status read below and the writes after it. A soft-deleted event is
  -- gone for everyone, as on the public path. NO KEY UPDATE, not UPDATE: foreign-key checks on events(id) take KEY SHARE
  -- and must not wait for a save.
  select status into v_status from public.events where id = event_id_input and deleted_at is null for no key update;
  if not found then
    raise exception 'event % not found or not visible', event_id_input;
  end if;
  if v_status <> 'draft' then
    raise exception 'event_not_draft: event % is % and its details cannot be edited yet', event_id_input, v_status
      using errcode = '22023';
  end if;

  select * into v_old from public.events where id = event_id_input;

  update public.events set
    title          = event_input->>'title',
    topic          = nullif(event_input->>'topic',''),
    description    = nullif(event_input->>'description',''),
    max_attendees  = nullif(event_input->>'max_attendees','')::int,
    start_time     = (event_input->>'start_time')::timestamptz,
    end_time       = (event_input->>'end_time')::timestamptz,
    timezone       = event_input->>'timezone',
    venue_name     = event_input->>'venue_name',
    venue_address  = nullif(event_input->>'venue_address',''),
    city           = event_input->>'city',
    region         = nullif(event_input->>'region',''),
    country        = event_input->>'country',
    latitude       = (event_input->>'latitude')::double precision,
    longitude      = (event_input->>'longitude')::double precision,
    hosted_by      = coalesce(event_input->'hosted_by',    '[]'::jsonb),
    organized_by   = coalesce(event_input->'organized_by', '[]'::jsonb),
    hero_image_url = nullif(event_input->>'hero_image_url',''),
    registration_open_at  = nullif(event_input->>'registration_open_at','')::timestamptz,
    registration_close_at = nullif(event_input->>'registration_close_at','')::timestamptz,
    category       = nullif(event_input->>'category',''),
    format         = nullif(event_input->>'format',''),
    checkin_modes  = coalesce(event_input->'checkin_modes', checkin_modes)
  where id = event_id_input and status = 'draft';
  get diagnostics v_rows = row_count;
  if v_rows <> 1 then
    raise exception 'update_event_with_blocks: event % was not updated (it changed state, or it is not yours to edit)', event_id_input
      using errcode = '22023';
  end if;

  -- Block ids named in the payload must be this event's own blocks, once each.
  for block in select * from jsonb_array_elements(blocks_input)
  loop
    v_id := nullif(block->>'id','')::uuid;
    if v_id is not null then
      if v_id = any(v_ids) then
        raise exception 'update_event_with_blocks: block % appears twice in the payload', v_id using errcode = '22023';
      end if;
      if not exists (select 1 from public.agenda_blocks where id = v_id and event_id = event_id_input) then
        raise exception 'update_event_with_blocks: block % is not part of event %', v_id, event_id_input
          using errcode = '22023';
      end if;
      v_ids := v_ids || v_id;
    end if;
  end loop;

  -- A block left out of the payload is removed, unless a survey answer points at it.
  for v_gone in select id, title from public.agenda_blocks where event_id = event_id_input and id <> all(v_ids)
  loop
    if app_private.block_has_survey_answers(v_gone.id) then
      raise exception 'block_has_survey_answers: %', v_gone.title using errcode = '22023';
    end if;
    delete from public.agenda_blocks where id = v_gone.id;
  end loop;

  for block in select * from jsonb_array_elements(blocks_input)
  loop
    v_id := nullif(block->>'id','')::uuid;
    if v_id is not null then
      update public.agenda_blocks set
        start_time    = (block->>'start_time')::timestamptz,
        end_time      = (block->>'end_time')::timestamptz,
        kind          = block->>'kind',
        title         = block->>'title',
        host          = block->>'host',
        topics        = case when jsonb_typeof(block->'topics') = 'array' then block->'topics' else '[]'::jsonb end,
        notes         = block->>'notes',
        display_order = v_idx,
        sponsored     = coalesce((block->>'sponsored')::boolean, false),
        sponsor_name  = nullif(block->>'sponsor_name','')
      where id = v_id and event_id = event_id_input;
    else
      insert into public.agenda_blocks (
        event_id, start_time, end_time, kind, title, host, topics, notes, display_order,
        sponsored, sponsor_name
      ) values (
        event_id_input,
        (block->>'start_time')::timestamptz,
        (block->>'end_time')::timestamptz,
        block->>'kind',
        block->>'title',
        block->>'host',
        case when jsonb_typeof(block->'topics') = 'array' then block->'topics' else '[]'::jsonb end,
        block->>'notes',
        v_idx,
        coalesce((block->>'sponsored')::boolean, false),
        nullif(block->>'sponsor_name','')
      ) returning id into v_id;
    end if;
    v_out := v_out || v_id;
    v_idx := v_idx + 1;
  end loop;

  -- Audit last: which tracked columns this save changed, and which blocks it wrote (names and ids, never values).
  select coalesce(array_agg(f order by f), '{}') into v_fields from (
    select 'title' f from public.events e where e.id = event_id_input and e.title is distinct from v_old.title
    union all select 'venue_name' from public.events e where e.id = event_id_input and e.venue_name is distinct from v_old.venue_name
    union all select 'venue_address' from public.events e where e.id = event_id_input and e.venue_address is distinct from v_old.venue_address
    union all select 'organized_by' from public.events e where e.id = event_id_input and e.organized_by is distinct from v_old.organized_by
    union all select 'start_time' from public.events e where e.id = event_id_input and e.start_time is distinct from v_old.start_time
    union all select 'end_time' from public.events e where e.id = event_id_input and e.end_time is distinct from v_old.end_time
  ) t;
  perform app_private.audit_event_save('event_details_updated', event_id_input, v_fields, v_out);

  return jsonb_build_object('event_id', event_id_input, 'block_ids', to_jsonb(v_out));
end;
$function$;

do $$
begin
  if position('audit_event_save' in pg_get_functiondef('public.create_event_with_blocks(jsonb,jsonb)'::regprocedure)) = 0
     or position('audit_event_save' in pg_get_functiondef('public.update_event_with_blocks(uuid,jsonb,jsonb)'::regprocedure)) = 0 then
    raise exception 'self-check: an RPC does not call audit_event_save';
  end if;
  if not has_function_privilege('authenticated', 'public.update_event_with_blocks(uuid,jsonb,jsonb)', 'execute')
     or not has_function_privilege('authenticated', 'public.create_event_with_blocks(jsonb,jsonb)', 'execute') then
    raise exception 'self-check: an RPC lost execute for authenticated';
  end if;
end $$;
