-- The T1 tie break (20261218060000) for the other five vector search functions: similarity ties break on content hash and ordinal, then chunk id.
-- create or replace keeps each function's grants.

create or replace function public.rag_vector_search_0b6e00f0(p_embedding real[], p_families text[], p_limit integer default 100)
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
    from public.emb_0b6e00f0 e
    join public.chunks c on c.id = e.chunk_id
    join public.document_versions v on v.id = c.document_version_id
                                    and v.active_chunk_set_id = c.chunk_set_id
    join public.documents d on d.id = v.document_id
   where c.parent_chunk_id is not null
     and d.family = any (p_families)
   order by e.embedding <=> p_embedding::extensions.vector(1024), c.content_sha256, c.ordinal, c.id
   limit least(greatest(coalesce(p_limit, 100), 1), 100)
$$;

create or replace function public.rag_vector_search_0b6e0001(p_embedding real[], p_families text[], p_limit integer default 100)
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
    from public.emb_0b6e0001 e
    join public.chunks c on c.id = e.chunk_id
    join public.document_versions v on v.id = c.document_version_id
                                    and v.active_chunk_set_id = c.chunk_set_id
    join public.documents d on d.id = v.document_id
   where c.parent_chunk_id is not null
     and d.family = any (p_families)
   order by e.embedding <=> p_embedding::extensions.vector(1024), c.content_sha256, c.ordinal, c.id
   limit least(greatest(coalesce(p_limit, 100), 1), 100)
$$;

create or replace function public.rag_vector_search_0b6e0002(p_embedding real[], p_families text[], p_limit integer default 100)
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
    from public.emb_0b6e0002 e
    join public.chunks c on c.id = e.chunk_id
    join public.document_versions v on v.id = c.document_version_id
                                    and v.active_chunk_set_id = c.chunk_set_id
    join public.documents d on d.id = v.document_id
   where c.parent_chunk_id is not null
     and d.family = any (p_families)
   order by e.embedding <=> p_embedding::extensions.vector(1024), c.content_sha256, c.ordinal, c.id
   limit least(greatest(coalesce(p_limit, 100), 1), 100)
$$;

create or replace function public.rag_vector_search_0b6e0004(p_embedding real[], p_families text[], p_limit integer default 100)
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
    from public.emb_0b6e0004 e
    join public.chunks c on c.id = e.chunk_id
    join public.document_versions v on v.id = c.document_version_id
                                    and v.active_chunk_set_id = c.chunk_set_id
    join public.documents d on d.id = v.document_id
   where c.parent_chunk_id is not null
     and d.family = any (p_families)
   order by e.embedding <=> p_embedding::extensions.vector(1024), c.content_sha256, c.ordinal, c.id
   limit least(greatest(coalesce(p_limit, 100), 1), 100)
$$;

create or replace function public.rag_vector_search_0b6e0005(p_embedding real[], p_families text[], p_limit integer default 100)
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
    from public.emb_0b6e0005 e
    join public.chunks c on c.id = e.chunk_id
    join public.document_versions v on v.id = c.document_version_id
                                    and v.active_chunk_set_id = c.chunk_set_id
    join public.documents d on d.id = v.document_id
   where c.parent_chunk_id is not null
     and d.family = any (p_families)
   order by e.embedding <=> p_embedding::extensions.vector(1024), c.content_sha256, c.ordinal, c.id
   limit least(greatest(coalesce(p_limit, 100), 1), 100)
$$;
