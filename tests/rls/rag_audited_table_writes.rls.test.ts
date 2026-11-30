// B9-S1-A: the audited-write guard for the seven B9 tables whose sole write path is a
// SECURITY DEFINER function (processing_jobs, document_approvals, embedding_indexes,
// retrieval_index_assignments, pack_versions, pack_sources, pack_source_passages).
// Same posture as the "permanent append-only" block in audited_table_writes.rls.test.ts:
// service_role has BYPASSRLS, so only the table-level REVOKE blocks it. Every denial asserts
// SQLSTATE 42501, never "an error occurred". Also: one round trip per definer function,
// the staff-cannot-call-it check, and a seed.sql parity check (the seed runs only on a reset).
//
// Fixtures carry the prefix B9S1A. Cleanup patterns are narrowed to this file ('w-') so the
// parallel read-scope file's fixtures are never deleted from under it. Audit rows written by
// the definer functions are permanent; that is expected.
//
// Gated: only runs under RLS_TESTS=1.
import { describe, it, expect, beforeAll, afterAll } from 'vitest';
import { readFileSync } from 'node:fs';
import {
  admin,
  createAnonClient,
  createTestUser,
  deleteTestUser,
  sqlSuperuser,
  sqlSuperuserQuery,
  type TestUser,
} from '../helpers/clients';
import { mustDelete } from '../helpers/mustDelete';

const DEFAULT_ORG = '00000000-0000-0000-0000-000000000001';
const BOGUS = '00000000-0000-0000-0000-0000000000ff';
const PERMISSION_DENIED = '42501';
const AUDITED = [
  'processing_jobs',
  'document_approvals',
  'embedding_indexes',
  'retrieval_index_assignments',
  'pack_versions',
  'pack_sources',
  'pack_source_passages',
] as const;
// B9-F1-A: also definer-only. Kept out of AUDITED, which the seed-parity test checks against the first block.
const FORM_TABLES = ['form_templates', 'form_fields', 'form_field_citations'] as const;
const ALL_TABLES = [
  'documents', 'document_versions', 'document_relationships', 'document_approvals',
  'processing_jobs', 'parse_runs', 'parsed_elements', 'chunks',
  'embedding_indexes', 'retrieval_index_assignments',
  'pack_versions', 'pack_sources', 'pack_source_passages',
  'evaluation_cases', 'retrieval_traces',
];

describe.skipIf(!process.env.RLS_TESTS)('B9 RAG audited-table write guard', () => {
  const ts = Date.now();
  const staffEmails: string[] = [];
  let staffUser: TestUser;
  let organiser: TestUser;
  let versionId: string;
  let otherVersionId: string;
  let indexId: string;
  let orgId: string;
  let bodyF: string;
  let bodyG: string;

  const auditTypes = async (subjectId: string) =>
    (
      await sqlSuperuserQuery<{ event_type: string }>(
        'select event_type from public.audit_events where subject_id = $1 order by chain_seq',
        [subjectId],
      )
    ).map((r) => r.event_type);

  beforeAll(async () => {
    staffUser = await createTestUser(`b9s1a-w-staff-${ts}`);
    organiser = await createTestUser(`b9s1a-w-org-${ts}`);
    for (const [u, role] of [
      [staffUser, 'eventar_staff'],
      [organiser, 'organiser_admin'],
    ] as const) {
      const { error } = await admin.from('staff').insert({
        email: u.email,
        role,
        full_name: `B9S1A ${role}`,
        organisation_id: DEFAULT_ORG,
        status: 'active',
      });
      if (error) throw new Error(`staff fixture ${role}: ${error.message}`);
      staffEmails.push(u.email);
    }
    const [doc] = await sqlSuperuserQuery<{ id: string }>(
      `insert into public.documents (scope_type, family, source_filename, source_mime, source_sha256, storage_path)
       values ('global_authority', 'body_rule_source', 'B9S1A.docx', 'application/octet-stream',
               sha256('B9S1A-w-${ts}'::bytea), 'rag/B9S1A/w-${ts}') returning id`,
    );
    const [ver] = await sqlSuperuserQuery<{ id: string }>(
      `insert into public.document_versions (document_id, declared_version, parser_policy_version)
       values ('${doc.id}', 'B9S1A v1', 'p1') returning id`,
    );
    versionId = ver.id;
    const [doc2] = await sqlSuperuserQuery<{ id: string }>(
      `insert into public.documents (scope_type, family, source_filename, source_mime, source_sha256, storage_path)
       values ('global_authority', 'body_rule_source', 'B9S1A.docx', 'application/octet-stream',
               sha256('B9S1A-w-2-${ts}'::bytea), 'rag/B9S1A/w-2-${ts}') returning id`,
    );
    const [ver2] = await sqlSuperuserQuery<{ id: string }>(
      `insert into public.document_versions (document_id, declared_version, parser_policy_version)
       values ('${doc2.id}', 'B9S1A v1', 'p1') returning id`,
    );
    otherVersionId = ver2.id;
    // The assign round trip uses its own organisation, so it can never close a real assignment.
    const { data: org, error: orgErr } = await admin
      .from('organisations')
      .insert({ name: `B9S1A w ${ts}`, slug: `b9s1a-w-${ts}` })
      .select('id')
      .single();
    if (orgErr || !org) throw new Error(`organisation fixture: ${orgErr?.message}`);
    orgId = org.id;
  });

  afterAll(async () => {
    await sqlSuperuser(`
      do $$ begin
        if to_regclass('public.form_templates') is not null then
          delete from public.form_field_citations where field_id in (select f.id from public.form_fields f join public.form_templates t on t.id = f.template_id join public.document_versions v on v.id = t.document_version_id join public.documents d on d.id = v.document_id where d.storage_path like 'rag/B9S1A/w-%');
          delete from public.form_fields where template_id in (select t.id from public.form_templates t join public.document_versions v on v.id = t.document_version_id join public.documents d on d.id = v.document_id where d.storage_path like 'rag/B9S1A/w-%');
          delete from public.form_templates where document_version_id in (select v.id from public.document_versions v join public.documents d on d.id = v.document_id where d.storage_path like 'rag/B9S1A/w-%');
        end if;
      end $$;
      delete from public.retrieval_index_assignments where active_embedding_index_id in (select id from public.embedding_indexes where name like 'B9S1A-w-%');
      delete from public.processing_jobs where idempotency_key like 'B9S1A-w-%';
      delete from public.document_approvals where document_version_id in (select v.id from public.document_versions v join public.documents d on d.id = v.document_id where d.storage_path like 'rag/B9S1A/w-%');
      delete from public.chunks where document_version_id in (select v.id from public.document_versions v join public.documents d on d.id = v.document_id where d.storage_path like 'rag/B9S1A/w-%');
      delete from public.parse_runs where document_version_id in (select v.id from public.document_versions v join public.documents d on d.id = v.document_id where d.storage_path like 'rag/B9S1A/w-%');
      delete from public.embedding_indexes where name like 'B9S1A-w-%';
      delete from public.document_versions where document_id in (select id from public.documents where storage_path like 'rag/B9S1A/w-%');
      delete from public.documents where storage_path like 'rag/B9S1A/w-%';
    `);
    const bodies = [bodyF, bodyG].filter(Boolean);
    if (bodies.length) await mustDelete(admin.from('accrediting_bodies').delete().in('id', bodies), 'B9S1A form bodies');
    if (orgId) await admin.from('organisations').delete().eq('id', orgId);
    if (staffEmails.length) await admin.from('staff').delete().in('email', staffEmails);
    if (staffUser) await deleteTestUser(staffUser);
    if (organiser) await deleteTestUser(organiser);
  });

  for (const table of [...AUDITED, ...FORM_TABLES]) {
    describe(`${table}: no API role writes directly`, () => {
      it('service_role INSERT is 42501', async () => {
        const ins = await admin.from(table).insert({ id: BOGUS });
        expect(ins.error?.code, `${table}: service_role INSERT must be 42501`).toBe(PERMISSION_DENIED);
        expect(ins.error?.message).toContain('permission denied for table');
      });
      it('service_role UPDATE is 42501', async () => {
        const upd = await admin.from(table).update({ id: BOGUS }).eq('id', BOGUS);
        expect(upd.error?.code, `${table}: service_role UPDATE must be 42501`).toBe(PERMISSION_DENIED);
        expect(upd.error?.message).toContain('permission denied for table');
      });
      it('service_role DELETE is 42501', async () => {
        const del = await admin.from(table).delete().eq('id', BOGUS);
        expect(del.error?.code, `${table}: service_role DELETE must be 42501`).toBe(PERMISSION_DENIED);
        expect(del.error?.message).toContain('permission denied for table');
      });
      it('anon and a signed-in organiser INSERT are 42501', async () => {
        for (const client of [createAnonClient(), organiser.client]) {
          const { error } = await client.from(table).insert({ id: BOGUS });
          expect(error?.code).toBe(PERMISSION_DENIED);
          expect(error?.message).toContain('permission denied for table');
        }
      });
    });
  }

  describe('definer functions: positive round trips (service_role)', () => {
    it('rag_enqueue_processing_job is idempotent and audits once', async () => {
      const args = { p_document_version_id: versionId, p_job_type: 'ingest', p_idempotency_key: `B9S1A-w-${ts}` };
      const a = await admin.rpc('rag_enqueue_processing_job', args);
      const b = await admin.rpc('rag_enqueue_processing_job', args);
      expect(a.error).toBeNull();
      expect(b.error).toBeNull();
      expect(typeof a.data).toBe('string');
      expect(b.data).toBe(a.data);
      const types = await auditTypes(a.data as string);
      expect(types.filter((t) => t === 'rag_job_enqueued')).toHaveLength(1);
    });

    it('rag_enqueue_processing_job rejects an idempotency key owned by another document version (22023)', async () => {
      const r = await admin.rpc('rag_enqueue_processing_job', {
        p_document_version_id: otherVersionId,
        p_job_type: 'ingest',
        p_idempotency_key: `B9S1A-w-${ts}`,
      });
      expect(r.error?.code).toBe('22023');
    });

    it('rag_record_document_approval records the approval and flips review_status', async () => {
      const r = await admin.rpc('rag_record_document_approval', {
        p_document_version_id: versionId,
        p_approval_status: 'approved',
        p_approval_basis: 'B9S1A fixture',
      });
      expect(r.error).toBeNull();
      const rows = await sqlSuperuserQuery<{ n: string; review_status: string }>(
        `select (select count(*) from public.document_approvals where id = $1) as n,
                (select review_status from public.document_versions where id = $2) as review_status`,
        [r.data, versionId],
      );
      expect(Number(rows[0].n)).toBe(1);
      expect(rows[0].review_status).toBe('approved');
      expect(await auditTypes(versionId)).toContain('rag_document_approval_recorded');
    });

    it('rag_create_embedding_index creates a draft with an emb_ storage table', async () => {
      const r = await admin.rpc('rag_create_embedding_index', {
        p_name: `B9S1A-w-idx-${ts}`,
        p_provider: 'fixture',
        p_model: 'fixture-model',
        p_dimension: 8,
        p_chunk_version: 'c1',
      });
      expect(r.error).toBeNull();
      indexId = r.data as string;
      const [row] = await sqlSuperuserQuery<{ status: string; storage_table: string }>(
        'select status, storage_table from public.embedding_indexes where id = $1',
        [indexId],
      );
      expect(row.status).toBe('draft');
      expect(row.storage_table).toMatch(/^emb_[0-9a-f]{8}$/);
      expect(await auditTypes(indexId)).toContain('rag_embedding_index_created');
    });

    it('rag_set_embedding_index_status rejects draft to active and walks draft to approved', async () => {
      const bad = await admin.rpc('rag_set_embedding_index_status', { p_index_id: indexId, p_new_status: 'active' });
      expect(bad.error?.code).toBe('22023');
      for (const s of ['building', 'evaluating', 'approved']) {
        const ok = await admin.rpc('rag_set_embedding_index_status', { p_index_id: indexId, p_new_status: s });
        expect(ok.error, `-> ${s}`).toBeNull();
      }
      const [row] = await sqlSuperuserQuery<{ status: string }>(
        'select status from public.embedding_indexes where id = $1',
        [indexId],
      );
      expect(row.status).toBe('approved');
      const types = await auditTypes(indexId);
      expect(types.filter((t) => t === 'rag_embedding_index_status_changed')).toHaveLength(3);
    });

    it('rag_assign_retrieval_index leaves one open assignment and activates the index', async () => {
      const args = {
        p_scope_type: 'organisation_private',
        p_organisation_id: orgId,
        p_document_family: 'body_rule_source',
        p_embedding_index_id: indexId,
      };
      const a = await admin.rpc('rag_assign_retrieval_index', args);
      const b = await admin.rpc('rag_assign_retrieval_index', args);
      expect(a.error).toBeNull();
      expect(b.error).toBeNull();
      const [row] = await sqlSuperuserQuery<{ open: string; total: string; status: string }>(
        `select (select count(*) from public.retrieval_index_assignments where active_embedding_index_id = $1 and effective_to is null) as open,
                (select count(*) from public.retrieval_index_assignments where active_embedding_index_id = $1) as total,
                (select status from public.embedding_indexes where id = $1) as status`,
        [indexId],
      );
      expect(Number(row.open)).toBe(1);
      expect(Number(row.total)).toBe(2);
      expect(row.status).toBe('active');
      expect(await auditTypes(b.data as string)).toContain('rag_index_assigned');
    });

    it('rag_set_embedding_index_status refuses to retire an index with an open assignment (22023)', async () => {
      const r = await admin.rpc('rag_set_embedding_index_status', { p_index_id: indexId, p_new_status: 'retired' });
      expect(r.error?.code).toBe('22023');
      const [row] = await sqlSuperuserQuery<{ status: string }>(
        'select status from public.embedding_indexes where id = $1',
        [indexId],
      );
      expect(row.status).toBe('active');
    });
  });

  describe('definer functions: a signed-in eventar_staff client is denied (42501)', () => {
    const calls: [string, Record<string, unknown>][] = [
      ['rag_enqueue_processing_job', { p_document_version_id: BOGUS, p_job_type: 'ingest', p_idempotency_key: 'B9S1A-w-denied' }],
      ['rag_record_document_approval', { p_document_version_id: BOGUS, p_approval_status: 'approved', p_approval_basis: 'x' }],
      ['rag_create_embedding_index', { p_name: 'B9S1A-w-denied', p_provider: 'x', p_model: 'x', p_dimension: 1, p_chunk_version: 'x' }],
      ['rag_set_embedding_index_status', { p_index_id: BOGUS, p_new_status: 'building' }],
      ['rag_assign_retrieval_index', { p_scope_type: 'global_authority', p_organisation_id: null, p_document_family: 'body_rule_source', p_embedding_index_id: BOGUS }],
      ['rag_create_form_template', { p_document_version_id: BOGUS, p_fill_method: 'acroform', p_page_count: 1, p_extraction_tool_version: 'x', p_value_registry_version: 'vr-1', p_fields: [] }],
      ['rag_add_form_field_citation', { p_field_id: BOGUS, p_chunk_id: BOGUS, p_quote: 'x', p_proposed_by_kind: 'staff' }],
      ['rag_review_form_item', { p_item_kind: 'field', p_item_id: BOGUS, p_decision: 'approved' }],
      ['rag_approve_form_map', { p_template_id: BOGUS }],
    ];
    for (const [fn, args] of calls) {
      it(fn, async () => {
        const { error } = await staffUser.client.rpc(fn, args);
        expect(error?.code).toBe(PERMISSION_DENIED);
        expect(error?.message).toContain('permission denied for function');
      });
    }
  });

  describe('forms definer functions (service_role)', () => {
    const chunk = {} as Record<'F' | 'G', string>;
    const ruleVersion = {} as Record<'F' | 'G', string>;
    let templateVersion: string;
    let approvedTemplate: string;
    let approvedField: string;

    const mkVersion = async (bodyId: string, family: string, path: string) => {
      const [d] = await sqlSuperuserQuery<{ id: string }>(
        `insert into public.documents (scope_type, body_id, owner_organisation_id, family, source_filename, source_mime, source_sha256, storage_path)
         values ('global_authority', $1, null, $2, 'B9S1A.pdf', 'application/pdf', sha256($3::text::bytea), $3) returning id`,
        [bodyId, family, path],
      );
      const [v] = await sqlSuperuserQuery<{ id: string }>(
        `insert into public.document_versions (document_id, declared_version, parser_policy_version)
         values ($1, 'B9S1A v1', 'p1') returning id`,
        [d.id],
      );
      return v.id;
    };
    const approveVersion = async (id: string) => {
      const r = await admin.rpc('rag_record_document_approval', {
        p_document_version_id: id,
        p_approval_status: 'approved',
        p_approval_basis: 'B9S1A fixture',
      });
      if (r.error) throw new Error(`approve version: ${r.error.message}`);
    };

    beforeAll(async () => {
      for (const tag of ['F', 'G'] as const) {
        const [body] = await sqlSuperuserQuery<{ id: string }>(
          `insert into public.accrediting_bodies (organisation_id, short_name, full_name, status, cycle_config, category_taxonomy)
           values ($1, $2, $3, 'active', '{}'::jsonb, '{}'::jsonb) returning id`,
          [DEFAULT_ORG, `B9S1A-${tag}-${ts}`, `B9S1A Body ${tag}`],
        );
        if (tag === 'F') bodyF = body.id;
        else bodyG = body.id;
        const version = await mkVersion(body.id, 'body_rule_source', `rag/B9S1A/w-rule-${tag}-${ts}`);
        ruleVersion[tag] = version;
        const [p] = await sqlSuperuserQuery<{ id: string }>(
          `insert into public.parse_runs (document_version_id, parser_name, parser_version, parser_policy_version)
           values ($1, 'fixture', '0', 'p1') returning id`,
          [version],
        );
        const [c] = await sqlSuperuserQuery<{ id: string }>(
          `insert into public.chunks (document_version_id, parse_run_id, chunk_set_id, chunk_version, ordinal, text, text_for_embedding, content_sha256, token_count)
           values ($1, $2, gen_random_uuid(), 'fixture', 0, $3, $3, sha256($3::text::bytea), 4) returning id`,
          [version, p.id, `B9S1A rule text ${tag}`],
        );
        chunk[tag] = c.id;
        await approveVersion(version);
      }
      templateVersion = await mkVersion(bodyF, 'template_form', `rag/B9S1A/w-tpl-${ts}`);
    });

    const asStaff = () => ({ p_actor: staffUser.id, p_actor_role: 'eventar_staff' });
    const field = (key: string, needsCitation: boolean) => ({
      field_key: key,
      pdf_field_name: key,
      page: 1,
      rect: null,
      label_text: key,
      field_type: 'text',
      required: true,
      condition: null,
      value_source: 'attendee_entered',
      needs_citation: needsCitation,
    });
    const newTemplate = async () => {
      const r = await admin.rpc('rag_create_form_template', {
        p_document_version_id: templateVersion,
        p_fill_method: 'acroform',
        p_page_count: 1,
        p_extraction_tool_version: 'fixture',
        p_value_registry_version: 'vr-1',
        p_fields: [field('name', true), field('note', false)],
        ...asStaff(),
      });
      if (r.error) throw new Error(`create template: ${r.error.message}`);
      const rows = await sqlSuperuserQuery<{ id: string; field_key: string }>(
        'select id, field_key from public.form_fields where template_id = $1 order by ordinal',
        [r.data],
      );
      expect(rows.map((f) => f.field_key)).toEqual(['name', 'note']);
      return { id: r.data as string, name: rows[0].id, note: rows[1].id };
    };
    const cite = (fieldId: string, chunkId: string, quote: string) =>
      admin.rpc('rag_add_form_field_citation', {
        p_field_id: fieldId,
        p_chunk_id: chunkId,
        p_quote: quote,
        p_proposed_by_kind: 'staff',
        ...asStaff(),
      });
    const review = (kind: 'field' | 'citation', id: string) =>
      admin.rpc('rag_review_form_item', { p_item_kind: kind, p_item_id: id, p_decision: 'approved', ...asStaff() });
    const approveMap = (id: string, role = 'eventar_staff') =>
      admin.rpc('rag_approve_form_map', { p_template_id: id, p_actor: staffUser.id, p_actor_role: role });
    const refused = (r: { error: { code?: string; message: string } | null }, message: string) => {
      expect(r.error?.code).toBe('22023');
      expect(r.error?.message).toBe(message);
    };

    it('round trip: create, cite, review, approve, with the audit rows', async () => {
      const t = await newTemplate();
      const c = await cite(t.name, chunk.F, 'B9S1A rule text F');
      expect(c.error).toBeNull();
      for (const [kind, id] of [['field', t.name], ['field', t.note], ['citation', c.data as string]] as const) {
        expect((await review(kind, id)).error, kind).toBeNull();
      }
      await approveVersion(templateVersion);
      const done = await approveMap(t.id);
      expect(done.error).toBeNull();
      expect(done.data).toMatch(/^[0-9a-f]{64}$/);
      const [row] = await sqlSuperuserQuery<{ map_status: string; hash: string; approved_by: string }>(
        `select map_status, encode(map_sha256, 'hex') as hash, approved_by from public.form_templates where id = $1`,
        [t.id],
      );
      expect(row).toEqual({ map_status: 'approved', hash: done.data, approved_by: staffUser.id });
      expect(await auditTypes(t.id)).toEqual(
        expect.arrayContaining(['rag_form_template_created', 'rag_form_map_approved']),
      );
      expect(await auditTypes(c.data as string)).toEqual(
        expect.arrayContaining(['rag_form_citation_added', 'rag_form_item_reviewed']),
      );
      for (const id of [t.name, t.note]) expect(await auditTypes(id)).toContain('rag_form_item_reviewed');
      approvedTemplate = t.id;
      approvedField = t.name;
    });

    it('refuses a quote that is not in the chunk', async () => {
      const t = await newTemplate();
      refused(await cite(t.name, chunk.F, 'B9S1A rule text G'), 'quote is not verbatim in the chunk');
    });

    it('refuses a chunk from another body', async () => {
      const t = await newTemplate();
      refused(await cite(t.name, chunk.G, 'B9S1A rule text G'), 'chunk is not an eligible source for this template');
    });

    it('refuses a chunk of a superseded rule version', async () => {
      const t = await newTemplate();
      const set = (status: string) =>
        sqlSuperuserQuery('update public.document_versions set lifecycle_status = $1 where id = $2', [status, ruleVersion.F]);
      await set('superseded');
      try {
        refused(await cite(t.name, chunk.F, 'B9S1A rule text F'), 'chunk is not an eligible source for this template');
      } finally {
        await set('draft');
      }
    });

    it('refuses to approve a map with a pending field', async () => {
      const t = await newTemplate();
      refused(await approveMap(t.id), 'every field must be approved');
    });

    it('refuses an approval by a body_admin actor role', async () => {
      refused(await approveMap(approvedTemplate, 'body_admin'), 'approval needs an eventar_staff actor');
    });

    it('refuses a review after approval', async () => {
      refused(await review('field', approvedField), 'template map is not a draft');
    });

    // About ten database calls per case; the 5 s default times out under load.
    describe('approval guards', { timeout: 20_000 }, () => {
      // A draft that only the guard under test can stop.
      const readyTemplate = async () => {
        await approveVersion(templateVersion);
        const t = await newTemplate();
        const c = await cite(t.name, chunk.F, 'B9S1A rule text F');
        if (c.error) throw new Error(`cite: ${c.error.message}`);
        for (const [kind, id] of [['field', t.name], ['field', t.note], ['citation', c.data as string]] as const) {
          const r = await review(kind, id);
          if (r.error) throw new Error(`review ${kind}: ${r.error.message}`);
        }
        return t.id;
      };

      it.each(['approved', 'superseded'])('refuses an older draft when a newer map is %s', async (newerStatus) => {
        const older = await readyTemplate();
        const newer = await readyTemplate();
        expect((await approveMap(newer)).error).toBeNull();
        await sqlSuperuserQuery('update public.form_templates set map_status = $1 where id = $2', [newerStatus, newer]);
        refused(await approveMap(older), 'a newer map version is already approved');
      });

      it('approves an older draft when the newer map is only a draft', async () => {
        const older = await readyTemplate();
        await newTemplate();
        expect((await approveMap(older)).error).toBeNull();
      });

      it.each(['effective_from', 'effective_to'])('approves a template version whose %s is today', async (column) => {
        const t = await readyTemplate();
        const set = (value: string) =>
          sqlSuperuserQuery(`update public.document_versions set ${column} = ${value} where id = $1`, [templateVersion]);
        await set('current_date');
        try {
          expect((await approveMap(t)).error).toBeNull();
        } finally {
          await set('null');
        }
      });

      it('pins the text seen when citing, not the stored chunk hash', async () => {
        const setText = (text: string) =>
          sqlSuperuserQuery('update public.chunks set text = $1 where id = $2', [text, chunk.F]);
        const setHash = (text: string) =>
          sqlSuperuserQuery(`update public.chunks set content_sha256 = sha256(convert_to($1, 'UTF8')) where id = $2`, [
            text,
            chunk.F,
          ]);
        await setHash('B9S1A rule text F, other'); // the column now disagrees with the text
        try {
          expect((await approveMap(await readyTemplate())).error).toBeNull();
          const t = await readyTemplate();
          await setText('B9S1A rule text F, other'); // the text now agrees with the stale column
          refused(await approveMap(t), 'an approved citation points at a chunk whose text has changed');
        } finally {
          await setText('B9S1A rule text F');
          await setHash('B9S1A rule text F');
        }
      });

      const unusable = 'template document version is superseded, withdrawn or out of effect';
      it.each([
        ["lifecycle_status = 'superseded'", unusable],
        ["lifecycle_status = 'withdrawn'", unusable],
        ["lifecycle_status = 'archived'", unusable],
        ['effective_from = current_date + 1', unusable],
        ['effective_to = current_date - 1', unusable],
        ["review_status = 'pending'", 'template document version is not approved'],
      ])('refuses a template version with %s', async (change, message) => {
        const t = await readyTemplate();
        const set = (assignment: string) =>
          sqlSuperuserQuery(`update public.document_versions set ${assignment} where id = $1`, [templateVersion]);
        await set(change);
        try {
          refused(await approveMap(t), message);
        } finally {
          await set("lifecycle_status = 'draft', effective_from = null, effective_to = null, review_status = 'approved'");
        }
        expect((await approveMap(t)).error).toBeNull();
      });

      it.each([
        ['keeps the quote and leaves the stored hash', 'Not B9S1A rule text F', false],
        ['drops the quote and updates the stored hash', 'Rewritten.', true],
      ])('refuses a map whose cited chunk %s', async (_case, text, rehash) => {
        const t = await readyTemplate();
        const set = (value: string, withHash: boolean) =>
          sqlSuperuserQuery(
            `update public.chunks set text = $1${withHash ? ", content_sha256 = sha256(convert_to($1, 'UTF8'))" : ''} where id = $2`,
            [value, chunk.F],
          );
        await set(text, rehash);
        try {
          refused(await approveMap(t), 'an approved citation points at a chunk whose text has changed');
        } finally {
          await set('B9S1A rule text F', true);
        }
        expect((await approveMap(t)).error).toBeNull();
      });
    });
  });

  describe('seed.sql mirrors the migration grants', () => {
    const seed = readFileSync('supabase/seed.sql', 'utf8');
    const block = seed.slice(seed.indexOf('-- B9 RAG.'), seed.indexOf('-- B9 forms.'));
    const statements = block.split(';');
    const stmt = (role: string) => statements.find((s) => new RegExp(`from ${role}\\s*$`).test(s.trim())) ?? '';
    const has = (s: string, t: string) => new RegExp(`public\\.${t}\\b`).test(s);

    it('the block exists', () => expect(seed.indexOf('-- B9 RAG.')).toBeGreaterThan(-1));
    for (const t of ALL_TABLES) {
      it(`${t}: revoked from anon and authenticated`, () => {
        expect(has(stmt('anon'), t)).toBe(true);
        expect(has(stmt('authenticated'), t)).toBe(true);
      });
    }
    for (const t of AUDITED) {
      it(`${t}: revoked from service_role`, () => expect(has(stmt('service_role'), t)).toBe(true));
    }
    it('the forms block revokes the three form tables from anon, authenticated and service_role', () => {
      const at = seed.indexOf('-- B9 forms.');
      expect(at).toBeGreaterThan(-1);
      const forms = seed.slice(at).split(';');
      for (const role of ['anon', 'authenticated', 'service_role']) {
        const s = forms.find((x) => new RegExp(`from ${role}\\s*$`).test(x.trim())) ?? '';
        for (const t of FORM_TABLES) expect(has(s, t), `${t} from ${role}`).toBe(true);
      }
    });
  });
});
