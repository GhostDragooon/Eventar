-- B9 Stage 4 (card B9-S4-D, extra candidate). Index snowflake-arctic-embed-l-v2.0@ac6544c8 (Snowflake/snowflake-arctic-embed-l-v2.0 at ac6544c8a46e00af67e330e85a9028c66b8cfd9a), bake-off candidate (R5.1).

do $$
begin
  insert into public.embedding_indexes
    (id, name, provider, model, dimension, distance_metric, embedding_version, chunk_version, storage_table)
  values ('0b6e0003-0000-4000-8000-000000000000', 'snowflake-arctic-embed-l-v2.0@ac6544c8', 'local', 'Snowflake/snowflake-arctic-embed-l-v2.0', 1024, 'cosine',
          'Snowflake/snowflake-arctic-embed-l-v2.0@ac6544c8a46e00af67e330e85a9028c66b8cfd9a', 'hier-v1+hk-regulator-v1', 'emb_0b6e0003');
  perform public.write_audit_event('rag_embedding_index_created', null, 'system', null,
    'embedding_index', '0b6e0003-0000-4000-8000-000000000000'::uuid,
    jsonb_build_object('model', 'Snowflake/snowflake-arctic-embed-l-v2.0', 'dimension', 1024, 'chunk_version', 'hier-v1+hk-regulator-v1'));
end $$;

create table public.emb_0b6e0003 (
  chunk_id       uuid primary key references public.chunks(id) on delete cascade,
  embedding      extensions.vector(1024) not null,
  content_sha256 bytea not null check (octet_length(content_sha256) = 32),
  created_at     timestamptz not null default now()
);

revoke all on table public.emb_0b6e0003 from public, anon, authenticated, service_role;
grant select on table public.emb_0b6e0003 to authenticated, service_role;
grant insert, delete on table public.emb_0b6e0003 to service_role;
alter table public.emb_0b6e0003 enable row level security;
-- Mirrors chunks_read: the subquery on chunks runs under the caller's own RLS.
create policy emb_0b6e0003_read on public.emb_0b6e0003 for select to authenticated
  using (exists (select 1 from public.chunks c where c.id = chunk_id));

-- Vector search for this index. SECURITY INVOKER, same columns and filters as
-- rag_lexical_search. rank = cosine similarity (1 - distance). Exact scan, no
-- ANN index (R1-c). A p_embedding of the wrong length raises 22000.
create function public.rag_vector_search_0b6e0003(p_embedding real[], p_families text[], p_limit integer default 100)
returns table (
  chunk_id uuid,
  document_version_id uuid,
  rank real,
  review_status text,
  lifecycle_status text,
  scope_type text,
  owner_organisation_id uuid)
language sql stable security invoker set search_path to 'public', 'extensions', 'pg_temp' as $$
  select c.id, c.document_version_id,
         (1 - (e.embedding <=> p_embedding::extensions.vector(1024)))::real,
         v.review_status, v.lifecycle_status, d.scope_type, d.owner_organisation_id
    from public.emb_0b6e0003 e
    join public.chunks c on c.id = e.chunk_id
    join public.document_versions v on v.id = c.document_version_id
                                    and v.active_chunk_set_id = c.chunk_set_id
    join public.documents d on d.id = v.document_id
   where c.parent_chunk_id is not null
     and d.family = any (p_families)
   order by e.embedding <=> p_embedding::extensions.vector(1024), c.id
   limit least(greatest(coalesce(p_limit, 100), 1), 100)
$$;

revoke all on function public.rag_vector_search_0b6e0003(real[], text[], integer) from public, anon, service_role;
grant execute on function public.rag_vector_search_0b6e0003(real[], text[], integer) to authenticated;

-- Self-check (fails the replay if grants drift).
do $$
begin
  if has_table_privilege('anon', 'public.emb_0b6e0003', 'select')
     or has_table_privilege('authenticated', 'public.emb_0b6e0003', 'insert')
     or has_table_privilege('authenticated', 'public.emb_0b6e0003', 'delete')
     or has_table_privilege('service_role', 'public.emb_0b6e0003', 'update')
     or has_table_privilege('service_role', 'public.emb_0b6e0003', 'truncate')
     or not has_table_privilege('service_role', 'public.emb_0b6e0003', 'insert') then
    raise exception 'B9 grant check: unexpected privilege on emb_0b6e0003';
  end if;
end $$;
