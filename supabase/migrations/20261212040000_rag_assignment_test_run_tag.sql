-- B9 Stage 4 follow-up (Ivan 2026-12-11, test option (a)). The pytest integration tests pause any open
-- global_authority assignment and restore it afterwards. Each pause or restore writes an audit event; the new
-- optional p_test_run puts {"test_run": <id>} into that event's payload, so test events can be told apart.
-- Same bodies otherwise. Grants unchanged: service_role only.

drop function public.rag_assign_retrieval_index(text, uuid, text, uuid, uuid, text);
drop function public.rag_close_retrieval_index_assignment(text, uuid, text, uuid, text);

create function public.rag_assign_retrieval_index(p_scope_type text, p_organisation_id uuid, p_document_family text, p_embedding_index_id uuid, p_actor uuid DEFAULT NULL::uuid, p_actor_role text DEFAULT 'system'::text, p_test_run text DEFAULT NULL::text)
 RETURNS uuid
 LANGUAGE plpgsql
 SECURITY DEFINER
 SET search_path TO 'public', 'pg_temp'
AS $function$
declare
  v_status   text;
  v_previous uuid;
  v_id       uuid;
begin
  select status into v_status from public.embedding_indexes where id = p_embedding_index_id for update;
  if not found or v_status not in ('approved','active') then
    raise exception 'index must be approved or active' using errcode = '22023';
  end if;

  update public.retrieval_index_assignments
     set effective_to = now()
   where scope_type = p_scope_type
     and organisation_id is not distinct from p_organisation_id
     and document_family = p_document_family
     and effective_to is null
  returning active_embedding_index_id into v_previous;

  insert into public.retrieval_index_assignments
    (scope_type, organisation_id, document_family, active_embedding_index_id, approved_by)
  values (p_scope_type, p_organisation_id, p_document_family, p_embedding_index_id, p_actor)
  returning id into v_id;

  if v_status = 'approved' then
    update public.embedding_indexes set status = 'active', activated_at = now() where id = p_embedding_index_id;
  end if;

  perform public.write_audit_event('rag_index_assigned', p_actor, p_actor_role, p_organisation_id,
    'retrieval_index_assignment', v_id,
    jsonb_build_object('embedding_index_id', p_embedding_index_id, 'previous_embedding_index_id', v_previous,
                       'scope_type', p_scope_type, 'document_family', p_document_family)
    || case when p_test_run is null then '{}'::jsonb else jsonb_build_object('test_run', p_test_run) end);
  return v_id;
end $function$

;

create function public.rag_close_retrieval_index_assignment(p_scope_type text, p_organisation_id uuid, p_document_family text, p_actor uuid DEFAULT NULL::uuid, p_actor_role text DEFAULT 'system'::text, p_test_run text DEFAULT NULL::text)
 RETURNS uuid
 LANGUAGE plpgsql
 SECURITY DEFINER
 SET search_path TO 'public', 'pg_temp'
AS $function$
declare
  v_id    uuid;
  v_index uuid;
begin
  update public.retrieval_index_assignments
     set effective_to = now()
   where scope_type = p_scope_type
     and organisation_id is not distinct from p_organisation_id
     and document_family = p_document_family
     and effective_to is null
  returning id, active_embedding_index_id into v_id, v_index;
  if v_id is null then
    raise exception 'no open assignment' using errcode = 'P0002';
  end if;

  perform public.write_audit_event('rag_index_assignment_closed', p_actor, p_actor_role, p_organisation_id,
    'retrieval_index_assignment', v_id,
    jsonb_build_object('embedding_index_id', v_index, 'scope_type', p_scope_type,
                       'document_family', p_document_family)
    || case when p_test_run is null then '{}'::jsonb else jsonb_build_object('test_run', p_test_run) end);
  return v_id;
end $function$

;

revoke all on function public.rag_assign_retrieval_index(text, uuid, text, uuid, uuid, text, text) from public, anon, authenticated;
grant execute on function public.rag_assign_retrieval_index(text, uuid, text, uuid, uuid, text, text) to service_role;
revoke all on function public.rag_close_retrieval_index_assignment(text, uuid, text, uuid, text, text) from public, anon, authenticated;
grant execute on function public.rag_close_retrieval_index_assignment(text, uuid, text, uuid, text, text) to service_role;

-- Self-check (fails the replay if grants drift), same loop as 20261117170000.
do $$
declare
  f text;
begin
  foreach f in array array[
    'public.rag_assign_retrieval_index(text, uuid, text, uuid, uuid, text, text)',
    'public.rag_close_retrieval_index_assignment(text, uuid, text, uuid, text, text)'] loop
    if has_function_privilege('anon', f, 'execute')
       or has_function_privilege('authenticated', f, 'execute')
       or not has_function_privilege('service_role', f, 'execute') then
      raise exception 'B9 grant check: wrong execute privilege on %', f;
    end if;
  end loop;
end $$;

notify pgrst, 'reload schema';
