-- Gate 2 rebuild (2026-12-17, Ivan ruling 2): bge-m3 follows the shortlisted indexes to hier-v2 so it can be scored once on the same chunks.
-- No assignment is open for it (checked before this file was written), so no served answer changes. Local stack only; Seoul is Stage 8 work.
-- Reverse with supabase/rollbacks/20261217-chunk-version-v2.down.sql.
update public.embedding_indexes
   set chunk_version = 'hier-v2+hk-regulator-v1'
 where id = '0b6e0001-0000-4000-8000-000000000000'
   and not exists (select 1 from public.retrieval_index_assignments a
                    where a.active_embedding_index_id = '0b6e0001-0000-4000-8000-000000000000' and a.effective_to is null);

do $$
begin
  if (select chunk_version from public.embedding_indexes where id = '0b6e0001-0000-4000-8000-000000000000') <> 'hier-v2+hk-regulator-v1' then
    raise exception 'bge-m3 index is assigned or missing: chunk_version not moved';
  end if;
end $$;
