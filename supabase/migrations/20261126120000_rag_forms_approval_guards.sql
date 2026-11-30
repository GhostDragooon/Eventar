-- B9 forms: close three approval holes in rag_approve_form_map (Ivan, 2026-11-30).
-- It approved (a) an older draft after a newer map version, (b) a draft on a superseded,
-- withdrawn or out-of-effect template version, (c) a map whose cited chunk text had changed.
-- For (c), rag_add_form_field_citation now stores the hash of the chunk text it quoted,
-- not a copy of chunks.content_sha256: a column that disagrees with its text could
-- otherwise block every approval, or let a later rewrite through.
-- Rollback: re-create both functions from 20261126110000_rag_forms_definer_functions.sql.

create or replace function public.rag_add_form_field_citation(
  p_field_id uuid, p_chunk_id uuid, p_quote text, p_proposed_by_kind text,
  p_retrieval_query_id uuid default null, p_model_id text default null,
  p_model_revision text default null, p_prompt_version text default null,
  p_actor uuid default null, p_actor_role text default 'system')
returns uuid language plpgsql security definer set search_path to 'public', 'pg_temp' as $$
declare
  v_id       uuid;
  v_org      uuid;
  v_template uuid;
  v_status   text;
  v_chunk    public.chunks%rowtype;
begin
  select template_id into v_template from public.form_fields where id = p_field_id;
  if not found then
    raise exception 'field not found' using errcode = '22023';
  end if;
  select map_status into v_status from public.form_templates where id = v_template for update;
  if v_status <> 'draft' then
    raise exception 'template map is not a draft' using errcode = '22023';
  end if;
  if not public.rag_citation_eligible(v_template, p_chunk_id) then
    raise exception 'chunk is not an eligible source for this template' using errcode = '22023';
  end if;
  select * into v_chunk from public.chunks where id = p_chunk_id;
  if p_quote is null or strpos(v_chunk.text, p_quote) = 0 then
    raise exception 'quote is not verbatim in the chunk' using errcode = '22023';
  end if;

  insert into public.form_field_citations (field_id, chunk_id, quote, source_location, content_sha256,
    retrieval_query_id, proposed_by_kind, model_id, model_revision, prompt_version, created_by)
  values (p_field_id, p_chunk_id, p_quote,
    jsonb_build_object('document_version_id', v_chunk.document_version_id,
      'section_path', to_jsonb(v_chunk.section_path), 'page_start', v_chunk.page_start,
      'page_end', v_chunk.page_end, 'location', v_chunk.location),
    sha256(convert_to(v_chunk.text, 'UTF8')), p_retrieval_query_id, p_proposed_by_kind,
    p_model_id, p_model_revision, p_prompt_version, p_actor)
  returning id into v_id;

  select d.owner_organisation_id into v_org
    from public.form_templates t
    join public.document_versions v on v.id = t.document_version_id
    join public.documents d on d.id = v.document_id
   where t.id = v_template;

  perform public.write_audit_event('rag_form_citation_added', p_actor, p_actor_role, v_org,
    'form_field_citation', v_id,
    jsonb_build_object('field_id', p_field_id, 'chunk_id', p_chunk_id, 'proposed_by_kind', p_proposed_by_kind));
  return v_id;
end $$;

create or replace function public.rag_approve_form_map(
  p_template_id uuid, p_actor uuid default null, p_actor_role text default 'system')
returns text language plpgsql security definer set search_path to 'public', 'pg_temp' as $$
declare
  v_t        public.form_templates%rowtype;
  v_doc      uuid;
  v_org      uuid;
  v_review   text;
  v_previous uuid;
  v_hash     bytea;
begin
  if p_actor is null or p_actor_role is distinct from 'eventar_staff' then
    raise exception 'approval needs an eventar_staff actor' using errcode = '22023';
  end if;
  select d.id, d.owner_organisation_id into v_doc, v_org
    from public.form_templates t
    join public.document_versions v on v.id = t.document_version_id
    join public.documents d on d.id = v.document_id
   where t.id = p_template_id;
  if not found then
    raise exception 'template not found' using errcode = '22023';
  end if;
  perform 1 from public.documents where id = v_doc for update;
  select * into v_t from public.form_templates where id = p_template_id for update;
  if v_t.map_status <> 'draft' then
    raise exception 'template map is not a draft' using errcode = '22023';
  end if;
  -- A superseded map was approved once, so it also blocks an older draft.
  -- The documents lock above serialises two approvals of one document.
  if exists (select 1 from public.form_templates
              where document_version_id = v_t.document_version_id
                and map_version > v_t.map_version and map_status <> 'draft') then
    raise exception 'a newer map version is already approved' using errcode = '22023';
  end if;
  -- Read the template version here, locked, so a concurrent change cannot slip in before commit.
  select v.review_status into v_review from public.document_versions v
   where v.id = v_t.document_version_id
     and v.lifecycle_status not in ('superseded','withdrawn','archived')
     and (v.effective_from is null or v.effective_from <= current_date)
     and (v.effective_to is null or v.effective_to >= current_date)
     for share;
  if not found then
    raise exception 'template document version is superseded, withdrawn or out of effect' using errcode = '22023';
  end if;
  if v_review <> 'approved' then
    raise exception 'template document version is not approved' using errcode = '22023';
  end if;
  if exists (select 1 from public.form_fields
              where template_id = p_template_id and review_status <> 'approved') then
    raise exception 'every field must be approved' using errcode = '22023';
  end if;
  if exists (select 1 from public.form_fields f
              where f.template_id = p_template_id and f.needs_citation
                and not exists (select 1 from public.form_field_citations c
                                 where c.field_id = f.id and c.review_status = 'approved')) then
    raise exception 'a field that needs a citation has no approved citation' using errcode = '22023';
  end if;
  if exists (select 1 from public.form_field_citations c
               join public.form_fields f on f.id = c.field_id
              where f.template_id = p_template_id and c.review_status = 'approved'
                and not public.rag_citation_eligible(p_template_id, c.chunk_id)) then
    raise exception 'an approved citation points at a source that is no longer eligible' using errcode = '22023';
  end if;

  -- A citation holds the SHA-256 of the chunk text seen when it was added, so any later
  -- text rewrite differs. chunks.content_sha256 plays no part.
  -- ponytail: no chunk lock. A rewrite after this check equals a rewrite after approval;
  -- the map hash pins the cited value, so a consumer can compare it.
  if exists (select 1 from public.form_field_citations c
               join public.form_fields f on f.id = c.field_id
               join public.chunks ch on ch.id = c.chunk_id
              where f.template_id = p_template_id and c.review_status = 'approved'
                and sha256(convert_to(ch.text, 'UTF8')) <> c.content_sha256) then
    raise exception 'an approved citation points at a chunk whose text has changed' using errcode = '22023';
  end if;

  select sha256(convert_to(jsonb_build_object(
           'template_sha256', encode(v_t.template_sha256, 'hex'),
           'fill_method', v_t.fill_method,
           'value_registry_version', v_t.value_registry_version,
           'fields', jsonb_agg(jsonb_build_object(
             'field_key', f.field_key, 'ordinal', f.ordinal, 'pdf_field_name', f.pdf_field_name,
             'page', f.page, 'rect', f.rect, 'label_text', f.label_text, 'field_type', f.field_type,
             'required', f.required, 'condition', f.condition, 'value_source', f.value_source,
             'needs_citation', f.needs_citation,
             'citations', coalesce((
                select jsonb_agg(jsonb_build_object('chunk_id', c.chunk_id, 'quote', c.quote,
                         'content_sha256', encode(c.content_sha256, 'hex'))
                       order by c.chunk_id, c.quote)
                  from public.form_field_citations c
                 where c.field_id = f.id and c.review_status = 'approved'), '[]'::jsonb))
             order by f.field_key))::text, 'UTF8'))
    into v_hash
    from public.form_fields f where f.template_id = p_template_id;

  update public.form_templates t set map_status = 'superseded'
    from public.document_versions v
   where v.id = t.document_version_id and v.document_id = v_doc and t.map_status = 'approved'
  returning t.id into v_previous;

  update public.form_templates
     set map_status = 'approved', map_sha256 = v_hash, approved_by = p_actor, approved_at = now()
   where id = p_template_id;

  perform public.write_audit_event('rag_form_map_approved', p_actor, p_actor_role, v_org,
    'form_template', p_template_id,
    jsonb_build_object('document_version_id', v_t.document_version_id, 'map_version', v_t.map_version,
                       'map_sha256', encode(v_hash, 'hex'), 'superseded_template_id', v_previous));
  return encode(v_hash, 'hex');
end $$;

do $$
declare
  f text;
begin
  foreach f in array array[
    'public.rag_add_form_field_citation(uuid, uuid, text, text, uuid, text, text, text, uuid, text)',
    'public.rag_approve_form_map(uuid, uuid, text)'] loop
    execute format('revoke all on function %s from public, anon, authenticated', f);
    execute format('grant execute on function %s to service_role', f);
    if has_function_privilege('anon', f, 'execute')
       or has_function_privilege('authenticated', f, 'execute')
       or not has_function_privilege('service_role', f, 'execute') then
      raise exception 'B9 forms grant check: wrong execute privilege on %', f;
    end if;
  end loop;
end $$;
