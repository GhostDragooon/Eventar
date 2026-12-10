-- B9 Stage 4 schema spec (card B9-S4-A). Four migration files, copied unchanged:
--   FILE 1 supabase/migrations/20261211100000_rag_stage4_index_functions.sql
--   FILE 2 supabase/migrations/20261211110000_rag_emb_0b6e00f0_mock.sql
--   FILE 3 supabase/migrations/20261211120000_rag_emb_0b6e0001_bge_m3.sql
--   FILE 4 supabase/migrations/20261211130000_rag_emb_0b6e0002_qwen3.sql
-- Ruling (Ivan, 2026-12-10): one migration per embedding index (guideline 7.10,
-- "managed only by controlled migration code"). The index row carries a fixed id,
-- so the storage table name emb_<first 8 hex of the id> is known to the migration.
-- Proven on the local stack inside BEGIN ... ROLLBACK (Postgres 17, pgvector 0.8.2).
-- Rollback: drop the objects each file creates; FILE 1 restores the Stage 3 trace definer.

-- FILE: 20261211100000_rag_stage4_index_functions.sql ------------------------

-- 1a. Trace write gains vector and fused ranks. New parameters default to '{}',
--     so a Stage 3 caller that omits them keeps working during a deploy.
drop function public.rag_record_retrieval_trace(uuid, text, text, uuid[], jsonb, text, text[], jsonb, jsonb);

create function public.rag_record_retrieval_trace(
  p_query_id uuid,
  p_redacted_query text,
  p_use_case text,
  p_candidate_chunk_ids uuid[],
  p_lexical_ranks jsonb,
  p_gate_status text,
  p_gate_reasons text[],
  p_pipeline_versions jsonb,
  p_latency_by_stage jsonb,
  p_vector_ranks jsonb default '{}'::jsonb,
  p_fused_ranks jsonb default '{}'::jsonb)
returns uuid language plpgsql security definer set search_path to 'public', 'pg_temp' as $$
declare
  actor public.staff;
begin
  actor := app_private.require_active_staff('eventar_staff', 'body_admin');   -- 42501 otherwise
  insert into public.retrieval_traces (
    query_id, original_query, redacted_query, caller_id, resolved_organisation_scope,
    use_case, resolved_query_class, classification_source, candidate_chunk_ids,
    lexical_ranks, vector_ranks, fused_ranks, gate_status, gate_reasons, pipeline_versions, latency_by_stage)
  values (
    p_query_id, null, p_redacted_query, auth.uid(), actor.organisation_id,
    p_use_case, 'requirement', 'default', coalesce(p_candidate_chunk_ids, '{}'),
    coalesce(p_lexical_ranks, '{}'), coalesce(p_vector_ranks, '{}'), coalesce(p_fused_ranks, '{}'),
    p_gate_status, coalesce(p_gate_reasons, '{}'),
    coalesce(p_pipeline_versions, '{}'), coalesce(p_latency_by_stage, '{}'));
  return p_query_id;
end $$;

revoke all on function public.rag_record_retrieval_trace(uuid, text, text, uuid[], jsonb, text, text[], jsonb, jsonb, jsonb, jsonb)
  from public, anon, service_role;
grant execute on function public.rag_record_retrieval_trace(uuid, text, text, uuid[], jsonb, text, text[], jsonb, jsonb, jsonb, jsonb)
  to authenticated;

-- 1b. Which embedding index serves a retrieval. Called by /retrieve with the
--     caller's own token (body_admin cannot read retrieval_index_assignments).
--     One row per requested family that has an open assignment: the caller's
--     organisation_private assignment when one exists, otherwise the
--     global_authority one. A family with no open assignment returns no row.
--     p_index_id (evaluation override): eventar_staff only (42501 otherwise),
--     index status evaluating, approved or active (22023 otherwise); returns one
--     row per requested family, all naming that index.
create function public.rag_resolve_embedding_index(p_families text[], p_index_id uuid default null)
returns table (
  document_family text,
  embedding_index_id uuid,
  index_name text,
  model text,
  embedding_version text,
  storage_table text)
language plpgsql stable security definer set search_path to 'public', 'pg_temp' as $$
declare
  actor public.staff;
begin
  actor := app_private.require_active_staff('eventar_staff', 'body_admin');   -- 42501 otherwise
  if p_index_id is not null then
    if actor.role <> 'eventar_staff' then
      raise exception 'only eventar_staff may name an index' using errcode = '42501';
    end if;
    if not exists (select 1 from public.embedding_indexes
                    where id = p_index_id and status in ('evaluating','approved','active')) then
      raise exception 'index not found or not evaluating, approved or active' using errcode = '22023';
    end if;
    return query
      select f, i.id, i.name, i.model, i.embedding_version, i.storage_table
        from unnest(p_families) as f
       cross join public.embedding_indexes i
       where i.id = p_index_id;
    return;
  end if;
  return query
    select f, i.id, i.name, i.model, i.embedding_version, i.storage_table
      from unnest(p_families) as f
      join lateral (
        select a.active_embedding_index_id
          from public.retrieval_index_assignments a
         where a.document_family = f
           and a.effective_to is null
           and ((a.scope_type = 'organisation_private' and a.organisation_id = actor.organisation_id)
             or a.scope_type = 'global_authority')
         order by (a.scope_type = 'organisation_private') desc
         limit 1) pick on true
      join public.embedding_indexes i on i.id = pick.active_embedding_index_id;
end $$;

revoke all on function public.rag_resolve_embedding_index(text[], uuid) from public, anon, service_role;
grant execute on function public.rag_resolve_embedding_index(text[], uuid) to authenticated;

-- 1c. Close the open assignment of one scope and family (back to lexical only).
--     service_role only. Audit event last. P0002 when nothing is open.
create function public.rag_close_retrieval_index_assignment(
  p_scope_type text, p_organisation_id uuid, p_document_family text,
  p_actor uuid default null, p_actor_role text default 'system')
returns uuid language plpgsql security definer set search_path to 'public', 'pg_temp' as $$
declare
  v_id    uuid;
  v_index uuid;
begin
  update public.retrieval_index_assignments
     set effective_to = now()
   where scope_type = p_scope_type
     and organisation_id is not distinct from p_organisation_id
     and document_family = p_document_family
     and effective_to is null
  returning id, active_embedding_index_id into v_id, v_index;
  if v_id is null then
    raise exception 'no open assignment' using errcode = 'P0002';
  end if;

  perform public.write_audit_event('rag_index_assignment_closed', p_actor, p_actor_role, p_organisation_id,
    'retrieval_index_assignment', v_id,
    jsonb_build_object('embedding_index_id', v_index, 'scope_type', p_scope_type,
                       'document_family', p_document_family));
  return v_id;
end $$;

revoke all on function public.rag_close_retrieval_index_assignment(text, uuid, text, uuid, text)
  from public, anon, authenticated;
grant execute on function public.rag_close_retrieval_index_assignment(text, uuid, text, uuid, text) to service_role;

-- FILE: 20261211110000_rag_emb_0b6e00f0_mock.sql -----------------------------
-- Test index: deterministic hashed bag of words (rag_api.embedders.mock), 1024
-- dimensions. Used by the test suites and CI. Never assigned to global_authority
-- (rule in card B9-S4-C; tests assign it to their own organisation only).
-- FILES 3 and 4 are this file with the four values in the header row changed:
--   id, name, provider/model, embedding_version, and every 0b6e00f0 → the new prefix.

do $$
begin
  insert into public.embedding_indexes
    (id, name, provider, model, dimension, distance_metric, embedding_version, chunk_version, storage_table)
  values ('0b6e00f0-0000-4000-8000-000000000000', 'mock-hash-1024', 'test', 'mock/hash-1024', 1024, 'cosine',
          'mock/hash-1024@1', 'hier-v1+hk-regulator-v1', 'emb_0b6e00f0');
  perform public.write_audit_event('rag_embedding_index_created', null, 'system', null,
    'embedding_index', '0b6e00f0-0000-4000-8000-000000000000'::uuid,
    jsonb_build_object('model', 'mock/hash-1024', 'dimension', 1024, 'chunk_version', 'hier-v1+hk-regulator-v1'));
end $$;

create table public.emb_0b6e00f0 (
  chunk_id       uuid primary key references public.chunks(id) on delete cascade,
  embedding      extensions.vector(1024) not null,
  content_sha256 bytea not null check (octet_length(content_sha256) = 32),
  created_at     timestamptz not null default now()
);

revoke all on table public.emb_0b6e00f0 from public, anon, authenticated, service_role;
grant select on table public.emb_0b6e00f0 to authenticated, service_role;
grant insert, delete on table public.emb_0b6e00f0 to service_role;
alter table public.emb_0b6e00f0 enable row level security;
-- Mirrors chunks_read: the subquery on chunks runs under the caller's own RLS.
create policy emb_0b6e00f0_read on public.emb_0b6e00f0 for select to authenticated
  using (exists (select 1 from public.chunks c where c.id = chunk_id));

-- Vector search for this index. SECURITY INVOKER, same columns and filters as
-- rag_lexical_search. rank = cosine similarity (1 - distance). Exact scan, no
-- ANN index (R1-c). A p_embedding of the wrong length raises 22000 once a row is
-- scanned (none raised on an empty match), so the API checks the length first.
create function public.rag_vector_search_0b6e00f0(p_embedding real[], p_families text[], p_limit integer default 100)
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
   order by e.embedding <=> p_embedding::extensions.vector(1024), c.id
   limit least(greatest(coalesce(p_limit, 100), 1), 100)
$$;

revoke all on function public.rag_vector_search_0b6e00f0(real[], text[], integer) from public, anon, service_role;
grant execute on function public.rag_vector_search_0b6e00f0(real[], text[], integer) to authenticated;

-- Self-check (fails the replay if grants drift).
do $$
begin
  if has_table_privilege('anon', 'public.emb_0b6e00f0', 'select')
     or has_table_privilege('authenticated', 'public.emb_0b6e00f0', 'insert')
     or has_table_privilege('authenticated', 'public.emb_0b6e00f0', 'delete')
     or has_table_privilege('service_role', 'public.emb_0b6e00f0', 'update')
     or has_table_privilege('service_role', 'public.emb_0b6e00f0', 'truncate')
     or not has_table_privilege('service_role', 'public.emb_0b6e00f0', 'insert') then
    raise exception 'B9 grant check: unexpected privilege on emb_0b6e00f0';
  end if;
end $$;

-- FILE 3 header row (20261211120000_rag_emb_0b6e0001_bge_m3.sql):
--   ('0b6e0001-0000-4000-8000-000000000000', 'bge-m3@5617a9f6', 'local', 'BAAI/bge-m3', 1024, 'cosine',
--    'BAAI/bge-m3@5617a9f61b028005a4858fdac845db406aefb181', 'hier-v1+hk-regulator-v1', 'emb_0b6e0001')
-- FILE 4 header row (20261211130000_rag_emb_0b6e0002_qwen3.sql):
--   ('0b6e0002-0000-4000-8000-000000000000', 'qwen3-embedding-0.6b@97b0c614', 'local', 'Qwen/Qwen3-Embedding-0.6B', 1024, 'cosine',
--    'Qwen/Qwen3-Embedding-0.6B@97b0c614be4d77ee51c0cef4e5f07c00f9eb65b3', 'hier-v1+hk-regulator-v1', 'emb_0b6e0002')
-- The audit payload's 'model' value changes with the row.
