// B9-S4-A: the Stage 4 index functions and the three embedding tables
// (migrations 20261211100000 to 20261211130000). Card: docs/plans/2026-08-29-rag-execution-plan.md,
// R5, B9-S4-A, with R5.4 items 5, 6, 11 and 12.
//
// Every refusal asserts its SQLSTATE. The fixture document is global_authority under the HKCP
// body (R5.4 item 6), so no organisation_private chunk ever enters emb_0b6e00f0. The grant
// round-trip uses the parent chunk; the search test keeps a row for the child chunk until teardown.
// Resolver tests use family accreditation_letter, which no card assigns to global_authority.
// Assignment and audit rows written by the definers: assignments are deleted in teardown
// (superuser), audit rows are permanent.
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
  sqlSuperuserQuery,
  type TestUser,
} from '../helpers/clients';

const BOGUS = '00000000-0000-0000-0000-0000000000ff';
const PERMISSION_DENIED = '42501';
const INVALID = '22023';
const NOT_FOUND = 'P0002';
const MOCK = '0b6e00f0-0000-4000-8000-000000000000';
const TABLES = ['emb_0b6e00f0', 'emb_0b6e0001', 'emb_0b6e0002', 'emb_0b6e0003', 'emb_0b6e0004', 'emb_0b6e0005'];
const ORDER = ['draft', 'building', 'evaluating', 'approved', 'active'];
const unit = () => Array.from({ length: 1024 }, (_, i) => (i === 0 ? 1 : 0));
const vectorText = () => `[${unit().join(',')}]`;

// R5.4 item 5: walk the mock index to approved, skipping steps already done; a 22023 from a
// parallel run is fine when the status has meanwhile reached the target.
async function mockApprovedOrActive() {
  const status = async () =>
    (await sqlSuperuserQuery<{ status: string }>('select status from public.embedding_indexes where id = $1', [MOCK]))[0]
      .status;
  for (const step of ['building', 'evaluating', 'approved']) {
    const now = await status();
    if (ORDER.indexOf(now) >= ORDER.indexOf(step)) continue;
    const { error } = await admin.rpc('rag_set_embedding_index_status', { p_index_id: MOCK, p_new_status: step });
    if (error) {
      if (error.code !== INVALID || ORDER.indexOf(await status()) < ORDER.indexOf(step)) {
        throw new Error(`mock index to ${step}: ${error.code} ${error.message}`);
      }
    }
  }
}

describe.skipIf(!process.env.RLS_TESTS)('B9-S4-A index functions and embedding tables', () => {
  const run = fixtureCode('B9S4A');
  const storagePath = `rag/B9S4A/${run}`;
  const traceIds: string[] = [];
  const orgIds: string[] = [];
  const users: TestUser[] = [];
  let staffUser: TestUser;
  let admin1: TestUser;
  let admin2: TestUser;
  let versionId: string;
  let parentId: string;
  let childId: string;

  const resolve = (client: { rpc: typeof admin.rpc }, families: string[], index?: string) =>
    client.rpc('rag_resolve_embedding_index', { p_families: families, ...(index ? { p_index_id: index } : {}) });

  beforeAll(async () => {
    for (const n of [1, 2]) {
      const { data, error } = await admin
        .from('organisations')
        .insert({ name: `B9S4A ${run} ${n}`, slug: `${run.toLowerCase()}-${n}` })
        .select('id')
        .single();
      if (error || !data) throw new Error(`organisation fixture: ${error?.message}`);
      orgIds.push(data.id);
    }
    const person = async (local: string, role: string, org: string) => {
      const u = await createTestUser(`b9s4a-${local}-${run.toLowerCase()}`);
      users.push(u);
      const { error } = await admin
        .from('staff')
        .insert({ email: u.email, role, full_name: `B9S4A ${role}`, organisation_id: org, status: 'active' });
      if (error) throw new Error(`staff fixture: ${error.message}`);
      return u;
    };
    staffUser = await person('staff', 'eventar_staff', orgIds[0]);
    admin1 = await person('admin1', 'body_admin', orgIds[0]);
    admin2 = await person('admin2', 'body_admin', orgIds[1]);

    const [doc] = await sqlSuperuserQuery<{ id: string }>(
      `insert into public.documents (scope_type, body_id, family, source_filename, source_mime, source_sha256, storage_path)
       values ('global_authority',
               (select id from public.accrediting_bodies where short_name = 'HKCP' limit 1),
               'body_rule_source', 'B9S4A.pdf', 'application/pdf', sha256(convert_to($1, 'UTF8')), $1)
       returning id`,
      [storagePath],
    );
    const [ver] = await sqlSuperuserQuery<{ id: string }>(
      `insert into public.document_versions (document_id, declared_version, parser_policy_version, review_status, lifecycle_status)
       values ($1, 'B9S4A v1', 'pdf-pypdf-v1', 'approved', 'active') returning id`,
      [doc.id],
    );
    versionId = ver.id;
    const [pr] = await sqlSuperuserQuery<{ id: string }>(
      `insert into public.parse_runs (document_version_id, parser_name, parser_version, parser_policy_version, status)
       values ($1, 'pypdf', 'fixture', 'pdf-pypdf-v1', 'approved') returning id`,
      [versionId],
    );
    const chunkSetId = randomUUID();
    const insertChunk = async (ordinal: number, text: string, parent: string | null) =>
      (
        await sqlSuperuserQuery<{ id: string }>(
          `insert into public.chunks (document_version_id, parse_run_id, chunk_set_id, chunk_version, parent_chunk_id,
                                      ordinal, text, text_for_embedding, content_sha256, token_count)
           values ($1, $2, $3, 'hier-v1+hk-regulator-v1', $4, $5, $6,
                   E'HKCP | proof | v1 | effective n/a\\n5\\n\\n' || $6, sha256(convert_to($6, 'UTF8')), 8)
           returning id`,
          [versionId, pr.id, chunkSetId, parent, ordinal, text],
        )
      )[0].id;
    parentId = await insertChunk(0, 'Embedding proof', null);
    childId = await insertChunk(1, 'Embedding proof earns 5 points per year.', parentId);
    await sqlSuperuserQuery('update public.document_versions set active_chunk_set_id = $1 where id = $2', [
      chunkSetId,
      versionId,
    ]);
    // The search fixture row, kept until teardown.
    const { error } = await admin.from('emb_0b6e00f0').insert({
      chunk_id: childId,
      embedding: vectorText(),
      content_sha256: `\\x${'00'.repeat(32)}`,
    });
    if (error) throw new Error(`embedding fixture: ${error.message}`);
    await mockApprovedOrActive();
  });

  afterAll(async () => {
    if (traceIds.length) {
      await sqlSuperuserQuery('delete from public.retrieval_traces where query_id = any($1::uuid[])', [traceIds]);
    }
    if (orgIds.length) {
      await sqlSuperuserQuery('delete from public.retrieval_index_assignments where organisation_id = any($1::uuid[])', [orgIds]);
    }
    if (versionId) {
      await sqlSuperuserQuery('update public.document_versions set active_chunk_set_id = null where id = $1', [versionId]);
      await sqlSuperuserQuery('delete from public.chunks where document_version_id = $1 and parent_chunk_id is not null', [versionId]);
      await sqlSuperuserQuery('delete from public.chunks where document_version_id = $1', [versionId]);
      await sqlSuperuserQuery('delete from public.parse_runs where document_version_id = $1', [versionId]);
      await sqlSuperuserQuery('delete from public.document_versions where id = $1', [versionId]);
    }
    await sqlSuperuserQuery('delete from public.documents where storage_path = $1', [storagePath]);
    for (const u of users) {
      await admin.from('staff').delete().eq('email', u.email);
      await deleteTestUser(u);
    }
    if (orgIds.length) await admin.from('organisations').delete().in('id', orgIds);

    const [left] = await sqlSuperuserQuery<Record<string, string>>(
      `select (select count(*) from public.retrieval_traces where query_id = any($1::uuid[])) as traces,
              (select count(*) from public.retrieval_index_assignments where organisation_id = any($2::uuid[])) as assignments,
              (select count(*) from public.emb_0b6e00f0 where chunk_id = any($3::uuid[])) as embeddings,
              (select count(*) from public.chunks where document_version_id = $4) as chunks,
              (select count(*) from public.documents where storage_path = $5) as documents,
              (select count(*) from public.staff where organisation_id = any($2::uuid[])) as staff,
              (select count(*) from auth.users where id = any($6::uuid[])) as users,
              (select count(*) from public.organisations where id = any($2::uuid[])) as organisations`,
      [traceIds, orgIds, [childId ?? BOGUS, parentId ?? BOGUS], versionId ?? BOGUS, storagePath, users.map((u) => u.id)],
    );
    for (const [table, n] of Object.entries(left)) expect(Number(n), `${table} left behind`).toBe(0);
  });

  describe('embedding table grants', () => {
    for (const t of TABLES) {
      it(`${t}: authenticated insert, anon select and service_role update are 42501`, async () => {
        const ins = await staffUser.client
          .from(t)
          .insert({ chunk_id: parentId, embedding: vectorText(), content_sha256: `\\x${'00'.repeat(32)}` });
        expect(ins.error?.code).toBe(PERMISSION_DENIED);
        const sel = await createAnonClient().from(t).select('chunk_id').limit(1);
        expect(sel.error?.code).toBe(PERMISSION_DENIED);
        const upd = await admin.from(t).update({ content_sha256: `\\x${'11'.repeat(32)}` }).eq('chunk_id', parentId);
        expect(upd.error?.code).toBe(PERMISSION_DENIED);
      });

      it(`${t}: service_role insert then delete round-trips`, async () => {
        const ins = await admin
          .from(t)
          .insert({ chunk_id: parentId, embedding: vectorText(), content_sha256: `\\x${'00'.repeat(32)}` });
        expect(ins.error).toBeNull();
        const del = await admin.from(t).delete().eq('chunk_id', parentId).select('chunk_id');
        expect(del.error).toBeNull();
        expect(del.data).toEqual([{ chunk_id: parentId }]);
      });
    }

    it('has_table_privilege: service_role cannot update, can insert; anon cannot select', async () => {
      for (const t of TABLES) {
        const [row] = await sqlSuperuserQuery<{ upd: boolean; ins: boolean; anon_sel: boolean }>(
          `select has_table_privilege('service_role', $1, 'update') as upd,
                  has_table_privilege('service_role', $1, 'insert') as ins,
                  has_table_privilege('anon', $1, 'select') as anon_sel`,
          [`public.${t}`],
        );
        expect(row, t).toEqual({ upd: false, ins: true, anon_sel: false });
      }
    });
  });

  describe('rag_vector_search_0b6e00f0', () => {
    it('eventar_staff gets the fixture chunk first, with rank 1', async () => {
      const { data, error } = await staffUser.client.rpc('rag_vector_search_0b6e00f0', {
        p_embedding: unit(),
        p_families: ['body_rule_source'],
      });
      expect(error).toBeNull();
      const rows = data as { chunk_id: string; rank: number; scope_type: string }[];
      expect(rows[0].chunk_id).toBe(childId);
      expect(rows[0].rank).toBeCloseTo(1, 5);
      expect(rows[0].scope_type).toBe('global_authority');
      expect(rows.map((r) => r.chunk_id)).not.toContain(parentId);
    });

    it('anon and service_role are 42501', async () => {
      for (const client of [createAnonClient(), admin]) {
        const { error } = await client.rpc('rag_vector_search_0b6e00f0', { p_embedding: unit(), p_families: ['body_rule_source'] });
        expect(error?.code).toBe(PERMISSION_DENIED);
      }
    });
  });

  describe('rag_resolve_embedding_index', () => {
    it('no assignment: organisation 1 gets 0 rows', async () => {
      const { data, error } = await resolve(admin1.client, ['accreditation_letter']);
      expect(error).toBeNull();
      expect(data).toEqual([]);
    });

    it('after an organisation_private assignment, organisation 1 gets it and organisation 2 does not', async () => {
      const { error: assignErr } = await admin.rpc('rag_assign_retrieval_index', {
        p_scope_type: 'organisation_private',
        p_organisation_id: orgIds[0],
        p_document_family: 'accreditation_letter',
        p_embedding_index_id: MOCK,
      });
      expect(assignErr).toBeNull();
      const mine = await resolve(admin1.client, ['accreditation_letter']);
      expect(mine.error).toBeNull();
      expect(mine.data).toEqual([
        expect.objectContaining({ document_family: 'accreditation_letter', embedding_index_id: MOCK, storage_table: 'emb_0b6e00f0' }),
      ]);
      const theirs = await resolve(admin2.client, ['accreditation_letter']);
      expect(theirs.error).toBeNull();
      expect(theirs.data).toEqual([]);
    });

    it('override: eventar_staff gets one row per family; body_admin is 42501; an unknown index is 22023', async () => {
      const ok = await resolve(staffUser.client, ['accreditation_letter', 'body_rule_source'], MOCK);
      expect(ok.error).toBeNull();
      expect((ok.data as { embedding_index_id: string }[]).map((r) => r.embedding_index_id)).toEqual([MOCK, MOCK]);
      const refused = await resolve(admin1.client, ['accreditation_letter'], MOCK);
      expect(refused.error?.code).toBe(PERMISSION_DENIED);
      const unknown = await resolve(staffUser.client, ['accreditation_letter'], randomUUID());
      expect(unknown.error?.code).toBe(INVALID);
    });

    it('anon and service_role are 42501', async () => {
      for (const client of [createAnonClient(), admin]) {
        const { error } = await resolve(client, ['accreditation_letter']);
        expect(error?.code).toBe(PERMISSION_DENIED);
      }
    });
  });

  describe('rag_close_retrieval_index_assignment', () => {
    it('authenticated is 42501; service_role closes it; a second close is P0002', async () => {
      const args = { p_scope_type: 'organisation_private', p_organisation_id: orgIds[0], p_document_family: 'accreditation_letter' };
      const refused = await staffUser.client.rpc('rag_close_retrieval_index_assignment', args);
      expect(refused.error?.code).toBe(PERMISSION_DENIED);
      const closed = await admin.rpc('rag_close_retrieval_index_assignment', args);
      expect(closed.error).toBeNull();
      const after = await resolve(admin1.client, ['accreditation_letter']);
      expect(after.data).toEqual([]);
      const [audit] = await sqlSuperuserQuery<{ n: string }>(
        `select count(*) as n from public.audit_events where event_type = 'rag_index_assignment_closed' and subject_id = $1`,
        [closed.data],
      );
      expect(Number(audit.n)).toBe(1);
      const again = await admin.rpc('rag_close_retrieval_index_assignment', args);
      expect(again.error?.code).toBe(NOT_FOUND);
    });
  });

  describe('rag_record_retrieval_trace v2', () => {
    it('stores vector_ranks and fused_ranks', async () => {
      const id = randomUUID();
      traceIds.push(id);
      const { error } = await staffUser.client.rpc('rag_record_retrieval_trace', {
        p_query_id: id,
        p_redacted_query: 'embedding proof',
        p_use_case: 'rule_lookup',
        p_candidate_chunk_ids: [childId],
        p_lexical_ranks: {},
        p_gate_status: 'pass',
        p_gate_reasons: [],
        p_pipeline_versions: { embedding_index: 'mock-hash-1024' },
        p_latency_by_stage: {},
        p_vector_ranks: { [childId]: 1 },
        p_fused_ranks: { [childId]: 1 },
      });
      expect(error).toBeNull();
      const [row] = await sqlSuperuserQuery<{ vector_ranks: Record<string, number>; fused_ranks: Record<string, number> }>(
        'select vector_ranks, fused_ranks from public.retrieval_traces where query_id = $1',
        [id],
      );
      expect(row).toEqual({ vector_ranks: { [childId]: 1 }, fused_ranks: { [childId]: 1 } });
    });
  });
});
