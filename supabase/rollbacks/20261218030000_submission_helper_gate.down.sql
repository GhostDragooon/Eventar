-- Rollback of 20261218030000: restores the ungated helper (not recommended: any signed-in role could write any event's submission columns).
begin;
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
begin
  if p_details is null or jsonb_typeof(p_details) <> 'object' then
    raise exception 'submission details must be a JSON object' using errcode = '22023';
  end if;
  for v_key in select jsonb_object_keys(p_details) loop
    if v_key <> all(v_keys) then
      raise exception 'unknown submission field %', v_key using errcode = '22023';
    end if;
  end loop;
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
commit;
