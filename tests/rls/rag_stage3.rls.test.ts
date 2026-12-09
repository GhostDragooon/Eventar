// B9-S3-A: the Stage 3 lexical index, lexical search, retrieval trace definer and the nine
// processing-job definers (migration 20261208100000_rag_stage3_lexical_and_jobs.sql).
// Card: docs/plans/2026-08-29-rag-execution-plan.md, R4, B9-S3-A.
//
// Every refusal asserts its SQLSTATE (42501 grant or staff check, 55000 state, 23505 identity).
// Search assertions look only at the fixture version: other ingested documents may match too.
// Jobs are claimed with p_document_version_id, so this file never takes another caller's job.
// rag_requeue_expired_jobs has no filter by design; on the local stack it may requeue another
// expired job too, which is what the function is for.
//
// Fixtures carry this run's fixtureCode('B9S3A'). Audit rows written by the definers are
// permanent; that is expected.
//
// Gated: only runs under RLS_TESTS=1.
import { describe, it, expect, beforeAll, afterAll } from 'vitest';
import { randomUUID } from 'node:crypto';
import {
  admin,
  createAnonClient,
  createTestUser,
  deleteTestUser,
  fixtureCode,
  sqlSuperuser,
  sqlSuperuserQuery,
  type TestUser,
} from '../helpers/clients';

const BOGUS = '00000000-0000-0000-0000-0000000000ff';
const PERMISSION_DENIED = '42501';
const WRONG_STATE = '55000';

const JOB_CALLS: [string, Record<string, unknown>][] = [
  ['rag_requeue_expired_jobs', {}],
  ['rag_claim_processing_job', { p_worker_id: 'w', p_worker_version: 'x', p_parser_policy_version: 'x', p_chunk_version: 'x' }],
  ['rag_heartbeat_processing_job', { p_job_id: BOGUS, p_worker_id: 'w' }],
  ['rag_advance_processing_job', { p_job_id: BOGUS, p_worker_id: 'w', p_to_status: 'parsed' }],
  ['rag_complete_processing_job', { p_job_id: BOGUS, p_worker_id: 'w' }],
  ['rag_fail_processing_job', { p_job_id: BOGUS, p_worker_id: 'w', p_error_code: 'PARSE_ERROR', p_error_detail_redacted: 'x', p_retriable: false }],
  ['rag_request_job_cancel', { p_job_id: BOGUS, p_actor: null, p_actor_role: 'system' }],
  ['rag_finish_cancelled_job', { p_job_id: BOGUS, p_worker_id: 'w' }],
  ['rag_retry_processing_job', { p_job_id: BOGUS, p_actor: null, p_actor_role: 'system' }],
];

describe.skipIf(!process.env.RLS_TESTS)('B9-S3-A lexical search, trace and job definers', () => {
  const run = fixtureCode('B9S3A');
  const keyPrefix = `B9S3A-${run}-`;
  const storagePath = `rag/B9S3A/${run}`;
  const traceIds: string[] = [];
  let staffUser: TestUser;
  let noStaffUser: TestUser;
  let orgId: string;
  let docId: string;
  let versionId: string;
  let parseRunId: string;
  let parentId: string;
  let childId: string;

  const lexical = (client: { rpc: typeof admin.rpc }, families: string[]) =>
    client.rpc('rag_lexical_search', { p_query: 'journal reading', p_families: families });

  const traceArgs = (queryId: string) => ({
    p_query_id: queryId,
    p_redacted_query: 'journal reading',
    p_use_case: 'rule_lookup',
    p_candidate_chunk_ids: [childId],
    p_lexical_ranks: { [childId]: 1 },
    p_gate_status: 'pass',
    p_gate_reasons: [],
    p_pipeline_versions: { gate: 'gate-v0-uncalibrated' },
    p_latency_by_stage: {},
  });

  const claim = (extra: Record<string, unknown> = {}) =>
    admin.rpc('rag_claim_processing_job', {
      p_worker_id: 'w1',
      p_worker_version: 'ingest-1',
      p_parser_policy_version: 'pdf-pypdf-v1',
      p_chunk_version: 'hier-v1+hk-regulator-v1',
      p_document_version_id: versionId,
      ...extra,
    });

  const job = async (id: string) =>
    (
      await sqlSuperuserQuery<{
        processing_status: string;
        current_stage: string | null;
        completed_at: Date | null;
        attempt_count: number;
        error_code: string | null;
      }>(
        'select processing_status, current_stage, completed_at, attempt_count, error_code from public.processing_jobs where id = $1',
        [id],
      )
    )[0];

  beforeAll(async () => {
    const { data: org, error: orgErr } = await admin
      .from('organisations')
      .insert({ name: `B9S3A ${run}`, slug: run.toLowerCase() })
      .select('id')
      .single();
    if (orgErr || !org) throw new Error(`organisation fixture: ${orgErr?.message}`);
    orgId = org.id;

    staffUser = await createTestUser(`b9s3a-staff-${run.toLowerCase()}`);
    noStaffUser = await createTestUser(`b9s3a-nostaff-${run.toLowerCase()}`);
    const { error: staffErr } = await admin.from('staff').insert({
      email: staffUser.email,
      role: 'eventar_staff',
      full_name: 'B9S3A eventar_staff',
      organisation_id: orgId,
      status: 'active',
    });
    if (staffErr) throw new Error(`staff fixture: ${staffErr.message}`);

    const [doc] = await sqlSuperuserQuery<{ id: string }>(
      `insert into public.documents (scope_type, body_id, family, source_filename, source_mime, source_sha256, storage_path)
       values ('global_authority',
               (select id from public.accrediting_bodies where short_name = 'HKCP' limit 1),
               'body_rule_source', 'B9S3A.pdf', 'application/pdf', sha256(convert_to($1, 'UTF8')), $1)
       returning id`,
      [storagePath],
    );
    docId = doc.id;
    const [ver] = await sqlSuperuserQuery<{ id: string }>(
      `insert into public.document_versions (document_id, declared_version, parser_policy_version, review_status, lifecycle_status)
       values ($1, 'B9S3A v1', 'pdf-pypdf-v1', 'approved', 'active') returning id`,
      [docId],
    );
    versionId = ver.id;
    const [pr] = await sqlSuperuserQuery<{ id: string }>(
      `insert into public.parse_runs (document_version_id, parser_name, parser_version, parser_policy_version, status)
       values ($1, 'pypdf', 'fixture', 'pdf-pypdf-v1', 'approved') returning id`,
      [versionId],
    );
    parseRunId = pr.id;
    const chunkSetId = randomUUID();
    const insertChunk = async (ordinal: number, text: string, parent: string | null) =>
      (
        await sqlSuperuserQuery<{ id: string }>(
          `insert into public.chunks (document_version_id, parse_run_id, chunk_set_id, chunk_version, parent_chunk_id,
                                      ordinal, text, text_for_embedding, content_sha256, token_count)
           values ($1, $2, $3, 'hier-v1+hk-regulator-v1', $4, $5, $6,
                   E'HKCP | proof | v1 | effective n/a\\n5\\n\\n' || $6, sha256(convert_to($6, 'UTF8')), 8)
           returning id`,
          [versionId, parseRunId, chunkSetId, parent, ordinal, text],
        )
      )[0].id;
    parentId = await insertChunk(0, 'Journal reading', null);
    childId = await insertChunk(1, 'Journal reading earns 5 points per year.', parentId);
    await sqlSuperuserQuery('update public.document_versions set active_chunk_set_id = $1 where id = $2', [
      chunkSetId,
      versionId,
    ]);
  });

  afterAll(async () => {
    if (traceIds.length) {
      await sqlSuperuserQuery('delete from public.retrieval_traces where query_id = any($1::uuid[])', [traceIds]);
    }
    await sqlSuperuserQuery('delete from public.processing_jobs where starts_with(idempotency_key, $1)', [keyPrefix]);
    if (versionId) {
      await sqlSuperuserQuery('update public.document_versions set active_chunk_set_id = null where id = $1', [versionId]);
      await sqlSuperuserQuery('delete from public.chunks where document_version_id = $1 and parent_chunk_id is not null', [versionId]);
      await sqlSuperuserQuery('delete from public.chunks where document_version_id = $1', [versionId]);
      await sqlSuperuserQuery('delete from public.parse_runs where document_version_id = $1', [versionId]);
      await sqlSuperuserQuery('delete from public.document_versions where id = $1', [versionId]);
    }
    await sqlSuperuserQuery('delete from public.documents where storage_path = $1', [storagePath]);
    if (staffUser) await admin.from('staff').delete().eq('email', staffUser.email);
    if (staffUser) await deleteTestUser(staffUser);
    if (noStaffUser) await deleteTestUser(noStaffUser);
    if (orgId) await admin.from('organisations').delete().eq('id', orgId);

    const [left] = await sqlSuperuserQuery<Record<string, string>>(
      `select (select count(*) from public.retrieval_traces where query_id = any($1::uuid[])) as traces,
              (select count(*) from public.processing_jobs where starts_with(idempotency_key, $2)) as jobs,
              (select count(*) from public.chunks where document_version_id = $3) as chunks,
              (select count(*) from public.parse_runs where document_version_id = $3) as parse_runs,
              (select count(*) from public.document_versions where id = $3) as versions,
              (select count(*) from public.documents where storage_path = $4) as documents,
              (select count(*) from public.staff where organisation_id = $5) as staff,
              (select count(*) from auth.users where id = any($6::uuid[])) as users,
              (select count(*) from public.organisations where id = $5) as organisations`,
      [traceIds, keyPrefix, versionId ?? BOGUS, storagePath, orgId ?? BOGUS, [staffUser?.id ?? BOGUS, noStaffUser?.id ?? BOGUS]],
    );
    for (const [table, n] of Object.entries(left)) expect(Number(n), `${table} left behind`).toBe(0);
  });

  describe('execute grants', () => {
    for (const [fn, args] of JOB_CALLS) {
      it(`${fn}: anon and authenticated are 42501`, async () => {
        for (const client of [createAnonClient(), staffUser.client]) {
          const { error } = await client.rpc(fn, args);
          expect(error?.code, fn).toBe(PERMISSION_DENIED);
          expect(error?.message).toContain('permission denied for function');
        }
      });
    }

    it('rag_lexical_search: anon and service_role are 42501', async () => {
      for (const client of [createAnonClient(), admin]) {
        const { error } = await lexical(client, ['body_rule_source']);
        expect(error?.code).toBe(PERMISSION_DENIED);
        expect(error?.message).toContain('permission denied for function');
      }
    });

    it('rag_record_retrieval_trace: anon and service_role are 42501', async () => {
      for (const client of [createAnonClient(), admin]) {
        const { error } = await client.rpc('rag_record_retrieval_trace', traceArgs(randomUUID()));
        expect(error?.code).toBe(PERMISSION_DENIED);
        expect(error?.message).toContain('permission denied for function');
      }
    });
  });

  describe('rag_lexical_search', () => {
    it('returns the child chunk only, with its eligibility columns', async () => {
      const { data, error } = await lexical(staffUser.client, ['body_rule_source']);
      expect(error).toBeNull();
      const mine = (data as { chunk_id: string; document_version_id: string; rank: number; review_status: string; scope_type: string }[])
        .filter((r) => r.document_version_id === versionId);
      expect(mine.map((r) => r.chunk_id)).toEqual([childId]);
      expect(mine[0].rank).toBeGreaterThan(0);
      expect(mine[0].review_status).toBe('approved');
      expect(mine[0].scope_type).toBe('global_authority');
      expect(mine.map((r) => r.chunk_id)).not.toContain(parentId);
    });

    it('filters by family', async () => {
      const { data, error } = await lexical(staffUser.client, ['accreditation_letter']);
      expect(error).toBeNull();
      expect((data as { document_version_id: string }[]).filter((r) => r.document_version_id === versionId)).toEqual([]);
    });

    it('a signed-in user with no staff row sees no rows at all', async () => {
      const { data, error } = await lexical(noStaffUser.client, ['body_rule_source']);
      expect(error).toBeNull();
      expect(data).toEqual([]);
    });
  });

  describe('rag_record_retrieval_trace', () => {
    it('a signed-in user with no staff row is 42501', async () => {
      const queryId = randomUUID();
      traceIds.push(queryId);
      const { error } = await noStaffUser.client.rpc('rag_record_retrieval_trace', traceArgs(queryId));
      expect(error?.code).toBe(PERMISSION_DENIED);
    });

    it('staff: writes the row with caller and scope from the staff row', async () => {
      const queryId = randomUUID();
      traceIds.push(queryId);
      const { data, error } = await staffUser.client.rpc('rag_record_retrieval_trace', traceArgs(queryId));
      expect(error).toBeNull();
      expect(data).toBe(queryId);
      const [row] = await sqlSuperuserQuery<Record<string, string | null>>(
        `select caller_id, resolved_organisation_scope, original_query, resolved_query_class, classification_source
           from public.retrieval_traces where query_id = $1`,
        [queryId],
      );
      expect(row).toEqual({
        caller_id: staffUser.id,
        resolved_organisation_scope: orgId,
        original_query: null,
        resolved_query_class: 'requirement',
        classification_source: 'default',
      });
    });
  });

  describe('processing-job definers (service_role)', () => {
    let jobA: string;
    let jobB: string;

    it('enqueue, then a second active job for the version is 23505', async () => {
      const a = await admin.rpc('rag_enqueue_processing_job', {
        p_document_version_id: versionId,
        p_job_type: 'ingest',
        p_idempotency_key: `${keyPrefix}1`,
      });
      expect(a.error).toBeNull();
      jobA = a.data as string;
      const b = await admin.rpc('rag_enqueue_processing_job', {
        p_document_version_id: versionId,
        p_job_type: 'ingest',
        p_idempotency_key: `${keyPrefix}2`,
      });
      expect(b.error?.code).toBe('23505');
    });

    it('claim returns the job once', async () => {
      const first = await claim();
      expect(first.error).toBeNull();
      expect(first.data).toEqual([{ job_id: jobA, document_version_id: versionId, attempt_count: 1 }]);
      const second = await claim();
      expect(second.error).toBeNull();
      expect(second.data).toEqual([]);
    });

    it('another worker cannot heartbeat; a skipped step is 55000', async () => {
      const hb = await admin.rpc('rag_heartbeat_processing_job', { p_job_id: jobA, p_worker_id: 'w2' });
      expect(hb.error?.code).toBe(WRONG_STATE);
      const adv = await admin.rpc('rag_advance_processing_job', { p_job_id: jobA, p_worker_id: 'w1', p_to_status: 'chunked' });
      expect(adv.error?.code).toBe(WRONG_STATE);
    });

    it('advances to chunked and completes as indexed', async () => {
      for (const s of ['parsed', 'chunking', 'chunked']) {
        const r = await admin.rpc('rag_advance_processing_job', { p_job_id: jobA, p_worker_id: 'w1', p_to_status: s });
        expect(r.error, `-> ${s}`).toBeNull();
      }
      const done = await admin.rpc('rag_complete_processing_job', { p_job_id: jobA, p_worker_id: 'w1' });
      expect(done.error).toBeNull();
      const row = await job(jobA);
      expect(row.processing_status).toBe('indexed');
      expect(row.current_stage).toBe('index');
      expect(row.completed_at).not.toBeNull();
    });

    it('a retriable failure requeues with a 60 s backoff', async () => {
      const e = await admin.rpc('rag_enqueue_processing_job', {
        p_document_version_id: versionId,
        p_job_type: 'ingest',
        p_idempotency_key: `${keyPrefix}3`,
      });
      expect(e.error).toBeNull();
      jobB = e.data as string;
      expect((await claim()).data).toEqual([{ job_id: jobB, document_version_id: versionId, attempt_count: 1 }]);
      const f = await admin.rpc('rag_fail_processing_job', {
        p_job_id: jobB,
        p_worker_id: 'w1',
        p_error_code: 'PARSE_ERROR',
        p_error_detail_redacted: 'x',
        p_retriable: true,
      });
      expect(f.error).toBeNull();
      expect(f.data).toBe('queued');
      const [{ s }] = await sqlSuperuserQuery<{ s: number }>(
        'select extract(epoch from next_attempt_at - now())::float8 as s from public.processing_jobs where id = $1',
        [jobB],
      );
      expect(s).toBeGreaterThanOrEqual(55);
      expect(s).toBeLessThanOrEqual(65);
    });

    it('the second claim counts attempt 2; a QC failure ends in qc_failed', async () => {
      await sqlSuperuser(`update public.processing_jobs set next_attempt_at = now() where id = '${jobB}'`);
      const c = await claim();
      expect(c.error).toBeNull();
      expect(c.data).toEqual([{ job_id: jobB, document_version_id: versionId, attempt_count: 2 }]);
      const f = await admin.rpc('rag_fail_processing_job', {
        p_job_id: jobB,
        p_worker_id: 'w1',
        p_error_code: 'QC_EMPTY',
        p_error_detail_redacted: 'x',
        p_retriable: false,
      });
      expect(f.error).toBeNull();
      expect(f.data).toBe('qc_failed');
    });

    it('retry requeues once; a second retry is 55000', async () => {
      const r1 = await admin.rpc('rag_retry_processing_job', { p_job_id: jobB, p_actor: null, p_actor_role: 'system' });
      expect(r1.error).toBeNull();
      expect((await job(jobB)).processing_status).toBe('queued');
      const r2 = await admin.rpc('rag_retry_processing_job', { p_job_id: jobB, p_actor: null, p_actor_role: 'system' });
      expect(r2.error?.code).toBe(WRONG_STATE);
    });

    it('cancel of a queued job is immediate; cancel of a running job is finished by the worker', async () => {
      const cancel = () =>
        admin.rpc('rag_request_job_cancel', { p_job_id: jobB, p_actor: null, p_actor_role: 'system' });
      const q = await cancel();
      expect(q.error).toBeNull();
      expect(q.data).toBe('cancelled');

      expect((await admin.rpc('rag_retry_processing_job', { p_job_id: jobB, p_actor: null, p_actor_role: 'system' })).error).toBeNull();
      const c = await claim();
      expect(c.error).toBeNull();
      expect((c.data as { job_id: string }[]).map((r) => r.job_id)).toEqual([jobB]);

      const running = await cancel();
      expect(running.error).toBeNull();
      expect(running.data).toBe('parsing');
      const hb = await admin.rpc('rag_heartbeat_processing_job', { p_job_id: jobB, p_worker_id: 'w1' });
      expect(hb.error).toBeNull();
      expect(hb.data).toBe(true);
      const fin = await admin.rpc('rag_finish_cancelled_job', { p_job_id: jobB, p_worker_id: 'w1' });
      expect(fin.error).toBeNull();
      expect((await job(jobB)).processing_status).toBe('cancelled');
    });

    it('an expired lease is requeued with LEASE_EXPIRED', async () => {
      expect((await admin.rpc('rag_retry_processing_job', { p_job_id: jobB, p_actor: null, p_actor_role: 'system' })).error).toBeNull();
      const c = await claim({ p_lease_seconds: 10 });
      expect(c.error).toBeNull();
      expect((c.data as { job_id: string }[]).map((r) => r.job_id)).toEqual([jobB]);
      await sqlSuperuser(`update public.processing_jobs set lease_expires_at = now() - interval '1 minute' where id = '${jobB}'`);
      const r = await admin.rpc('rag_requeue_expired_jobs', {});
      expect(r.error).toBeNull();
      expect(r.data as number).toBeGreaterThanOrEqual(1);
      const row = await job(jobB);
      expect(row.processing_status).toBe('queued');
      expect(row.error_code).toBe('LEASE_EXPIRED');
    });

    it('a direct UPDATE of processing_jobs as service_role is 42501', async () => {
      const { error } = await admin.from('processing_jobs').update({ error_code: 'X' }).eq('id', jobB);
      expect(error?.code).toBe(PERMISSION_DENIED);
      expect(error?.message).toContain('permission denied for table');
    });
  });
});
