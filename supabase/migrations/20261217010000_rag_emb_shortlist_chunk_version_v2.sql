-- Gate 2 rebuild (2026-12-17): the chunker moved to hier-v2 (a table row is a chunk of its own). The two shortlisted indexes
-- (Arctic-L v2, Harrier-OSS-v1 0.6B) are not yet approved or active (`draft` on a database built from empty, `evaluating` on the
-- development database), so they follow the new chunk version and embed the rebuilt chunks.
-- bge-m3 and Qwen3 are `active` and keep the chunk version their vectors were built for; e5 is not shortlisted.
update public.embedding_indexes
   set chunk_version = 'hier-v2+hk-regulator-v1'
 where id in ('0b6e0003-0000-4000-8000-000000000000', '0b6e0005-0000-4000-8000-000000000000')
   and status in ('draft', 'evaluating');

do $$
begin
  if (select count(*) from public.embedding_indexes where chunk_version = 'hier-v2+hk-regulator-v1') <> 2 then
    raise exception 'expected exactly the two shortlisted indexes on hier-v2';
  end if;
end $$;
