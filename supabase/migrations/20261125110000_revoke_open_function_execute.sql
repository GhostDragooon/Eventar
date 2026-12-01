-- Audit 2026-11-04 (docs/plans/security-audit-20261104.md), two Low findings.
-- 1. compute_accreditation_credit is SECURITY DEFINER with no check inside. Its only callers are
--    award_attendance_credit and reconcile_group_credit (both definer, owned by postgres), so authenticated loses
--    EXECUTE. service_role keeps it.
-- 2. Trigger functions kept the default EXECUTE for PUBLIC. A trigger fires without an EXECUTE check, and nothing
--    calls these directly, so PUBLIC, anon and authenticated lose it.
-- Rollback: grant execute back to the role concerned.
-- ponytail: covers the functions that exist now; a new function still gets the default ACL. The guard test
-- tests/rls/function_execute_grants.rls.test.ts fails when one appears.

revoke execute on function public.compute_accreditation_credit(uuid, uuid, text[], public.event_accreditation_groups)
  from public, anon, authenticated;

do $$
declare
  f regprocedure;
begin
  for f in
    select p.oid::regprocedure
      from pg_proc p join pg_namespace n on n.oid = p.pronamespace
     where n.nspname in ('public', 'app_private')
       and p.prorettype = 'trigger'::regtype
       and not exists (select 1 from pg_depend d where d.objid = p.oid and d.deptype = 'e')
  loop
    execute format('revoke execute on function %s from public, anon, authenticated', f);
  end loop;

  if exists (
    select 1 from pg_proc p join pg_namespace n on n.oid = p.pronamespace
     where n.nspname in ('public', 'app_private')
       and p.prorettype = 'trigger'::regtype
       and not exists (select 1 from pg_depend d where d.objid = p.oid and d.deptype = 'e')
       and (has_function_privilege('anon', p.oid, 'EXECUTE') or has_function_privilege('authenticated', p.oid, 'EXECUTE'))
  ) then
    raise exception 'function grants: a trigger function is still executable by anon or authenticated';
  end if;
  if has_function_privilege('authenticated',
       'public.compute_accreditation_credit(uuid, uuid, text[], public.event_accreditation_groups)', 'EXECUTE') then
    raise exception 'function grants: authenticated can still execute compute_accreditation_credit';
  end if;
end $$;
