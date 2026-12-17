-- Rollback of 20261218000000_event_submission_fields.sql. Run in one transaction; loses the new columns' data.
begin;
drop trigger if exists events_sync_default_occurrence on public.events;
drop function if exists public.sync_default_occurrence();
drop function if exists public.remove_event_occurrence(uuid, uuid);
drop function if exists public.update_event_occurrence(uuid, timestamptz, timestamptz, text, integer, uuid);
drop function if exists public.add_event_occurrence(uuid, timestamptz, timestamptz, text, integer, uuid);
drop function if exists app_private.occurrence_window_check(text, public.events, timestamptz, timestamptz);
drop function if exists app_private.occurrence_event_guard(text, uuid, public.staff);
drop function if exists public.set_event_submission_details(uuid, jsonb, uuid);
alter table public.events
  drop constraint if exists events_attachments_check, drop constraint if exists events_contact_email_check,
  drop constraint if exists events_submission_text_check, drop constraint if exists events_learning_objectives_check,
  drop constraint if exists events_delivery_mode_check;
alter table public.events
  drop column if exists attachments, drop column if exists submitter_organisation, drop column if exists submitter_post,
  drop column if exists submitter_name, drop column if exists contact_email, drop column if exists contact_fax,
  drop column if exists contact_tel, drop column if exists contact_name, drop column if exists contact_title,
  drop column if exists sponsor, drop column if exists co_organiser, drop column if exists learning_objectives,
  drop column if exists delivery_mode;
drop function if exists app_private.text_list_ok(jsonb, integer);
drop function if exists app_private.text_ok(text, integer);
commit;
