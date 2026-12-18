-- Rollback of 20261218040000. Loses every snapshot.
begin;
drop function if exists public.create_event_application_snapshot(uuid, uuid, text, text, text, jsonb, jsonb, jsonb, jsonb, text, text, uuid);
drop table if exists public.event_application_snapshots;
commit;
