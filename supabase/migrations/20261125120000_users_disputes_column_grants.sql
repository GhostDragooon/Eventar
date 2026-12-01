-- Audit 2026-11-04 (docs/plans/security-audit-20261104.md), two Low findings, closed at the grant level.
-- 1. public.users: the self-update policy covers every column, so a user could clear deleted_at or pseudonymised_at.
--    authenticated now updates the profile columns only. id, created_at, updated_at (set by trigger), deleted_at and
--    pseudonymised_at are written by definer functions and service_role.
-- 2. public.credit_disputes: the self-raise policy checks the owner only, so the resolver columns could be set on
--    insert. authenticated now inserts ledger_entry_id, raised_by and reason only.
-- A column revoke is a no-op against a table grant, so each table-level privilege is revoked first.
-- supabase/seed.sql restates both (it re-grants table DML on every local replay).
-- Rollback: grant update on public.users and insert on public.credit_disputes to authenticated.

revoke update on public.users from anon, authenticated;
grant update (full_name, locale, timezone, preferred_name, display_language, first_name, last_name, salutation,
              phone, phone_country_code, country_code, avatar_url)
  on public.users to authenticated;

revoke insert on public.credit_disputes from anon, authenticated;
grant insert (ledger_entry_id, raised_by, reason) on public.credit_disputes to authenticated;

do $$
begin
  if has_column_privilege('authenticated', 'public.users', 'deleted_at', 'UPDATE')
     or has_column_privilege('authenticated', 'public.users', 'pseudonymised_at', 'UPDATE') then
    raise exception 'column grants: authenticated can still write the erasure columns';
  end if;
  if has_column_privilege('authenticated', 'public.credit_disputes', 'status', 'INSERT')
     or has_column_privilege('authenticated', 'public.credit_disputes', 'resolved_by', 'INSERT') then
    raise exception 'column grants: authenticated can still set resolver columns';
  end if;
  if not has_column_privilege('authenticated', 'public.users', 'avatar_url', 'UPDATE')
     or not has_column_privilege('authenticated', 'public.credit_disputes', 'reason', 'INSERT') then
    raise exception 'column grants: a needed column grant is missing';
  end if;
end $$;
