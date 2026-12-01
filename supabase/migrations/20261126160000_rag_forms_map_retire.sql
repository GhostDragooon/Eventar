-- B9-F1-A: retire an approved form map, for a revision that was withdrawn (Ivan, 2026-12-01: "Yes, after commit").
-- The map becomes 'superseded'; hash and approver stay on the row. No blocking rule changes: to restore the
-- replaced form, staff retire, then unlink, then approve a new map on the old form.
-- Retiring does not record a withdrawal: while the document version stays approved, a new map can be approved.

create function public.rag_retire_form_map(
  p_template_id uuid, p_reason text,
  p_actor uuid default null, p_actor_role text default 'system')
returns void language plpgsql security definer set search_path to 'public', 'pg_temp' as $$
declare
  v_t   public.form_templates%rowtype;
  v_org uuid;
begin
  if p_actor is null or p_actor_role is distinct from 'eventar_staff' then
    raise exception 'retiring needs an eventar_staff actor' using errcode = '22023';
  end if;
  if coalesce(p_reason, '') !~ '\S' then
    raise exception 'retiring needs a reason' using errcode = '22023';
  end if;
  -- Same lock as approval, link and unlink.
  perform pg_advisory_xact_lock(hashtext('rag_form_revisions'));
  select d.owner_organisation_id into v_org
    from public.form_templates t
    join public.document_versions v on v.id = t.document_version_id
    join public.documents d on d.id = v.document_id
   where t.id = p_template_id;
  if not found then
    raise exception 'template not found' using errcode = '22023';
  end if;

  update public.form_templates set map_status = 'superseded'
   where id = p_template_id and map_status = 'approved'
  returning * into v_t;
  if not found then
    raise exception 'template map is not approved' using errcode = '22023';
  end if;

  perform public.write_audit_event('rag_form_map_retired', p_actor, p_actor_role, v_org,
    'form_template', p_template_id,
    jsonb_build_object('document_version_id', v_t.document_version_id, 'map_version', v_t.map_version,
                       'map_sha256', encode(v_t.map_sha256, 'hex'), 'reason', p_reason));
end $$;

revoke all on function public.rag_retire_form_map(uuid, text, uuid, text) from public, anon, authenticated;
grant execute on function public.rag_retire_form_map(uuid, text, uuid, text) to service_role;

do $$
begin
  if has_function_privilege('anon', 'public.rag_retire_form_map(uuid, text, uuid, text)', 'execute')
     or has_function_privilege('authenticated', 'public.rag_retire_form_map(uuid, text, uuid, text)', 'execute')
     or not has_function_privilege('service_role', 'public.rag_retire_form_map(uuid, text, uuid, text)', 'execute') then
    raise exception 'rag_retire_form_map: execute must be service_role only';
  end if;
end $$;
