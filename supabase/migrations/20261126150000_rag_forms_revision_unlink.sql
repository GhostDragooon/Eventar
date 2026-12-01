-- B9-F1-A: undo a wrong form revision link (Ivan, 2026-12-01: "Yes, add unlink").
-- The link row is removed; the audit event keeps it, with the reason. Maps that the link retired stay
-- 'superseded': staff create and approve a new map. Takes the same lock as link and approval.

create function public.rag_unlink_form_revision(
  p_superseded_template_id uuid, p_reason text,
  p_actor uuid default null, p_actor_role text default 'system')
returns uuid[] language plpgsql security definer set search_path to 'public', 'pg_temp' as $$
declare
  v_old     public.documents%rowtype;
  v_ids     uuid[];
  v_removed jsonb;
  v_new     uuid;
begin
  if p_actor is null or p_actor_role is distinct from 'eventar_staff' then
    raise exception 'unlinking needs an eventar_staff actor' using errcode = '22023';
  end if;
  if coalesce(p_reason, '') !~ '\S' then
    raise exception 'unlinking needs a reason' using errcode = '22023';
  end if;
  perform pg_advisory_xact_lock(hashtext('rag_form_revisions'));
  select d.* into v_old from public.form_templates t
    join public.document_versions v on v.id = t.document_version_id
    join public.documents d on d.id = v.document_id
   where t.id = p_superseded_template_id;
  if not found then
    raise exception 'template not found' using errcode = '22023';
  end if;

  -- A form has at most one revision (rag_link_form_revision), so the replaced form names the link.
  with removed as (
    delete from public.document_relationships r
     using public.document_versions n, public.document_versions o
     where r.relationship_type = 'supersedes'
       and n.id = r.source_document_version_id and o.id = r.target_document_version_id
       and o.document_id = v_old.id and n.document_id <> o.document_id
    returning r.id, r.source_document_version_id, r.target_document_version_id)
  select array_agg(id),
         jsonb_agg(jsonb_build_object('relationship_id', id,
           'source_document_version_id', source_document_version_id,
           'target_document_version_id', target_document_version_id)),
         (array_agg(source_document_version_id))[1]
    into v_ids, v_removed, v_new
    from removed;
  if v_ids is null then
    raise exception 'the form has no revision to unlink' using errcode = '22023';
  end if;

  perform public.write_audit_event('rag_form_revision_unlinked', p_actor, p_actor_role, v_old.owner_organisation_id,
    'document_version', v_new,
    jsonb_build_object('superseded_template_id', p_superseded_template_id, 'reason', p_reason, 'removed', v_removed));
  return v_ids;
end $$;

revoke all on function public.rag_unlink_form_revision(uuid, text, uuid, text) from public, anon, authenticated;
grant execute on function public.rag_unlink_form_revision(uuid, text, uuid, text) to service_role;

do $$
begin
  if has_function_privilege('anon', 'public.rag_unlink_form_revision(uuid, text, uuid, text)', 'execute')
     or has_function_privilege('authenticated', 'public.rag_unlink_form_revision(uuid, text, uuid, text)', 'execute')
     or not has_function_privilege('service_role', 'public.rag_unlink_form_revision(uuid, text, uuid, text)', 'execute') then
    raise exception 'rag_unlink_form_revision: execute must be service_role only';
  end if;
end $$;
