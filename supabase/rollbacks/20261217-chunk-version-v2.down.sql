-- Down for 20261217010000 and 20261217020000 (Gate 2 rebuild). Run by hand on the LOCAL stack only:
--   psql postgresql://postgres:postgres@127.0.0.1:54322/postgres -v ON_ERROR_STOP=1 -f supabase/rollbacks/20261217-chunk-version-v2.down.sql
-- Puts bge-m3, Arctic-L v2 and Harrier-OSS-v1 back on the chunk version their migrations created. Vectors for hier-v2 chunks stay in
-- their emb_* tables and are ignored (the embed commands read only the index's chunk_version); the schema_migrations rows are not removed.
begin;
update public.embedding_indexes
   set chunk_version = 'hier-v1+hk-regulator-v1'
 where id in ('0b6e0001-0000-4000-8000-000000000000', '0b6e0003-0000-4000-8000-000000000000', '0b6e0005-0000-4000-8000-000000000000');
commit;

-- Down for 20261217030000 (provenance backfill). The local rows read 'pdf-pypdf-v1' before it (registered under that policy);
-- the DOCX row read 'docx-python-docx-v1' and was never changed. Local stack only.
begin;
update public.document_versions set parser_policy_version = 'pdf-pypdf-v1' where parser_policy_version = 'pdf-pypdf-v3';
commit;
