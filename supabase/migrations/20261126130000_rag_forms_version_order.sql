-- B9 forms: refuse a map on an older document version once a newer version has an approved map (Ivan, 2026-11-30).
-- Replaces rag_approve_form_map from 20261126120000; one check and one lock are new.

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
  -- Lock every version of this document, so an effective-date edit cannot reorder them before commit.
  perform 1 from public.document_versions where document_id = v_doc order by id for share;
  -- Newer means the later effective_from when both are set and differ, else the later upload.
  -- ponytail: document_relationships is not read; nothing writes it yet. Read it here when ingestion does.
  if exists (select 1 from public.form_templates t
               join public.document_versions n on n.id = t.document_version_id
               join public.document_versions o on o.id = v_t.document_version_id
              where n.document_id = v_doc and t.map_status <> 'draft'
                and case when n.effective_from <> o.effective_from then n.effective_from > o.effective_from
                         else n.created_at > o.created_at end) then
    raise exception 'a newer document version already has an approved map' using errcode = '22023';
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
  f constant text := 'public.rag_approve_form_map(uuid, uuid, text)';
begin
  execute format('revoke all on function %s from public, anon, authenticated', f);
  execute format('grant execute on function %s to service_role', f);
  if has_function_privilege('anon', f, 'execute')
     or has_function_privilege('authenticated', f, 'execute')
     or not has_function_privilege('service_role', f, 'execute') then
    raise exception 'B9 forms grant check: wrong execute privilege on %', f;
  end if;
end $$;
