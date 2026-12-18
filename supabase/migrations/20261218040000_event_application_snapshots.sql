-- B-block admission (docs/architecture/BLOCK-ARCHITECTURE.md): the accreditation-application snapshot belongs to the event + credit domain
-- (event record, mapping, rules version). Kernel is untouched; one new domain table, organisation-scoped, with RLS.
--
-- event_application_snapshots: what an accreditor's form was generated FROM. Permanent and append-only (Hard Rule 11): no role may
-- INSERT/UPDATE/DELETE/TRUNCATE; the only writer is create_event_application_snapshot() (definer, service_role only, audited last). It stores the record,
-- its lineage and review list, the hours, the contract / rules / mapping versions, the body, the sha256 of the canonical record JSON and
-- the sha256 of the generated DOCX. Regeneration reads only the stored record; drift compares a fresh derivation with it.
-- Deleting an event removes its snapshots (ON DELETE CASCADE is a foreign-key action, not a role privilege); a published event is never deleted.
-- Rollback: supabase/rollbacks/20261218040000_event_application_snapshots.down.sql (drops the function and the table).

create table public.event_application_snapshots (
  id              uuid primary key default gen_random_uuid(),
  event_id        uuid not null references public.events(id) on delete cascade,
  organisation_id uuid not null references public.organisations(id),
  body_id         uuid not null references public.accrediting_bodies(id),
  contract_version text not null check (length(btrim(contract_version)) > 0),
  rules_version    text not null check (length(btrim(rules_version)) > 0),
  mapping_version  text not null check (length(btrim(mapping_version)) > 0),
  record          jsonb not null check (jsonb_typeof(record) = 'object'),
  lineage         jsonb not null check (jsonb_typeof(lineage) = 'object'),
  review          jsonb not null check (jsonb_typeof(review) = 'object'),
  hours           jsonb not null check (jsonb_typeof(hours) = 'object'),
  record_sha256   text not null check (record_sha256 ~ '^[0-9a-f]{64}$'),
  output_sha256   text not null check (output_sha256 ~ '^[0-9a-f]{64}$'),
  created_by      uuid references public.staff(id),
  created_at      timestamptz not null default now()
);
create index event_application_snapshots_event_idx on public.event_application_snapshots (event_id, created_at desc);

alter table public.event_application_snapshots enable row level security;
create policy "event_application_snapshots_org_select" on public.event_application_snapshots
  for select to authenticated using (organisation_id = app_private.current_staff_org_id());

revoke all on public.event_application_snapshots from public, anon, authenticated, service_role;
grant select on public.event_application_snapshots to authenticated, service_role;

create or replace function public.create_event_application_snapshot(
  p_event_id uuid, p_body_id uuid, p_contract_version text, p_rules_version text, p_mapping_version text,
  p_record jsonb, p_lineage jsonb, p_review jsonb, p_hours jsonb, p_record_sha256 text, p_output_sha256 text,
  p_actor_override uuid default null
) returns public.event_application_snapshots
language plpgsql security definer set search_path = public, pg_temp as $$
declare
  actor public.staff%rowtype;
  v_org uuid;
  v_row public.event_application_snapshots;
begin
  actor := app_private.resolve_actor(p_actor_override, 'organiser_admin', 'organiser_member', 'eventar_staff');
  select organisation_id into v_org from public.events where id = p_event_id and deleted_at is null;
  if v_org is null then
    raise exception 'create_event_application_snapshot: event % not found', p_event_id using errcode = 'P0002';
  end if;
  if actor.role <> 'eventar_staff' and v_org is distinct from actor.organisation_id then
    raise exception 'create_event_application_snapshot: event % is not in your organisation', p_event_id using errcode = '42501';
  end if;
  if not exists (select 1 from public.event_accreditation_groups where event_id = p_event_id and body_id = p_body_id) then
    raise exception 'create_event_application_snapshot: event % has no accreditation with body %', p_event_id, p_body_id using errcode = '22023';
  end if;
  insert into public.event_application_snapshots
    (event_id, organisation_id, body_id, contract_version, rules_version, mapping_version, record, lineage, review, hours, record_sha256, output_sha256, created_by)
  values (p_event_id, v_org, p_body_id, p_contract_version, p_rules_version, p_mapping_version, p_record, p_lineage, p_review, p_hours, p_record_sha256, p_output_sha256, actor.id)
  returning * into v_row;
  -- last statement before commit; hashes and ids only, never the record
  perform public.write_audit_event(
    p_event_type := 'event_application_snapshot_created', p_actor_user_id := auth.uid(), p_actor_role := actor.role,
    p_organisation_id := v_org, p_subject_type := 'event', p_subject_id := p_event_id,
    p_payload := jsonb_build_object('snapshot_id', v_row.id, 'body_id', p_body_id, 'record_sha256', p_record_sha256, 'output_sha256', p_output_sha256));
  return v_row;
end;
$$;
revoke execute on function public.create_event_application_snapshot(uuid, uuid, text, text, text, jsonb, jsonb, jsonb, jsonb, text, text, uuid) from public, anon;
-- service_role only: the record and both hashes are the rag service's output, and a signed-in organiser must not be able to store values it did not produce.
-- The service passes the verified caller as p_actor_override, so the organisation gate above still applies to that person.
revoke execute on function public.create_event_application_snapshot(uuid, uuid, text, text, text, jsonb, jsonb, jsonb, jsonb, text, text, uuid) from authenticated;
grant execute on function public.create_event_application_snapshot(uuid, uuid, text, text, text, jsonb, jsonb, jsonb, jsonb, text, text, uuid) to service_role;

do $$
begin
  if has_table_privilege('service_role', 'public.event_application_snapshots', 'INSERT, UPDATE, DELETE, TRUNCATE, TRIGGER')
     or has_table_privilege('authenticated', 'public.event_application_snapshots', 'INSERT, UPDATE, DELETE, TRUNCATE, TRIGGER')
     or has_table_privilege('anon', 'public.event_application_snapshots', 'SELECT') then
    raise exception 'self-check: event_application_snapshots grants are wrong';
  end if;
end $$;
