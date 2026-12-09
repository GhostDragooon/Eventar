-- B9 Stage 3: lexical index, lexical search, retrieval trace write, processing-job definers.
-- Spec for card B9-S3-A. The migration copies this file unchanged:
--   supabase/migrations/20261208100000_rag_stage3_lexical_and_jobs.sql
-- Rollback: drop the objects this file creates (one column, two indexes, eleven functions).
-- No existing object is altered except table public.chunks (one added generated column).

-- ---------------------------------------------------------------------------
-- 1. Lexical index (R2.6 Stage 3: generated tsvector over text_for_embedding, GIN).
-- ---------------------------------------------------------------------------
alter table public.chunks
  add column fts tsvector
  generated always as (to_tsvector('english'::regconfig, text_for_embedding)) stored;

create index chunks_fts_idx on public.chunks using gin (fts);

-- ---------------------------------------------------------------------------
-- 2. Processing identity (guideline 9.2.8). One worker build runs one parser
--    policy and one chunker at a time, so (document_version_id, job_type) over
--    the active statuses is the identity. Stage 4 widens it with embedding_index_id.
-- ---------------------------------------------------------------------------
create unique index processing_jobs_active_identity_uidx
  on public.processing_jobs (document_version_id, job_type)
  where processing_status in ('queued','parsing','parsed','chunking','chunked','embedding');

-- ---------------------------------------------------------------------------
-- 3. Lexical search. SECURITY INVOKER: the caller's RLS (chunks_read and
--    document_versions_read) decides what is visible. Child chunks only
--    (parent_chunk_id is not null), active chunk set only, top 100.
--    Eligibility columns are returned so the gate can decide; nothing is
--    filtered here on review or lifecycle status.
-- ---------------------------------------------------------------------------
create function public.rag_lexical_search(p_query text, p_families text[], p_limit integer default 100)
returns table (
  chunk_id uuid,
  document_version_id uuid,
  rank real,
  review_status text,
  lifecycle_status text,
  scope_type text,
  owner_organisation_id uuid)
language sql stable security invoker set search_path to 'public', 'pg_temp' as $$
  select c.id, c.document_version_id, ts_rank_cd(c.fts, q.query, 32),
         v.review_status, v.lifecycle_status, d.scope_type, d.owner_organisation_id
    from websearch_to_tsquery('english'::regconfig, p_query) as q(query)
    join public.chunks c on c.fts @@ q.query
    join public.document_versions v on v.id = c.document_version_id
                                    and v.active_chunk_set_id = c.chunk_set_id
    join public.documents d on d.id = v.document_id
   where c.parent_chunk_id is not null
     and d.family = any (p_families)
   order by 3 desc, c.id
   limit least(greatest(coalesce(p_limit, 100), 1), 100)
$$;

revoke all on function public.rag_lexical_search(text, text[], integer) from public, anon, service_role;
grant execute on function public.rag_lexical_search(text, text[], integer) to authenticated;

-- ---------------------------------------------------------------------------
-- 4. Retrieval trace write. Called by the retrieve path with the caller's own
--    token (the import boundary forbids the privileged client there).
--    caller_id and resolved_organisation_scope come from the caller's staff
--    row, never from arguments. No audit event: the trace is itself the log.
-- ---------------------------------------------------------------------------
create function public.rag_record_retrieval_trace(
  p_query_id uuid,
  p_redacted_query text,
  p_use_case text,
  p_candidate_chunk_ids uuid[],
  p_lexical_ranks jsonb,
  p_gate_status text,
  p_gate_reasons text[],
  p_pipeline_versions jsonb,
  p_latency_by_stage jsonb)
returns uuid language plpgsql security definer set search_path to 'public', 'pg_temp' as $$
declare
  actor public.staff;
begin
  actor := app_private.require_active_staff('eventar_staff', 'body_admin');   -- 42501 otherwise
  insert into public.retrieval_traces (
    query_id, original_query, redacted_query, caller_id, resolved_organisation_scope,
    use_case, resolved_query_class, classification_source, candidate_chunk_ids,
    lexical_ranks, gate_status, gate_reasons, pipeline_versions, latency_by_stage)
  values (
    p_query_id, null, p_redacted_query, auth.uid(), actor.organisation_id,
    p_use_case, 'requirement', 'default', coalesce(p_candidate_chunk_ids, '{}'),
    coalesce(p_lexical_ranks, '{}'), p_gate_status, coalesce(p_gate_reasons, '{}'),
    coalesce(p_pipeline_versions, '{}'), coalesce(p_latency_by_stage, '{}'));
  return p_query_id;
end $$;

revoke all on function public.rag_record_retrieval_trace(uuid, text, text, uuid[], jsonb, text, text[], jsonb, jsonb)
  from public, anon, service_role;
grant execute on function public.rag_record_retrieval_trace(uuid, text, text, uuid[], jsonb, text, text[], jsonb, jsonb)
  to authenticated;

-- ---------------------------------------------------------------------------
-- 5. Processing-job definers. service_role only. Every state change writes
--    its audit event LAST. The worker passes p_worker_id (text, for example
--    'ingest-<hostname>-<pid>'); worker calls record actor null, role 'system'.
--    Errors: 22023 bad argument, P0002 job not found, 55000 wrong state or the
--    caller does not hold the lease.
-- ---------------------------------------------------------------------------

-- 5a. Requeue jobs whose lease expired (guideline 9.4). Attempts left: back to
--     queued, claim cleared, error_code 'LEASE_EXPIRED'. None left:
--     processing_failed. Returns the number of jobs touched.
create function public.rag_requeue_expired_jobs()
returns integer language plpgsql security definer set search_path to 'public', 'pg_temp' as $$
declare
  r record;
  n integer := 0;
begin
  for r in
    select id, organisation_id, attempt_count, maximum_attempts
      from public.processing_jobs
     where processing_status in ('parsing','parsed','chunking','chunked')
       and lease_expires_at < now()
     order by id
     for update skip locked
  loop
    if r.attempt_count < r.maximum_attempts then
      update public.processing_jobs
         set processing_status = 'queued', current_stage = null, next_attempt_at = now(),
             claimed_by = null, claimed_at = null, lease_expires_at = null,
             error_code = 'LEASE_EXPIRED', error_detail_redacted = null
       where id = r.id;
    else
      update public.processing_jobs
         set processing_status = 'processing_failed', completed_at = now(),
             claimed_by = null, lease_expires_at = null,
             error_code = 'LEASE_EXPIRED', error_detail_redacted = null
       where id = r.id;
    end if;
    perform public.write_audit_event('rag_job_lease_expired', null, 'system', r.organisation_id,
      'processing_job', r.id,
      jsonb_build_object('requeued', r.attempt_count < r.maximum_attempts, 'attempt_count', r.attempt_count));
    n := n + 1;
  end loop;
  return n;
end $$;

-- 5b. Claim the oldest due queued job of p_job_type (guideline 9.2). Returns
--     no row when nothing is due. Sets status parsing, stage parse, attempt + 1.
--     p_document_version_id (optional) restricts the claim to one version: tests
--     and staff tools use it so they never take another caller's job.
create function public.rag_claim_processing_job(
  p_worker_id text,
  p_worker_version text,
  p_parser_policy_version text,
  p_chunk_version text,
  p_job_type text default 'ingest',
  p_lease_seconds integer default 120,
  p_document_version_id uuid default null)
returns table (job_id uuid, document_version_id uuid, attempt_count integer)
language plpgsql security definer set search_path to 'public', 'pg_temp' as $$
declare
  j record;
begin
  if coalesce(trim(p_worker_id), '') = '' or p_lease_seconds is null or p_lease_seconds < 10 then
    raise exception 'worker id required and lease at least 10 seconds' using errcode = '22023';
  end if;
  select pj.id, pj.organisation_id, pj.document_version_id into j
    from public.processing_jobs pj
   where pj.processing_status = 'queued'
     and pj.job_type = p_job_type
     and pj.next_attempt_at <= now()
     and pj.cancel_requested_at is null
     and (p_document_version_id is null or pj.document_version_id = p_document_version_id)
   order by pj.next_attempt_at, pj.created_at, pj.id
   for update skip locked
   limit 1;
  if not found then
    return;
  end if;
  update public.processing_jobs pj
     set processing_status = 'parsing', current_stage = 'parse',
         attempt_count = pj.attempt_count + 1,
         claimed_by = p_worker_id, claimed_at = now(), heartbeat_at = now(),
         lease_expires_at = now() + make_interval(secs => p_lease_seconds),
         started_at = coalesce(pj.started_at, now()),
         worker_version = p_worker_version, parser_policy_version = p_parser_policy_version,
         chunk_version = p_chunk_version
   where pj.id = j.id;
  perform public.write_audit_event('rag_job_claimed', null, 'system', j.organisation_id,
    'processing_job', j.id, jsonb_build_object('worker_id', p_worker_id));
  return query select pj.id, pj.document_version_id, pj.attempt_count
                 from public.processing_jobs pj where pj.id = j.id;
end $$;

-- 5c. Heartbeat. Renews the lease. Returns true when a cancel was requested.
--     Not audited: it changes lease timing only (no state change).
create function public.rag_heartbeat_processing_job(
  p_job_id uuid, p_worker_id text, p_lease_seconds integer default 120)
returns boolean language plpgsql security definer set search_path to 'public', 'pg_temp' as $$
declare
  v_cancel timestamptz;
begin
  update public.processing_jobs
     set heartbeat_at = now(), lease_expires_at = now() + make_interval(secs => p_lease_seconds)
   where id = p_job_id and claimed_by = p_worker_id
     and processing_status in ('parsing','parsed','chunking','chunked')
  returning cancel_requested_at into v_cancel;
  if not found then
    raise exception 'lease not held' using errcode = '55000';
  end if;
  return v_cancel is not null;
end $$;

-- 5d. Advance one step. Allowed: parsing->parsed (stage parser_qc),
--     parsed->chunking (chunk), chunking->chunked (chunk_qc).
create function public.rag_advance_processing_job(p_job_id uuid, p_worker_id text, p_to_status text)
returns void language plpgsql security definer set search_path to 'public', 'pg_temp' as $$
declare
  j record;
  v_from text;
  v_stage text;
begin
  v_from  := case p_to_status when 'parsed' then 'parsing' when 'chunking' then 'parsed'
                              when 'chunked' then 'chunking' end;
  v_stage := case p_to_status when 'parsed' then 'parser_qc' when 'chunking' then 'chunk'
                              when 'chunked' then 'chunk_qc' end;
  if v_from is null then
    raise exception 'status % is not an advance target', p_to_status using errcode = '22023';
  end if;
  select id, organisation_id, processing_status, claimed_by into j
    from public.processing_jobs where id = p_job_id for update;
  if not found then
    raise exception 'job not found' using errcode = 'P0002';
  end if;
  if j.claimed_by is distinct from p_worker_id or j.processing_status <> v_from then
    raise exception 'job is % (claimed by another worker or wrong state)', j.processing_status using errcode = '55000';
  end if;
  update public.processing_jobs set processing_status = p_to_status, current_stage = v_stage where id = p_job_id;
  perform public.write_audit_event('rag_job_advanced', null, 'system', j.organisation_id,
    'processing_job', p_job_id, jsonb_build_object('from', v_from, 'to', p_to_status));
end $$;

-- 5e. Complete: chunked -> indexed (stage index). Stage 3's lexical index is
--     the generated column, so 'indexed' means searchable.
create function public.rag_complete_processing_job(p_job_id uuid, p_worker_id text)
returns void language plpgsql security definer set search_path to 'public', 'pg_temp' as $$
declare
  j record;
begin
  select id, organisation_id, processing_status, claimed_by into j
    from public.processing_jobs where id = p_job_id for update;
  if not found then
    raise exception 'job not found' using errcode = 'P0002';
  end if;
  if j.claimed_by is distinct from p_worker_id or j.processing_status <> 'chunked' then
    raise exception 'job is % (claimed by another worker or wrong state)', j.processing_status using errcode = '55000';
  end if;
  update public.processing_jobs
     set processing_status = 'indexed', current_stage = 'index', completed_at = now(),
         lease_expires_at = null, error_code = null, error_detail_redacted = null
   where id = p_job_id;
  perform public.write_audit_event('rag_job_completed', null, 'system', j.organisation_id,
    'processing_job', p_job_id, '{}'::jsonb);
end $$;

-- 5f. Fail. p_retriable and attempts left: queued again after
--     60 s * 2^(attempt_count - 1). Otherwise terminal: qc_failed when
--     p_error_code starts with 'QC_', else processing_failed.
create function public.rag_fail_processing_job(
  p_job_id uuid, p_worker_id text, p_error_code text, p_error_detail_redacted text, p_retriable boolean)
returns text language plpgsql security definer set search_path to 'public', 'pg_temp' as $$
declare
  j record;
  v_to text;
begin
  if coalesce(trim(p_error_code), '') = '' or p_error_code !~ '^[A-Z][A-Z0-9_]{1,63}$' then
    raise exception 'error code must match ^[A-Z][A-Z0-9_]{1,63}$' using errcode = '22023';
  end if;
  select id, organisation_id, processing_status, claimed_by, attempt_count, maximum_attempts into j
    from public.processing_jobs where id = p_job_id for update;
  if not found then
    raise exception 'job not found' using errcode = 'P0002';
  end if;
  if j.claimed_by is distinct from p_worker_id
     or j.processing_status not in ('parsing','parsed','chunking','chunked') then
    raise exception 'job is % (claimed by another worker or wrong state)', j.processing_status using errcode = '55000';
  end if;
  if p_retriable and j.attempt_count < j.maximum_attempts then
    v_to := 'queued';
    update public.processing_jobs
       set processing_status = 'queued', current_stage = null,
           next_attempt_at = now() + make_interval(secs => 60 * power(2, j.attempt_count - 1)),
           claimed_by = null, claimed_at = null, lease_expires_at = null,
           error_code = p_error_code, error_detail_redacted = left(p_error_detail_redacted, 500)
     where id = p_job_id;
  else
    v_to := case when p_error_code like 'QC\_%' then 'qc_failed' else 'processing_failed' end;
    update public.processing_jobs
       set processing_status = v_to, completed_at = now(), lease_expires_at = null,
           error_code = p_error_code, error_detail_redacted = left(p_error_detail_redacted, 500)
     where id = p_job_id;
  end if;
  perform public.write_audit_event('rag_job_failed', null, 'system', j.organisation_id,
    'processing_job', p_job_id,
    jsonb_build_object('error_code', p_error_code, 'retriable', p_retriable, 'to', v_to,
                       'attempt_count', j.attempt_count));
  return v_to;
end $$;

-- 5g. Cancel request (staff). A queued job is cancelled at once. A running job
--     gets cancel_requested_at; the worker stops at the next durable stage and
--     calls 5h. A terminal job raises 55000. Returns the job status after the call.
create function public.rag_request_job_cancel(p_job_id uuid, p_actor uuid, p_actor_role text)
returns text language plpgsql security definer set search_path to 'public', 'pg_temp' as $$
declare
  j record;
  v_to text;
begin
  select id, organisation_id, processing_status into j
    from public.processing_jobs where id = p_job_id for update;
  if not found then
    raise exception 'job not found' using errcode = 'P0002';
  end if;
  if j.processing_status = 'queued' then
    v_to := 'cancelled';
    update public.processing_jobs
       set processing_status = 'cancelled', cancel_requested_at = now(), completed_at = now()
     where id = p_job_id;
  elsif j.processing_status in ('parsing','parsed','chunking','chunked') then
    v_to := j.processing_status;
    update public.processing_jobs set cancel_requested_at = coalesce(cancel_requested_at, now()) where id = p_job_id;
  else
    raise exception 'job is % and cannot be cancelled', j.processing_status using errcode = '55000';
  end if;
  perform public.write_audit_event('rag_job_cancel_requested', p_actor, p_actor_role, j.organisation_id,
    'processing_job', p_job_id, jsonb_build_object('from', j.processing_status, 'to', v_to));
  return v_to;
end $$;

-- 5h. Worker confirms a requested cancel after its cleanup (guideline 9.3).
create function public.rag_finish_cancelled_job(p_job_id uuid, p_worker_id text)
returns void language plpgsql security definer set search_path to 'public', 'pg_temp' as $$
declare
  j record;
begin
  select id, organisation_id, processing_status, claimed_by, cancel_requested_at into j
    from public.processing_jobs where id = p_job_id for update;
  if not found then
    raise exception 'job not found' using errcode = 'P0002';
  end if;
  if j.claimed_by is distinct from p_worker_id or j.cancel_requested_at is null
     or j.processing_status not in ('parsing','parsed','chunking','chunked') then
    raise exception 'job is % (not held, or no cancel requested)', j.processing_status using errcode = '55000';
  end if;
  update public.processing_jobs
     set processing_status = 'cancelled', completed_at = now(), lease_expires_at = null
   where id = p_job_id;
  perform public.write_audit_event('rag_job_cancelled', null, 'system', j.organisation_id,
    'processing_job', p_job_id, jsonb_build_object('from', j.processing_status));
end $$;

-- 5i. Retry (staff). From processing_failed, qc_failed or cancelled back to
--     queued with a fresh budget of 3 attempts; attempt history and the last
--     error stay. A second active job for the same version raises 23505
--     (processing_jobs_active_identity_uidx).
create function public.rag_retry_processing_job(p_job_id uuid, p_actor uuid, p_actor_role text)
returns void language plpgsql security definer set search_path to 'public', 'pg_temp' as $$
declare
  j record;
begin
  select id, organisation_id, processing_status, attempt_count into j
    from public.processing_jobs where id = p_job_id for update;
  if not found then
    raise exception 'job not found' using errcode = 'P0002';
  end if;
  if j.processing_status not in ('processing_failed','qc_failed','cancelled') then
    raise exception 'job is % and cannot be retried', j.processing_status using errcode = '55000';
  end if;
  update public.processing_jobs
     set processing_status = 'queued', current_stage = null, next_attempt_at = now(),
         maximum_attempts = j.attempt_count + 3, cancel_requested_at = null, completed_at = null,
         claimed_by = null, claimed_at = null, lease_expires_at = null
   where id = p_job_id;
  perform public.write_audit_event('rag_job_retried', p_actor, p_actor_role, j.organisation_id,
    'processing_job', p_job_id, jsonb_build_object('from', j.processing_status));
end $$;

revoke all on function public.rag_requeue_expired_jobs()                                         from public, anon, authenticated;
revoke all on function public.rag_claim_processing_job(text, text, text, text, text, integer, uuid)    from public, anon, authenticated;
revoke all on function public.rag_heartbeat_processing_job(uuid, text, integer)                  from public, anon, authenticated;
revoke all on function public.rag_advance_processing_job(uuid, text, text)                       from public, anon, authenticated;
revoke all on function public.rag_complete_processing_job(uuid, text)                            from public, anon, authenticated;
revoke all on function public.rag_fail_processing_job(uuid, text, text, text, boolean)           from public, anon, authenticated;
revoke all on function public.rag_request_job_cancel(uuid, uuid, text)                           from public, anon, authenticated;
revoke all on function public.rag_finish_cancelled_job(uuid, text)                               from public, anon, authenticated;
revoke all on function public.rag_retry_processing_job(uuid, uuid, text)                         from public, anon, authenticated;
grant execute on function public.rag_requeue_expired_jobs()                                      to service_role;
grant execute on function public.rag_claim_processing_job(text, text, text, text, text, integer, uuid) to service_role;
grant execute on function public.rag_heartbeat_processing_job(uuid, text, integer)               to service_role;
grant execute on function public.rag_advance_processing_job(uuid, text, text)                    to service_role;
grant execute on function public.rag_complete_processing_job(uuid, text)                         to service_role;
grant execute on function public.rag_fail_processing_job(uuid, text, text, text, boolean)        to service_role;
grant execute on function public.rag_request_job_cancel(uuid, uuid, text)                        to service_role;
grant execute on function public.rag_finish_cancelled_job(uuid, text)                            to service_role;
grant execute on function public.rag_retry_processing_job(uuid, uuid, text)                      to service_role;

-- Self-check: the replay fails if any function is callable by the wrong role.
do $$
declare
  f text;
begin
  foreach f in array array[
    'public.rag_requeue_expired_jobs()',
    'public.rag_claim_processing_job(text, text, text, text, text, integer, uuid)',
    'public.rag_heartbeat_processing_job(uuid, text, integer)',
    'public.rag_advance_processing_job(uuid, text, text)',
    'public.rag_complete_processing_job(uuid, text)',
    'public.rag_fail_processing_job(uuid, text, text, text, boolean)',
    'public.rag_request_job_cancel(uuid, uuid, text)',
    'public.rag_finish_cancelled_job(uuid, text)',
    'public.rag_retry_processing_job(uuid, uuid, text)'] loop
    if has_function_privilege('anon', f, 'execute')
       or has_function_privilege('authenticated', f, 'execute')
       or not has_function_privilege('service_role', f, 'execute') then
      raise exception 'B9 S3 grant check: wrong execute privilege on %', f;
    end if;
  end loop;
  foreach f in array array[
    'public.rag_lexical_search(text, text[], integer)',
    'public.rag_record_retrieval_trace(uuid, text, text, uuid[], jsonb, text, text[], jsonb, jsonb)'] loop
    if has_function_privilege('anon', f, 'execute')
       or has_function_privilege('service_role', f, 'execute')
       or not has_function_privilege('authenticated', f, 'execute') then
      raise exception 'B9 S3 grant check: wrong execute privilege on %', f;
    end if;
  end loop;
  if has_table_privilege('service_role', 'public.processing_jobs', 'update')
     or has_table_privilege('service_role', 'public.processing_jobs', 'insert') then
    raise exception 'B9 S3 grant check: service_role can write processing_jobs directly';
  end if;
end $$;
