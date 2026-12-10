-- A cancelled event's accreditation is frozen (Ivan's pick C, 2026-12-10).
--
-- set_event_cpd_config and the multi-body wizard functions checked organisation, body, authorisation and credit,
-- never cancellation, so a cancelled event's accreditation could still be changed (proved on the local stack
-- 2026-12-10). The guard goes in the four freeze triggers every write already passes through, not in the seven
-- functions: one place, and a direct write is refused too. Raised as 22023 with detail 'event_cancelled', which
-- lib/cpd/rpcErrors.ts translates.
--
-- The credit check runs first on purpose: a cancelled event that already issued credit keeps the "raise a
-- correction" refusal, because a correction is still the remedy there.
--
-- Deleting a cancelled event still cascades: during the cascade the parent row is already gone, so the child
-- triggers find no event and pass. The function names keep "if_credited" so the trigger wiring is untouched.

create or replace function public.freeze_cpd_config_if_credited()
returns trigger
language plpgsql
security definer
set search_path = public, pg_temp
as $$
begin
  if new.cpd_hours is distinct from old.cpd_hours
     or new.accrediting_body_id is distinct from old.accrediting_body_id then
    if exists (select 1 from public.credit_ledger where event_id = old.id) then
      raise exception 'events: cannot change cpd_hours/accrediting_body_id on event % — credit already issued', old.id
        using errcode = '22023';
    end if;
    if old.status = 'cancelled' then
      raise exception 'events: cannot change cpd_hours/accrediting_body_id on event % — event cancelled', old.id
        using errcode = '22023', detail = 'event_cancelled';
    end if;
  end if;
  return new;
end;
$$;

create or replace function public.freeze_accreditation_groups_if_credited()
returns trigger
language plpgsql
security definer
set search_path = public, pg_temp
as $$
declare
  v_event_id uuid;
begin
  v_event_id := coalesce(new.event_id, old.event_id);
  if exists (select 1 from public.credit_ledger where event_id = v_event_id) then
    raise exception 'event_accreditation_groups: cannot modify accreditation for event % — credit already issued', v_event_id
      using errcode = '22023';
  end if;
  if exists (select 1 from public.events where id = v_event_id and status = 'cancelled') then
    raise exception 'event_accreditation_groups: cannot modify accreditation for event % — event cancelled', v_event_id
      using errcode = '22023', detail = 'event_cancelled';
  end if;
  if TG_OP = 'DELETE' then
    return old;
  end if;
  return new;
end;
$$;

create or replace function public.freeze_accreditations_if_credited()
returns trigger
language plpgsql
security definer
set search_path = public, pg_temp
as $$
declare
  v_group_id uuid;
  v_event_id uuid;
begin
  v_group_id := coalesce(new.accreditation_group_id, old.accreditation_group_id);
  select event_id into v_event_id from public.event_accreditation_groups where id = v_group_id;
  if v_event_id is not null and exists (select 1 from public.credit_ledger where event_id = v_event_id) then
    raise exception 'event_accreditations: cannot modify accreditation for event % — credit already issued', v_event_id
      using errcode = '22023';
  end if;
  if exists (select 1 from public.events where id = v_event_id and status = 'cancelled') then
    raise exception 'event_accreditations: cannot modify accreditation for event % — event cancelled', v_event_id
      using errcode = '22023', detail = 'event_cancelled';
  end if;
  if TG_OP = 'DELETE' then
    return old;
  end if;
  return new;
end;
$$;

create or replace function public.freeze_accreditation_occurrences_if_credited()
returns trigger
language plpgsql
security definer
set search_path = public, pg_temp
as $$
declare
  v_accreditation_id uuid;
  v_event_id         uuid;
begin
  v_accreditation_id := coalesce(new.accreditation_id, old.accreditation_id);
  select ag.event_id into v_event_id
  from public.event_accreditations ea
  join public.event_accreditation_groups ag on ag.id = ea.accreditation_group_id
  where ea.id = v_accreditation_id;
  if v_event_id is not null and exists (select 1 from public.credit_ledger where event_id = v_event_id) then
    raise exception 'event_accreditation_occurrences: cannot modify occurrence links for event % — credit already issued', v_event_id
      using errcode = '22023';
  end if;
  if exists (select 1 from public.events where id = v_event_id and status = 'cancelled') then
    raise exception 'event_accreditation_occurrences: cannot modify occurrence links for event % — event cancelled', v_event_id
      using errcode = '22023', detail = 'event_cancelled';
  end if;
  if TG_OP = 'DELETE' then
    return old;
  end if;
  return new;
end;
$$;
