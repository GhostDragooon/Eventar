-- Application details (the 13 submission columns) stay editable after the event is published: an organiser finds a wrong contact or objective after
-- publishing, and the accreditation form is built from these values. completed and cancelled events are locked; there is no archive status.
-- The audit entry now names the columns that actually changed (old vs new), never values, so lineage cites the true last writer. A snapshot taken
-- before the edit is not touched: drift compares the live record with it and names the changed fields.
-- Rollback: supabase/rollbacks/20261218050000_submission_details_after_publish.down.sql

CREATE OR REPLACE FUNCTION app_private.write_submission_details(p_event_id uuid, p_details jsonb)
 RETURNS text[]
 LANGUAGE plpgsql
 SECURITY DEFINER
 SET search_path TO 'public', 'pg_temp'
AS $function$
declare
  v_keys constant text[] := array['delivery_mode', 'learning_objectives', 'co_organiser', 'sponsor', 'contact_title', 'contact_name',
                                  'contact_tel', 'contact_fax', 'contact_email', 'submitter_name', 'submitter_post',
                                  'submitter_organisation', 'attachments'];
  v_key  text;
  v_old  jsonb;
  v_new  jsonb;
  v_org  uuid;
  v_status text;
  v_role text;
  v_staff_org uuid;
begin
  if p_details is null or jsonb_typeof(p_details) <> 'object' then
    raise exception 'submission details must be a JSON object' using errcode = '22023';
  end if;
  for v_key in select jsonb_object_keys(p_details) loop
    if v_key <> all(v_keys) then
      raise exception 'unknown submission field %', v_key using errcode = '22023';
    end if;
  end loop;
  select organisation_id, status into v_org, v_status from public.events where id = p_event_id and deleted_at is null for no key update;
  if not found then
    raise exception 'submission details: event % not found', p_event_id using errcode = 'P0002';
  end if;
  if auth.role() is distinct from 'service_role' then
    select role, organisation_id into v_role, v_staff_org from public.staff where id = app_private.current_staff_id();
    if v_role is null or v_role not in ('organiser_admin', 'organiser_member', 'eventar_staff')
       or (v_role <> 'eventar_staff' and v_staff_org is distinct from v_org) then
      raise exception 'submission details: not allowed to edit event %', p_event_id using errcode = '42501';
    end if;
  end if;
  if v_status not in ('draft', 'published') then
    raise exception 'event_locked: event % is % and its application details can no longer be edited', p_event_id, v_status using errcode = '22023';
  end if;
  select to_jsonb(e) into v_old from public.events e where e.id = p_event_id;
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
  ;
  select to_jsonb(e) into v_new from public.events e where e.id = p_event_id;
  return coalesce((select array_agg(k order by k) from unnest(v_keys) k where v_old->k is distinct from v_new->k), '{}');
end;
$function$;


CREATE OR REPLACE FUNCTION public.set_event_submission_details(p_event_id uuid, p_details jsonb, p_actor_override uuid DEFAULT NULL::uuid)
 RETURNS events
 LANGUAGE plpgsql
 SECURITY DEFINER
 SET search_path TO 'public', 'pg_temp'
AS $function$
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
  v_changed text[];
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
  if v_status not in ('draft', 'published') then
    raise exception 'event_locked: event % is % and its application details can no longer be edited', p_event_id, v_status using errcode = '22023';
  end if;

  v_row := null;
  v_changed := app_private.write_submission_details(p_event_id, p_details);
  select * into v_row from public.events where id = p_event_id;

  -- last statement before commit (the audit chain holds an advisory lock until then)
  perform public.write_audit_event(
    p_event_type := 'event_submission_details_set', p_actor_user_id := auth.uid(), p_actor_role := actor.role,
    p_organisation_id := actor.organisation_id, p_subject_type := 'event', p_subject_id := p_event_id,
    p_payload := jsonb_build_object('fields', to_jsonb(v_changed))
  );
  return v_row;
end;
$function$;
