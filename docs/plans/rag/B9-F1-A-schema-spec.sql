-- B9-F1-A schema spec. AUTHORITATIVE DDL for card B9-F1-A
-- (docs/plans/2026-08-29-rag-execution-plan.md, "Revision R3").
--
-- This file is a SPEC, not a migration. The executing agent copies each
-- "-- FILE:" section, unchanged, into the migration file it names. The agent
-- does not add, drop, rename or retype a column, constraint, policy or
-- function. If something here cannot be applied, the agent stops (BLOCKED).
--
-- Conventions: as in B9-S1-A-schema-spec.sql. Requires the eight 20261117*
-- B9 migrations. No personal data in any table here.

-- FILE: <ts1>_rag_forms_schema.sql ------------------------------------------
alter table public.documents drop constraint documents_family_check;
alter table public.documents add constraint documents_family_check
  check (family in ('body_rule_source','accreditation_letter','template_form'));

alter table public.processing_jobs drop constraint processing_jobs_job_type_check;
alter table public.processing_jobs add constraint processing_jobs_job_type_check
  check (job_type in ('ingest','reindex','template_extract'));

alter table public.retrieval_traces drop constraint retrieval_traces_use_case_check;
alter table public.retrieval_traces add constraint retrieval_traces_use_case_check
  check (use_case in ('rule_lookup','source_location','version_comparison',
                      'pack_authoring_support','form_field_linking'));

create table public.form_templates (
  id                      uuid primary key default gen_random_uuid(),
  document_version_id     uuid not null references public.document_versions(id),
  map_version             integer not null check (map_version > 0),
  fill_method             text not null check (fill_method in ('acroform','overlay')),
  page_count              integer not null check (page_count > 0),
  template_sha256         bytea not null check (octet_length(template_sha256) = 32),
  map_status              text not null default 'draft' check (map_status in ('draft','approved','superseded')),
  extraction_tool_version text not null,
  value_registry_version  text not null,
  map_sha256              bytea check (octet_length(map_sha256) = 32),
  approved_by             uuid,
  approved_at             timestamptz,
  created_by              uuid,
  created_at              timestamptz not null default now(),
  unique (document_version_id, map_version),
  constraint form_templates_approval_check check (
    map_status = 'draft'
    or (map_sha256 is not null and approved_by is not null and approved_at is not null))
);
create unique index form_templates_one_approved_uidx on public.form_templates (document_version_id)
  where map_status = 'approved';

create table public.form_fields (
  id             uuid primary key default gen_random_uuid(),
  template_id    uuid not null references public.form_templates(id),
  ordinal        integer not null,
  field_key      text not null check (field_key ~ '^[a-z0-9_]{1,64}$'),
  pdf_field_name text,
  page           integer not null check (page > 0),
  rect           jsonb,
  label_text     text not null check (length(trim(label_text)) > 0),
  field_type     text not null check (field_type in ('text','date','number','checkbox','signature')),
  required       boolean not null,
  condition      jsonb,
  value_source   text not null check (value_source in (
    'attendee_entered',
    'practitioner.full_name','practitioner.first_name','practitioner.last_name',
    'practitioner.salutation','practitioner.email','practitioner.phone',
    'profile.workplace','profile.department',
    'licence.number','licence.type','licence.track','licence.cycle_started_on',
    'event.title','event.start_date','event.end_date','event.venue_name','event.organiser_name',
    'attendance.check_in_date')),
  needs_citation boolean not null default true,
  review_status  text not null default 'pending' check (review_status in ('pending','approved','rejected')),
  reviewed_by    uuid,
  reviewed_at    timestamptz,
  created_at     timestamptz not null default now(),
  unique (template_id, field_key),
  unique (template_id, ordinal),
  constraint form_fields_locator_check check (pdf_field_name is not null or rect is not null),
  constraint form_fields_signature_check check (field_type <> 'signature' or value_source = 'attendee_entered'),
  constraint form_fields_rect_check check (rect is null or (
    jsonb_typeof(rect) = 'object'
    and rect ?& array['x','y','w','h']
    and rect - 'x' - 'y' - 'w' - 'h' = '{}'::jsonb
    and jsonb_typeof(rect->'x') = 'number' and jsonb_typeof(rect->'y') = 'number'
    and jsonb_typeof(rect->'w') = 'number' and jsonb_typeof(rect->'h') = 'number'
    and (rect->>'w')::numeric > 0 and (rect->>'h')::numeric > 0)),
  constraint form_fields_condition_check check (condition is null or (
    jsonb_typeof(condition) = 'object'
    and condition ?& array['field_key','equals']
    and condition - 'field_key' - 'equals' = '{}'::jsonb
    and jsonb_typeof(condition->'field_key') = 'string'
    and jsonb_typeof(condition->'equals') = 'string'))
);

create table public.form_field_citations (
  id                 uuid primary key default gen_random_uuid(),
  field_id           uuid not null references public.form_fields(id),
  chunk_id           uuid not null references public.chunks(id),
  quote              text not null check (char_length(quote) between 1 and 240),
  source_location    jsonb not null,
  content_sha256     bytea not null check (octet_length(content_sha256) = 32),
  retrieval_query_id uuid references public.retrieval_traces(query_id),
  proposed_by_kind   text not null check (proposed_by_kind in ('staff','model')),
  model_id           text,
  model_revision     text,
  prompt_version     text,
  review_status      text not null default 'pending' check (review_status in ('pending','approved','rejected')),
  reviewed_by        uuid,
  reviewed_at        timestamptz,
  created_by         uuid,
  created_at         timestamptz not null default now(),
  unique (field_id, chunk_id, quote),
  constraint form_field_citations_model_check check (
    (proposed_by_kind = 'staff' and model_id is null and model_revision is null and prompt_version is null)
    or (proposed_by_kind = 'model' and model_id is not null and model_revision is not null and prompt_version is not null))
);
create index form_field_citations_chunk_idx on public.form_field_citations (chunk_id);

-- Grants: all three tables are audited. No API role writes directly.
do $$
declare
  t text;
begin
  foreach t in array array['form_templates','form_fields','form_field_citations'] loop
    execute format('revoke all on table public.%I from public, anon, authenticated, service_role', t);
    execute format('grant select on table public.%I to authenticated, service_role', t);
    execute format('alter table public.%I enable row level security', t);
  end loop;
end $$;

create policy form_templates_read on public.form_templates for select to authenticated
  using (public.rag_can_read_version(document_version_id));
create policy form_fields_read on public.form_fields for select to authenticated
  using (exists (select 1 from public.form_templates t where t.id = form_fields.template_id));
create policy form_field_citations_read on public.form_field_citations for select to authenticated
  using (exists (select 1 from public.form_fields f where f.id = form_field_citations.field_id)
     and exists (select 1 from public.chunks c where c.id = form_field_citations.chunk_id));

do $$
declare
  t text;
begin
  foreach t in array array['form_templates','form_fields','form_field_citations'] loop
    if has_table_privilege('service_role', 'public.' || t, 'insert')
       or has_table_privilege('service_role', 'public.' || t, 'update')
       or has_table_privilege('service_role', 'public.' || t, 'delete')
       or has_table_privilege('service_role', 'public.' || t, 'truncate')
       or has_table_privilege('authenticated', 'public.' || t, 'insert')
       or has_table_privilege('authenticated', 'public.' || t, 'update')
       or has_table_privilege('authenticated', 'public.' || t, 'delete')
       or has_table_privilege('anon', 'public.' || t, 'select') then
      raise exception 'B9 forms grant check: unexpected privilege on %', t;
    end if;
    if not has_table_privilege('authenticated', 'public.' || t, 'select') then
      raise exception 'B9 forms grant check: authenticated cannot select %', t;
    end if;
  end loop;
end $$;

-- FILE: <ts2>_rag_forms_definer_functions.sql -------------------------------
-- Four callable functions (service_role only) and one internal guard. In each
-- callable function the LAST statement before return is the audit write.
-- p_actor is the auth user id of the requesting staff member. The Python
-- service passes it from the verified JWT. Audit payloads hold ids and codes only.

-- Internal guard: may this chunk be cited on this template? Used when a
-- citation is added and again when the map is approved.
create function public.rag_citation_eligible(p_template_id uuid, p_chunk_id uuid) returns boolean
language sql stable security definer set search_path to 'public', 'pg_temp' as $$
  select exists (
    select 1
      from public.form_templates t
      join public.document_versions tv on tv.id = t.document_version_id
      join public.documents td on td.id = tv.document_id
      join public.chunks c on c.id = p_chunk_id
      join public.parse_runs pr on pr.id = c.parse_run_id
      join public.document_versions cv on cv.id = c.document_version_id
      join public.documents cd on cd.id = cv.document_id
     where t.id = p_template_id
       and cd.family = 'body_rule_source'
       and td.body_id is not null and cd.body_id = td.body_id
       and (cd.scope_type = 'global_authority' or cd.owner_organisation_id = td.owner_organisation_id)
       and cv.review_status = 'approved'
       and cv.lifecycle_status not in ('superseded','withdrawn','archived')
       and (cv.effective_from is null or cv.effective_from <= current_date)
       and (cv.effective_to is null or cv.effective_to >= current_date)
       and pr.status not in ('rejected','superseded'));
$$;

create function public.rag_create_form_template(
  p_document_version_id uuid, p_fill_method text, p_page_count integer,
  p_extraction_tool_version text, p_value_registry_version text, p_fields jsonb,
  p_actor uuid default null, p_actor_role text default 'system')
returns uuid language plpgsql security definer set search_path to 'public', 'pg_temp' as $$
declare
  v_id    uuid;
  v_org   uuid;
  v_sha   bytea;
  v_fam   text;
  v_ver   integer;
  v_count integer;
begin
  perform 1 from public.document_versions where id = p_document_version_id for update;
  if not found then
    raise exception 'document version not found' using errcode = '22023';
  end if;
  select d.owner_organisation_id, d.source_sha256, d.family into v_org, v_sha, v_fam
    from public.document_versions v join public.documents d on d.id = v.document_id
   where v.id = p_document_version_id;
  if v_fam <> 'template_form' then
    raise exception 'document family must be template_form' using errcode = '22023';
  end if;
  if p_fields is null or jsonb_typeof(p_fields) <> 'array' or jsonb_array_length(p_fields) = 0 then
    raise exception 'fields must be a non-empty array' using errcode = '22023';
  end if;
  if exists (select 1 from jsonb_array_elements(p_fields) e
              where (e->>'page')::integer > p_page_count) then
    raise exception 'field page beyond page_count' using errcode = '22023';
  end if;
  if p_fill_method = 'acroform' and exists (
       select 1 from jsonb_array_elements(p_fields) e where e->>'pdf_field_name' is null) then
    raise exception 'acroform fields need pdf_field_name' using errcode = '22023';
  end if;
  if p_fill_method = 'overlay' and exists (
       select 1 from jsonb_array_elements(p_fields) e where coalesce(jsonb_typeof(e->'rect'), 'null') = 'null') then
    raise exception 'overlay fields need rect' using errcode = '22023';
  end if;
  if exists (
       select 1 from jsonb_array_elements(p_fields) e
        where coalesce(jsonb_typeof(e->'condition'), 'null') <> 'null'
          and (e->'condition'->>'field_key' = e->>'field_key'
               or not exists (select 1 from jsonb_array_elements(p_fields) o
                               where o->>'field_key' = e->'condition'->>'field_key'))) then
    raise exception 'condition must name another field of this template' using errcode = '22023';
  end if;

  select coalesce(max(map_version), 0) + 1 into v_ver
    from public.form_templates where document_version_id = p_document_version_id;

  insert into public.form_templates (document_version_id, map_version, fill_method, page_count,
    template_sha256, extraction_tool_version, value_registry_version, created_by)
  values (p_document_version_id, v_ver, p_fill_method, p_page_count,
    v_sha, p_extraction_tool_version, p_value_registry_version, p_actor)
  returning id into v_id;

  insert into public.form_fields (template_id, ordinal, field_key, pdf_field_name, page, rect,
    label_text, field_type, required, condition, value_source, needs_citation)
  select v_id, o, e->>'field_key', e->>'pdf_field_name', (e->>'page')::integer,
         nullif(e->'rect', 'null'::jsonb), e->>'label_text', e->>'field_type',
         (e->>'required')::boolean, nullif(e->'condition', 'null'::jsonb), e->>'value_source',
         coalesce((e->>'needs_citation')::boolean, true)
    from jsonb_array_elements(p_fields) with ordinality as x(e, o);
  get diagnostics v_count = row_count;

  perform public.write_audit_event('rag_form_template_created', p_actor, p_actor_role, v_org,
    'form_template', v_id,
    jsonb_build_object('document_version_id', p_document_version_id, 'map_version', v_ver,
                       'field_count', v_count));
  return v_id;
end $$;

create function public.rag_add_form_field_citation(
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
    v_chunk.content_sha256, p_retrieval_query_id, p_proposed_by_kind,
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

create function public.rag_review_form_item(
  p_item_kind text, p_item_id uuid, p_decision text,
  p_actor uuid default null, p_actor_role text default 'system')
returns void language plpgsql security definer set search_path to 'public', 'pg_temp' as $$
declare
  v_template uuid;
  v_status   text;
  v_org      uuid;
begin
  if p_actor is null or p_actor_role is distinct from 'eventar_staff' then
    raise exception 'review needs an eventar_staff actor' using errcode = '22023';
  end if;
  if p_decision is null or p_decision not in ('approved','rejected') then
    raise exception 'decision must be approved or rejected' using errcode = '22023';
  end if;
  if p_item_kind = 'field' then
    select template_id into v_template from public.form_fields where id = p_item_id;
  elsif p_item_kind = 'citation' then
    select f.template_id into v_template
      from public.form_field_citations c join public.form_fields f on f.id = c.field_id
     where c.id = p_item_id;
  else
    raise exception 'item kind must be field or citation' using errcode = '22023';
  end if;
  if v_template is null then
    raise exception 'item not found' using errcode = '22023';
  end if;
  select map_status into v_status from public.form_templates where id = v_template for update;
  if v_status <> 'draft' then
    raise exception 'template map is not a draft' using errcode = '22023';
  end if;

  if p_item_kind = 'field' then
    update public.form_fields set review_status = p_decision, reviewed_by = p_actor, reviewed_at = now()
     where id = p_item_id;
  else
    update public.form_field_citations set review_status = p_decision, reviewed_by = p_actor, reviewed_at = now()
     where id = p_item_id;
  end if;

  select d.owner_organisation_id into v_org
    from public.form_templates t
    join public.document_versions v on v.id = t.document_version_id
    join public.documents d on d.id = v.document_id
   where t.id = v_template;

  perform public.write_audit_event('rag_form_item_reviewed', p_actor, p_actor_role, v_org,
    case p_item_kind when 'field' then 'form_field' else 'form_field_citation' end, p_item_id,
    jsonb_build_object('decision', p_decision, 'template_id', v_template));
end $$;

create function public.rag_approve_form_map(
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
  select d.id, d.owner_organisation_id, v.review_status into v_doc, v_org, v_review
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

revoke all on function public.rag_citation_eligible(uuid, uuid) from public, anon, authenticated, service_role;
revoke all on function public.rag_create_form_template(uuid, text, integer, text, text, jsonb, uuid, text) from public, anon, authenticated;
revoke all on function public.rag_add_form_field_citation(uuid, uuid, text, text, uuid, text, text, text, uuid, text) from public, anon, authenticated;
revoke all on function public.rag_review_form_item(text, uuid, text, uuid, text) from public, anon, authenticated;
revoke all on function public.rag_approve_form_map(uuid, uuid, text) from public, anon, authenticated;
grant execute on function public.rag_create_form_template(uuid, text, integer, text, text, jsonb, uuid, text) to service_role;
grant execute on function public.rag_add_form_field_citation(uuid, uuid, text, text, uuid, text, text, text, uuid, text) to service_role;
grant execute on function public.rag_review_form_item(text, uuid, text, uuid, text) to service_role;
grant execute on function public.rag_approve_form_map(uuid, uuid, text) to service_role;

do $$
declare
  f text;
begin
  foreach f in array array[
    'public.rag_create_form_template(uuid, text, integer, text, text, jsonb, uuid, text)',
    'public.rag_add_form_field_citation(uuid, uuid, text, text, uuid, text, text, text, uuid, text)',
    'public.rag_review_form_item(text, uuid, text, uuid, text)',
    'public.rag_approve_form_map(uuid, uuid, text)'] loop
    if has_function_privilege('anon', f, 'execute')
       or has_function_privilege('authenticated', f, 'execute')
       or not has_function_privilege('service_role', f, 'execute') then
      raise exception 'B9 forms grant check: wrong execute privilege on %', f;
    end if;
  end loop;
  if has_function_privilege('service_role', 'public.rag_citation_eligible(uuid, uuid)', 'execute') then
    raise exception 'B9 forms grant check: service_role can call the internal guard';
  end if;
end $$;
