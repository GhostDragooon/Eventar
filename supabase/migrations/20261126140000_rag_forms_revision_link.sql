-- B9 forms: link a revised form to the form it replaces, and make approval follow that link
-- (Ivan, 2026-12-01: "Yes, link them"). A revised PDF registers as a new document, so version order alone
-- never saw it. rag_link_form_revision is now the only write path to document_relationships.

-- Documents that replace p_document_id (p_newer) or that it replaces, following 'supersedes' links.
-- `union` removes repeats, so the walk ends even if a loop were ever written.
create function public.rag_form_chain(p_document_id uuid, p_newer boolean)
returns setof uuid language sql stable set search_path to 'public', 'pg_temp' as $$
  with recursive edge(newer, older) as (
    select n.document_id, o.document_id
      from public.document_relationships r
      join public.document_versions n on n.id = r.source_document_version_id
      join public.document_versions o on o.id = r.target_document_version_id
     where r.relationship_type = 'supersedes' and n.document_id <> o.document_id),
  chain(id) as (
    select case when p_newer then newer else older end from edge
     where case when p_newer then older else newer end = p_document_id
    union
    select case when p_newer then e.newer else e.older end
      from edge e join chain c on c.id = case when p_newer then e.older else e.newer end)
  select id from chain
$$;

-- One form replaces at most one form, and is replaced by at most one, so a chain holds one approved map.
create function public.rag_link_form_revision(
  p_document_version_id uuid, p_superseded_template_id uuid,
  p_actor uuid default null, p_actor_role text default 'system')
returns uuid language plpgsql security definer set search_path to 'public', 'pg_temp' as $$
declare
  v_new         public.documents%rowtype;
  v_old         public.documents%rowtype;
  v_old_version uuid;
  v_id          uuid;
  v_retired     uuid[] := '{}';
begin
  if p_actor is null or p_actor_role is distinct from 'eventar_staff' then
    raise exception 'linking needs an eventar_staff actor' using errcode = '22023';
  end if;
  perform pg_advisory_xact_lock(hashtext('rag_form_revisions'));
  select d.* into v_new from public.documents d
    join public.document_versions v on v.document_id = d.id where v.id = p_document_version_id;
  if not found then
    raise exception 'document version not found' using errcode = '22023';
  end if;
  select t.document_version_id into v_old_version from public.form_templates t where t.id = p_superseded_template_id;
  if not found then
    raise exception 'template not found' using errcode = '22023';
  end if;
  select d.* into v_old from public.documents d
    join public.document_versions v on v.document_id = d.id where v.id = v_old_version;
  if v_new.family <> 'template_form' then
    raise exception 'document family must be template_form' using errcode = '22023';
  end if;
  if v_new.id = v_old.id then
    raise exception 'a revision must be a different document' using errcode = '22023';
  end if;
  if (v_new.body_id, v_new.scope_type, v_new.owner_organisation_id)
     is distinct from (v_old.body_id, v_old.scope_type, v_old.owner_organisation_id) then
    raise exception 'a revision must belong to the same body and scope' using errcode = '22023';
  end if;
  -- A repeat of an existing link returns it, so a re-run of the command is safe.
  select r.id into v_id from public.document_relationships r
    join public.document_versions n on n.id = r.source_document_version_id
    join public.document_versions o on o.id = r.target_document_version_id
   where r.relationship_type = 'supersedes' and n.document_id = v_new.id and o.document_id = v_old.id
   limit 1;
  if found then
    return v_id;
  end if;
  if exists (select 1 from public.rag_form_chain(v_new.id, true) c where c = v_old.id) then
    raise exception 'a form cannot replace its own revision' using errcode = '22023';
  end if;
  if exists (select 1 from public.rag_form_chain(v_old.id, true)) then
    raise exception 'the old form already has a revision' using errcode = '22023';
  end if;
  if exists (select 1 from public.rag_form_chain(v_new.id, false)) then
    raise exception 'this form already replaces another form' using errcode = '22023';
  end if;

  insert into public.document_relationships
    (source_document_version_id, target_document_version_id, relationship_type, created_by)
  values (p_document_version_id, v_old_version, 'supersedes', p_actor)
  returning id into v_id;

  -- If the revision side already has an approved map, the replaced side must not keep one.
  if exists (select 1 from public.form_templates t
               join public.document_versions v on v.id = t.document_version_id
              where t.map_status = 'approved'
                and (v.document_id = v_new.id or v.document_id in (select public.rag_form_chain(v_new.id, true)))) then
    with retired as (
      update public.form_templates t set map_status = 'superseded'
        from public.document_versions v
       where v.id = t.document_version_id and t.map_status = 'approved'
         and (v.document_id = v_old.id or v.document_id in (select public.rag_form_chain(v_old.id, false)))
      returning t.id)
    select coalesce(array_agg(id), '{}') into v_retired from retired;
  end if;

  perform public.write_audit_event('rag_form_revision_linked', p_actor, p_actor_role, v_new.owner_organisation_id,
    'document_version', p_document_version_id,
    jsonb_build_object('relationship_id', v_id, 'superseded_template_id', p_superseded_template_id,
                       'retired_template_ids', to_jsonb(v_retired)));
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
  -- One lock for approvals and revision links, so a chain cannot change between the checks and the write.
  -- ponytail: global lock; lock per chain if approval volume ever matters.
  perform pg_advisory_xact_lock(hashtext('rag_form_revisions'));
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
  if exists (select 1 from public.form_templates t
               join public.document_versions n on n.id = t.document_version_id
               join public.document_versions o on o.id = v_t.document_version_id
              where n.document_id = v_doc and t.map_status <> 'draft'
                and case when n.effective_from <> o.effective_from then n.effective_from > o.effective_from
                         else n.created_at > o.created_at end) then
    raise exception 'a newer document version already has an approved map' using errcode = '22023';
  end if;
  if exists (select 1 from public.form_templates t
               join public.document_versions v on v.id = t.document_version_id
              where t.map_status <> 'draft'
                and v.document_id in (select public.rag_form_chain(v_doc, true))) then
    raise exception 'a newer revision of this form already has an approved map' using errcode = '22023';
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
   where v.id = t.document_version_id and t.map_status = 'approved'
     and (v.document_id = v_doc or v.document_id in (select public.rag_form_chain(v_doc, false)))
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

revoke insert, update, delete on public.document_relationships from public, anon, authenticated, service_role;

do $$
declare
  f text;
  r text;
begin
  revoke all on function public.rag_form_chain(uuid, boolean) from public, anon, authenticated, service_role;
  foreach f in array array[
    'public.rag_link_form_revision(uuid, uuid, uuid, text)',
    'public.rag_approve_form_map(uuid, uuid, text)'] loop
    execute format('revoke all on function %s from public, anon, authenticated', f);
    execute format('grant execute on function %s to service_role', f);
    if has_function_privilege('anon', f, 'execute')
       or has_function_privilege('authenticated', f, 'execute')
       or not has_function_privilege('service_role', f, 'execute') then
      raise exception 'B9 forms grant check: wrong execute privilege on %', f;
    end if;
  end loop;
  foreach r in array array['anon', 'authenticated', 'service_role'] loop
    if has_function_privilege(r, 'public.rag_form_chain(uuid, boolean)', 'execute') then
      raise exception 'B9 forms grant check: % can execute rag_form_chain', r;
    end if;
    if has_any_column_privilege(r, 'public.document_relationships', 'insert')
       or has_any_column_privilege(r, 'public.document_relationships', 'update')
       or has_table_privilege(r, 'public.document_relationships', 'delete') then
      raise exception 'B9 forms grant check: % can write document_relationships', r;
    end if;
  end loop;
end $$;
