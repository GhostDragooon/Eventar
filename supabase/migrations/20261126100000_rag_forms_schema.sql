-- B9-F1-A: schema.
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

