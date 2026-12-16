-- Provenance (Ivan ruling 4, 2026-12-17): document_versions.parser_policy_version was written at registration and never updated, so a
-- version parsed under pdf-pypdf-v3 still read pdf-pypdf-v1. The worker now writes it at activation. This backfills every version that
-- has an active parse run from that run, the record of what actually ran. Versions with no active run are left as registered.
update public.document_versions dv
   set parser_policy_version = pr.parser_policy_version
  from public.parse_runs pr
 where pr.id = dv.active_parse_run_id
   and dv.parser_policy_version is distinct from pr.parser_policy_version;
