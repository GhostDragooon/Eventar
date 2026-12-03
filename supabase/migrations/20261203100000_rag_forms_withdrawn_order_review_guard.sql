-- B9 forms, rulings 2b, 2c and 3 (Ivan, 2026-12-03: "Yes, as recommended").
--  2b. A version whose latest approval row says 'withdrawn' no longer blocks an older version of its document.
--      Approving the older one then retires the withdrawn version's approved map, as for any approval.
--  2c. Two versions of one document that cannot be ordered by effective_from (a date missing or equal) are
--      refused at approval, instead of being ordered by upload time. Approvals before this migration are not rechecked.
--  3.  No API role writes document_versions.review_status: it moves only through rag_record_document_approval.
--      Column-level REVOKE is a no-op against a table grant, so the table grant goes first (Hard Rule 11).
-- Rollback: re-create rag_approve_form_map from 20261126140000_rag_forms_revision_link.sql and rag_record_document_approval
-- from 20261117170000_rag_definer_functions.sql, drop rag_version_withdrawn,
-- then grant insert, update on public.document_versions to service_role.

-- ponytail: "latest" is created_at, then id; two rows written in one transaction can tie. Each definer call is its own transaction.
create function public.rag_version_withdrawn(p_version_id uuid)
returns boolean language sql stable set search_path to 'public', 'pg_temp' as $$
  select coalesce((select a.approval_status = 'withdrawn' from public.document_approvals a
                    where a.document_version_id = p_version_id order by a.created_at desc, a.id desc limit 1), false)
$$;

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
  v_block    public.document_versions%rowtype;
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
  -- Versions of one document are ordered by effective_from alone. A withdrawn version (its latest approval row
  -- says withdrawn) takes no part: it neither blocks nor needs a date. Ivan 2026-12-03, "Yes, as recommended".
  select n.* into v_block
    from public.form_templates t
    join public.document_versions n on n.id = t.document_version_id
    join public.document_versions o on o.id = v_t.document_version_id
   where n.document_id = v_doc and n.id <> o.id and t.map_status <> 'draft'
     and not public.rag_version_withdrawn(n.id)
     and (n.effective_from is null or o.effective_from is null or n.effective_from = o.effective_from)
   order by n.created_at, n.id limit 1;
  if found then
    raise exception 'two versions of this document cannot be ordered: version % and this version need two different effective_from dates',
      quote_literal(v_block.declared_version) using errcode = '22023';
  end if;
  if exists (select 1 from public.form_templates t
               join public.document_versions n on n.id = t.document_version_id
               join public.document_versions o on o.id = v_t.document_version_id
              where n.document_id = v_doc and n.id <> o.id and t.map_status <> 'draft'
                and not public.rag_version_withdrawn(n.id)
                and n.effective_from > o.effective_from) then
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

-- The withdrawal rule reads the latest approval row, so recording an approval takes the same lock as rag_approve_form_map:
-- otherwise an approval of the older version could pass while a re-approval of the withdrawn newer one commits (dev review).
create or replace function public.rag_record_document_approval(
  p_document_version_id uuid, p_approval_status text, p_approval_basis text,
  p_actor uuid default null, p_actor_role text default 'system')
returns uuid language plpgsql security definer set search_path to 'public', 'pg_temp' as $$
declare
  v_id  uuid;
  v_org uuid;
begin
  perform pg_advisory_xact_lock(hashtext('rag_form_revisions'));
  select d.owner_organisation_id into v_org
    from public.document_versions v join public.documents d on d.id = v.document_id
   where v.id = p_document_version_id;
  if not found then
    raise exception 'document version not found' using errcode = '22023';
  end if;

  insert into public.document_approvals
    (document_version_id, approval_status, approval_basis, approved_by, approved_at, withdrawn_by, withdrawn_at)
  values (p_document_version_id, p_approval_status, p_approval_basis,
    case when p_approval_status = 'approved'  then p_actor end,
    case when p_approval_status = 'approved'  then now()   end,
    case when p_approval_status = 'withdrawn' then p_actor end,
    case when p_approval_status = 'withdrawn' then now()   end)
  returning id into v_id;

  update public.document_versions
     set review_status = case p_approval_status
           when 'approved' then 'approved' when 'rejected' then 'rejected' else 'pending' end
   where id = p_document_version_id;

  perform public.write_audit_event('rag_document_approval_recorded', p_actor, p_actor_role, v_org,
    'document_version', p_document_version_id,
    jsonb_build_object('approval_id', v_id, 'approval_status', p_approval_status));
  return v_id;
end $$;

revoke all on function public.rag_version_withdrawn(uuid) from public, anon, authenticated, service_role;

revoke insert, update on public.document_versions from service_role;
do $$
declare
  cols text;
  r    text;
  c    text;
begin
  select string_agg(quote_ident(column_name), ', ' order by ordinal_position) into cols
    from information_schema.columns
   where table_schema = 'public' and table_name = 'document_versions' and column_name <> 'review_status';
  execute format('grant insert (%s), update (%s) on public.document_versions to service_role', cols, cols);
  foreach r in array array['anon', 'authenticated', 'service_role'] loop
    if r <> 'service_role' and (has_table_privilege(r, 'public.document_versions', 'insert')
                                or has_table_privilege(r, 'public.document_versions', 'update')) then
      raise exception 'B9 forms grant check: % holds a write grant on document_versions', r;
    end if;
    foreach c in array array['INSERT', 'UPDATE'] loop
      if has_column_privilege(r, 'public.document_versions', 'review_status', c) then
        raise exception 'B9 forms grant check: % can % document_versions.review_status', r, c;
      end if;
    end loop;
    if has_function_privilege(r, 'public.rag_version_withdrawn(uuid)', 'execute') then
      raise exception 'B9 forms grant check: % can execute rag_version_withdrawn', r;
    end if;
  end loop;
  if not has_column_privilege('service_role', 'public.document_versions', 'effective_from', 'UPDATE')
     or not has_column_privilege('service_role', 'public.document_versions', 'declared_version', 'INSERT')
     or has_table_privilege('service_role', 'public.document_versions', 'update') then
    raise exception 'B9 forms grant check: service_role lost its other document_versions column grants';
  end if;
end $$;
