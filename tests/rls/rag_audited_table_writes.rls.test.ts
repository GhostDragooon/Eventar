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
// Definer-only since 20261126140000: rag_link_form_revision is the one write path.
const LINK_TABLE = 'document_relationships';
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
      delete from public.document_relationships where source_document_version_id in (select v.id from public.document_versions v join public.documents d on d.id = v.document_id where d.storage_path like 'rag/B9S1A/w-%') or target_document_version_id in (select v.id from public.document_versions v join public.documents d on d.id = v.document_id where d.storage_path like 'rag/B9S1A/w-%');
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

  for (const table of [...AUDITED, ...FORM_TABLES, LINK_TABLE]) {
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
      ['rag_link_form_revision', { p_document_version_id: BOGUS, p_superseded_template_id: BOGUS }],
      ['rag_unlink_form_revision', { p_superseded_template_id: BOGUS, p_reason: 'x' }],
      ['rag_retire_form_map', { p_template_id: BOGUS, p_reason: 'x' }],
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
    const newTemplate = async (version = templateVersion) => {
      const r = await admin.rpc('rag_create_form_template', {
        p_document_version_id: version,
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
      const readyTemplate = async (version = templateVersion) => {
        await approveVersion(version);
        const t = await newTemplate(version);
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

      // Two versions of one new document: `first` is uploaded before `second`.
      let pairs = 0;
      const versionPair = async (firstFrom: string | null, secondFrom: string | null) => {
        const first = await mkVersion(bodyF, 'template_form', `rag/B9S1A/w-pair-${ts}-${++pairs}`);
        const setFrom = (id: string, from: string | null) =>
          sqlSuperuserQuery('update public.document_versions set effective_from = $1 where id = $2', [from, id]);
        const [second] = await sqlSuperuserQuery<{ id: string }>(
          `insert into public.document_versions (document_id, declared_version, parser_policy_version)
           select document_id, 'B9S1A v2', 'p1' from public.document_versions where id = $1 returning id`,
          [first],
        );
        await setFrom(first, firstFrom);
        await setFrom(second.id, secondFrom);
        return [first, second.id] as const;
      };
      const newerDocumentVersion = 'a newer document version already has an approved map';

      it.each([
        ['a later effective date on the first upload', '2026-01-01', '2025-01-01', 'first'],
        ['a later effective date on the second upload', '2025-01-01', '2026-01-01', 'second'],
      ])('orders document versions with %s', async (_case, firstFrom, secondFrom, newerOne) => {
        const [first, second] = await versionPair(firstFrom, secondFrom);
        const [newer, older] = newerOne === 'first' ? [first, second] : [second, first];
        const olderDraft = await readyTemplate(older);
        const lateOlderDraft = await readyTemplate(older);
        const newerDraft = await readyTemplate(newer);
        expect((await approveMap(olderDraft)).error).toBeNull();
        expect((await approveMap(newerDraft)).error).toBeNull(); // forward is allowed
        refused(await approveMap(lateOlderDraft), newerDocumentVersion);
        const rows = await sqlSuperuserQuery<{ id: string; map_status: string }>(
          'select id, map_status from public.form_templates where id = any($1::uuid[])',
          [[olderDraft, newerDraft, lateOlderDraft]],
        );
        expect(Object.fromEntries(rows.map((r) => [r.id, r.map_status]))).toEqual({
          [olderDraft]: 'superseded',
          [newerDraft]: 'approved',
          [lateOlderDraft]: 'draft',
        });
      });

      // Ivan 2026-12-03 (ruling 2c): two versions that cannot be ordered by effective_from are refused, not guessed by upload time.
      const unorderable = (sibling: string) =>
        `two versions of this document cannot be ordered: version '${sibling}' and this version need two different effective_from dates`;
      const statusOf = async (...ids: string[]) => {
        const rows = await sqlSuperuserQuery<{ id: string; map_status: string }>(
          'select id, map_status from public.form_templates where id = any($1::uuid[])',
          [ids],
        );
        return ids.map((id) => rows.find((r) => r.id === id)?.map_status);
      };
      it.each([
        ['no effective dates', null, null],
        ['a date on the first upload only', '2026-01-01', null],
        ['a date on the second upload only', null, '2025-01-01'],
        ['equal effective dates', '2025-01-01', '2025-01-01'],
      ])('refuses the second approved version of a document with %s, whichever is approved first', async (_case, firstFrom, secondFrom) => {
        for (const [a, b] of [[0, 1], [1, 0]]) {
          const pair = await versionPair(firstFrom, secondFrom);
          const [one, two] = [await readyTemplate(pair[a]), await readyTemplate(pair[b])];
          expect((await approveMap(one)).error).toBeNull();
          refused(await approveMap(two), unorderable(a === 0 ? 'B9S1A v1' : 'B9S1A v2')); // names the version already holding a map
          expect(await statusOf(one, two)).toEqual(['approved', 'draft']);
        }
      });

      it('does not count a draft-only version, or another version of the same template, as unorderable', async () => {
        const [first, second] = await versionPair(null, null);
        await newTemplate(second); // a draft on the sibling orders nothing
        const a = await readyTemplate(first);
        const b = await readyTemplate(first);
        expect((await approveMap(a)).error).toBeNull();
        expect((await approveMap(b)).error).toBeNull(); // same version, later map version
      });

      const withdraw = (version: string) =>
        admin.rpc('rag_record_document_approval', {
          p_document_version_id: version,
          p_approval_status: 'withdrawn',
          p_approval_basis: 'B9S1A fixture',
        });

      // Ivan 2026-12-03 (ruling 2b): a withdrawn version stops blocking the older one.
      describe('a withdrawn version of the same document', () => {
        it('stops blocking an older version, and approving the older one retires the withdrawn map', async () => {
          const [older, newer] = await versionPair('2025-01-01', '2026-01-01');
          const olderDraft = await readyTemplate(older);
          const newerMap = await readyTemplate(newer);
          expect((await approveMap(newerMap)).error).toBeNull();
          refused(await approveMap(olderDraft), newerDocumentVersion);
          expect((await withdraw(newer)).error).toBeNull();
          expect((await approveMap(olderDraft)).error).toBeNull();
          expect(await statusOf(newerMap, olderDraft)).toEqual(['superseded', 'approved']);
        });

        it('blocks again once its approval is recorded again', async () => {
          const [older, newer] = await versionPair('2025-01-01', '2026-01-01');
          const olderDraft = await readyTemplate(older);
          const newerMap = await readyTemplate(newer);
          expect((await approveMap(newerMap)).error).toBeNull();
          expect((await withdraw(newer)).error).toBeNull();
          expect((await approveMap(olderDraft)).error).toBeNull();
          await approveVersion(newer);
          refused(await approveMap(await readyTemplate(older)), newerDocumentVersion);
        });

        it('is not counted when its date ties with the other version', async () => {
          const [first, second] = await versionPair(null, null);
          const firstMap = await readyTemplate(first);
          const secondMap = await readyTemplate(second);
          expect((await approveMap(firstMap)).error).toBeNull();
          refused(await approveMap(secondMap), unorderable('B9S1A v1'));
          expect((await withdraw(first)).error).toBeNull();
          expect((await approveMap(secondMap)).error).toBeNull();
          expect(await statusOf(firstMap, secondMap)).toEqual(['superseded', 'approved']);
        });

        it('a rejected latest row is not a withdrawal: the version keeps blocking (as the ruling words it)', async () => {
          const [older, newer] = await versionPair('2025-01-01', '2026-01-01');
          const olderDraft = await readyTemplate(older);
          const newerMap = await readyTemplate(newer);
          expect((await approveMap(newerMap)).error).toBeNull();
          const rejected = await admin.rpc('rag_record_document_approval', {
            p_document_version_id: newer,
            p_approval_status: 'rejected',
            p_approval_basis: 'B9S1A fixture',
          });
          expect(rejected.error).toBeNull();
          refused(await approveMap(olderDraft), newerDocumentVersion);
        });

        it('keeps rag_version_withdrawn closed to every API role', async () => {
          for (const client of [admin, staffUser.client, createAnonClient()]) {
            const { error } = await client.rpc('rag_version_withdrawn', { p_version_id: BOGUS });
            expect(error).not.toBeNull();
          }
          for (const role of ['anon', 'authenticated', 'service_role']) {
            const [r] = await sqlSuperuserQuery<{ ok: boolean }>(
              `select has_function_privilege($1, 'public.rag_version_withdrawn(uuid)', 'execute') as ok`,
              [role],
            );
            expect(r.ok, role).toBe(false);
          }
        });
      });

      it('refuses an older version when the newer map is itself superseded', async () => {
        const [older, newer] = await versionPair('2025-01-01', '2026-01-01');
        const olderDraft = await readyTemplate(older);
        const newerDraft = await readyTemplate(newer);
        expect((await approveMap(newerDraft)).error).toBeNull();
        await sqlSuperuserQuery(`update public.form_templates set map_status = 'superseded' where id = $1`, [newerDraft]);
        refused(await approveMap(olderDraft), newerDocumentVersion);
      });

      it('approves an older version when the newer version has only a draft, or the newer map is on another document', async () => {
        const [older, newer] = await versionPair(null, null);
        const olderDraft = await readyTemplate(older);
        await newTemplate(newer);
        const [, otherNewer] = await versionPair(null, null);
        expect((await approveMap(await readyTemplate(otherNewer))).error).toBeNull();
        expect((await approveMap(olderDraft)).error).toBeNull();
      });

      describe('revision links', () => {
        let forms = 0;
        const newForm = (bodyId = bodyF) =>
          mkVersion(bodyId, 'template_form', `rag/B9S1A/w-rev-${ts}-${++forms}`);
        const link = (newVersion: string, oldTemplate: string, role = 'eventar_staff') =>
          admin.rpc('rag_link_form_revision', {
            p_document_version_id: newVersion,
            p_superseded_template_id: oldTemplate,
            p_actor: staffUser.id,
            p_actor_role: role,
          });
        const linked = async (newVersion: string, oldTemplate: string) => {
          const r = await link(newVersion, oldTemplate);
          expect(r.error).toBeNull();
          return r.data as string;
        };
        const approved = async (id: string) => expect((await approveMap(id)).error).toBeNull();
        const statuses = async (...ids: string[]) => {
          const rows = await sqlSuperuserQuery<{ id: string; map_status: string }>(
            'select id, map_status from public.form_templates where id = any($1::uuid[])',
            [ids],
          );
          return ids.map((id) => rows.find((r) => r.id === id)?.map_status);
        };
        const payload = async (eventType: string, subjectId: string) =>
          (
            await sqlSuperuserQuery<{ payload: Record<string, unknown> }>(
              'select payload from public.audit_events where event_type = $1 and subject_id = $2',
              [eventType, subjectId],
            )
          ).map((r) => r.payload);
        const newerRevision = 'a newer revision of this form already has an approved map';

        it('retires the old map when the revision is approved, then refuses the old form', async () => {
          const oldVersion = await newForm();
          const newVersion = await newForm();
          const oldMap = await readyTemplate(oldVersion);
          await approved(oldMap);
          const newMap = await readyTemplate(newVersion);
          const relationship = await linked(newVersion, oldMap);
          expect(await statuses(oldMap)).toEqual(['approved']); // an unapproved revision retires nothing
          const stillCurrent = await readyTemplate(oldVersion);
          await approved(stillCurrent);
          await approved(newMap);
          expect(await statuses(oldMap, stillCurrent, newMap)).toEqual(['superseded', 'superseded', 'approved']);
          expect(await payload('rag_form_map_approved', newMap)).toEqual([
            expect.objectContaining({ superseded_template_id: stillCurrent }),
          ]);
          expect(await payload('rag_form_revision_linked', newVersion)).toEqual([
            { relationship_id: relationship, superseded_template_id: oldMap, retired_template_ids: [] },
          ]);
          refused(await approveMap(await readyTemplate(oldVersion)), newerRevision);
        });

        it('follows a chain, also past a revision that was never approved', async () => {
          const [a, b, c] = [await newForm(), await newForm(), await newForm()];
          const mapA = await readyTemplate(a);
          await approved(mapA);
          const mapB = await readyTemplate(b);
          await linked(b, mapA);
          await linked(c, mapB);
          await approved(await readyTemplate(c));
          expect(await statuses(mapA)).toEqual(['superseded']);
          refused(await approveMap(mapB), newerRevision);
          refused(await approveMap(await readyTemplate(a)), newerRevision);
        });

        it('retires the old map at once when the revision was approved before the link', async () => {
          const oldVersion = await newForm();
          const newVersion = await newForm();
          const oldMap = await readyTemplate(oldVersion);
          const newMap = await readyTemplate(newVersion);
          await approved(oldMap);
          await approved(newMap);
          await linked(newVersion, oldMap);
          expect(await statuses(oldMap, newMap)).toEqual(['superseded', 'approved']);
          expect(await payload('rag_form_revision_linked', newVersion)).toEqual([
            expect.objectContaining({ retired_template_ids: [oldMap] }),
          ]);
        });

        it('retires across a chain joined after approval', async () => {
          const [a, b, c] = [await newForm(), await newForm(), await newForm()];
          const mapA = await readyTemplate(a);
          const mapB = await newTemplate(b);
          const mapC = await readyTemplate(c);
          await approved(mapA);
          await approved(mapC);
          await linked(b, mapA);
          expect(await statuses(mapA, mapC)).toEqual(['approved', 'approved']);
          await linked(c, mapB.id);
          expect(await statuses(mapA, mapC)).toEqual(['superseded', 'approved']);
        });

        it('retires the replaced map when only a later revision is approved', async () => {
          const [a, b, c] = [await newForm(), await newForm(), await newForm()];
          const mapA = await readyTemplate(a);
          const mapB = (await newTemplate(b)).id;
          const mapC = await readyTemplate(c);
          await linked(c, mapB);
          await approved(mapC);
          await approved(mapA);
          await linked(b, mapA);
          expect(await statuses(mapA, mapC)).toEqual(['superseded', 'approved']);
        });

        it('refuses the old form while the revision holds a superseded map', async () => {
          const oldVersion = await newForm();
          const newVersion = await newForm();
          const oldMap = await readyTemplate(oldVersion);
          const newMap = await readyTemplate(newVersion);
          await linked(newVersion, oldMap);
          await approved(newMap);
          await sqlSuperuserQuery(`update public.form_templates set map_status = 'superseded' where id = $1`, [newMap]);
          refused(await approveMap(oldMap), newerRevision);
        });

        it('refuses a link between two organisations', async () => {
          const oldVersion = await newForm();
          const newVersion = await newForm();
          const oldMap = (await newTemplate(oldVersion)).id;
          for (const [version, owner] of [[oldVersion, DEFAULT_ORG], [newVersion, orgId]] as const) {
            await sqlSuperuserQuery(
              `update public.documents set scope_type = 'organisation_private', owner_organisation_id = $1
                where id = (select document_id from public.document_versions where id = $2)`,
              [owner, version],
            );
          }
          refused(await link(newVersion, oldMap), 'a revision must belong to the same body and scope');
        });

        it('treats every version of a document as the same form', async () => {
          const sibling = async (version: string) => {
            const [row] = await sqlSuperuserQuery<{ id: string }>(
              `insert into public.document_versions (document_id, declared_version, parser_policy_version)
               select document_id, 'B9S1A v2', 'p1' from public.document_versions where id = $1 returning id`,
              [version],
            );
            return row.id;
          };
          const [oldFirst, newFirst] = [await newForm(), await newForm()];
          const [oldSecond, newSecond] = [await sibling(oldFirst), await sibling(newFirst)];
          const oldMap = await readyTemplate(oldFirst);
          await approved(oldMap);
          await approved(await readyTemplate(newFirst));
          // Both link arguments name the second version; the approved maps sit on the first.
          const relationship = await linked(newSecond, (await newTemplate(oldSecond)).id);
          expect(await statuses(oldMap)).toEqual(['superseded']);
          expect(await linked(newFirst, oldMap)).toBe(relationship);
        });

        it('links two forms of one organisation', async () => {
          const [oldVersion, newVersion] = [await newForm(), await newForm()];
          const oldMap = (await newTemplate(oldVersion)).id;
          await sqlSuperuserQuery(
            `update public.documents set scope_type = 'organisation_private', owner_organisation_id = $1
              where id in (select document_id from public.document_versions where id = any($2::uuid[]))`,
            [DEFAULT_ORG, [oldVersion, newVersion]],
          );
          await linked(newVersion, oldMap);
        });

        it('returns the same link on a repeat and audits it once', async () => {
          const oldMap = (await newTemplate(await newForm())).id;
          const newVersion = await newForm();
          const first = await linked(newVersion, oldMap);
          expect(await linked(newVersion, oldMap)).toBe(first);
          expect(await payload('rag_form_revision_linked', newVersion)).toHaveLength(1);
        });

        it('refuses a second revision, a second predecessor and a loop', async () => {
          const [a, b, c] = [await newForm(), await newForm(), await newForm()];
          const mapA = (await newTemplate(a)).id;
          const mapB = (await newTemplate(b)).id;
          const mapC = (await newTemplate(c)).id;
          await linked(b, mapA);
          refused(await link(c, mapA), 'the old form already has a revision');
          refused(await link(b, mapC), 'this form already replaces another form');
          refused(await link(a, mapB), 'a form cannot replace its own revision');
          await linked(c, mapB);
          refused(await link(a, mapC), 'a form cannot replace its own revision');
        });

        it('refuses a link to itself, across bodies or scopes, or from a rule document', async () => {
          const oldVersion = await newForm();
          const oldMap = (await newTemplate(oldVersion)).id;
          refused(await link(oldVersion, oldMap), 'a revision must be a different document');
          const sameScope = 'a revision must belong to the same body and scope';
          refused(await link(await newForm(bodyG), oldMap), sameScope);
          const privateVersion = await newForm();
          await sqlSuperuserQuery(
            `update public.documents set scope_type = 'organisation_private', owner_organisation_id = $1
              where id = (select document_id from public.document_versions where id = $2)`,
            [DEFAULT_ORG, privateVersion],
          );
          refused(await link(privateVersion, oldMap), sameScope);
          refused(await link(ruleVersion.F, oldMap), 'document family must be template_form');
        });

        it('refuses unknown ids and a body_admin actor role', async () => {
          const oldMap = (await newTemplate(await newForm())).id;
          const newVersion = await newForm();
          refused(await link(BOGUS, oldMap), 'document version not found');
          refused(await link(newVersion, BOGUS), 'template not found');
          refused(await link(newVersion, oldMap, 'body_admin'), 'linking needs an eventar_staff actor');
        });

        describe('unlink', () => {
          // `reason` may be null on purpose: the function has to refuse it.
          const unlink = (oldTemplate: string, reason: string | null = 'wrong template id', role = 'eventar_staff') =>
            admin.rpc('rag_unlink_form_revision', {
              p_superseded_template_id: oldTemplate,
              p_reason: reason,
              p_actor: staffUser.id,
              p_actor_role: role,
            });
          const unlinked = async (oldTemplate: string) => {
            const r = await unlink(oldTemplate);
            expect(r.error).toBeNull();
            return r.data as string[];
          };
          const links = async (...ids: string[]) =>
            (
              await sqlSuperuserQuery<{ id: string }>(
                'select id from public.document_relationships where id = any($1::uuid[])',
                [ids],
              )
            ).map((r) => r.id);
          const noRevision = 'the form has no revision to unlink';

          it('undoes a wrong link: retired maps stay retired, and a new map can be approved', async () => {
            const [wrong, right, next] = [await newForm(), await newForm(), await newForm()];
            const wrongMap = await readyTemplate(wrong);
            const rightMap = await readyTemplate(right);
            await approved(wrongMap);
            await approved(rightMap);
            await approved(await readyTemplate(next));
            await linked(next, wrongMap);
            expect(await statuses(wrongMap)).toEqual(['superseded']);
            await unlinked(wrongMap);
            expect(await statuses(wrongMap)).toEqual(['superseded']);
            refused(await approveMap(wrongMap), 'template map is not a draft');
            await approved(await readyTemplate(wrong));
            await linked(next, rightMap);
            expect(await statuses(rightMap)).toEqual(['superseded']);
          });

          it('frees a link made in the wrong direction', async () => {
            const [older, newer] = [await newForm(), await newForm()];
            const olderMap = await readyTemplate(older);
            const newerMap = await readyTemplate(newer);
            await approved(olderMap);
            await linked(older, newerMap); // backwards: the old PDF replaces the new one
            refused(await approveMap(newerMap), newerRevision);
            await unlinked(newerMap);
            await approved(newerMap);
            await linked(newer, olderMap);
            expect(await statuses(olderMap, newerMap)).toEqual(['superseded', 'approved']);
          });

          it('audits the removed link with the reason', async () => {
            const [older, newer] = [await newForm(), await newForm()];
            const olderMap = (await newTemplate(older)).id;
            const relationship = await linked(newer, olderMap);
            expect(await unlinked(olderMap)).toEqual([relationship]);
            expect(await links(relationship)).toEqual([]);
            expect(await payload('rag_form_revision_unlinked', newer)).toEqual([
              {
                superseded_template_id: olderMap,
                reason: 'wrong template id',
                removed: [
                  {
                    relationship_id: relationship,
                    source_document_version_id: newer,
                    target_document_version_id: older,
                  },
                ],
              },
            ]);
          });

          it('removes only the link that replaces the named form', async () => {
            const [a, b, c] = [await newForm(), await newForm(), await newForm()];
            const mapA = (await newTemplate(a)).id;
            const mapB = (await newTemplate(b)).id;
            const first = await linked(b, mapA);
            const second = await linked(c, mapB);
            expect(await unlinked(mapB)).toEqual([second]);
            expect(await links(first, second)).toEqual([first]);
          });

          it('finds the link from a template on another version of the old document', async () => {
            const older = await newForm();
            const [sibling] = await sqlSuperuserQuery<{ id: string }>(
              `insert into public.document_versions (document_id, declared_version, parser_policy_version)
               select document_id, 'B9S1A v2', 'p1' from public.document_versions where id = $1 returning id`,
              [older],
            );
            const relationship = await linked(await newForm(), (await newTemplate(older)).id);
            expect(await unlinked((await newTemplate(sibling.id)).id)).toEqual([relationship]);
          });

          it('refuses a form with no revision, an unknown id, a blank reason and a body_admin', async () => {
            const [older, newer] = [await newForm(), await newForm()];
            const olderMap = (await newTemplate(older)).id;
            const newerMap = (await newTemplate(newer)).id;
            refused(await unlink(olderMap), noRevision);
            const relationship = await linked(newer, olderMap);
            refused(await unlink(newerMap), noRevision); // the new side is not the replaced form
            refused(await unlink(BOGUS), 'template not found');
            for (const reason of [null, '', ' \n\t ']) {
              refused(await unlink(olderMap, reason), 'unlinking needs a reason');
            }
            refused(await unlink(olderMap, 'x', 'body_admin'), 'unlinking needs an eventar_staff actor');
            expect(await links(relationship)).toEqual([relationship]);
            await unlinked(olderMap);
            refused(await unlink(olderMap), noRevision);
          });
        });

        describe('retire', () => {
          // `reason` may be null on purpose: the function has to refuse it.
          const retire = (template: string, reason: string | null = 'revision withdrawn', role = 'eventar_staff') =>
            admin.rpc('rag_retire_form_map', {
              p_template_id: template,
              p_reason: reason,
              p_actor: staffUser.id,
              p_actor_role: role,
            });
          const retired = async (template: string) => expect((await retire(template)).error).toBeNull();
          const notApproved = 'template map is not approved';

          it('retires an approved map, keeps its hash and approver, and audits the reason', async () => {
            const version = await newForm();
            const map = await readyTemplate(version);
            await approved(map);
            const row = () =>
              sqlSuperuserQuery<{ map_version: number; hash: string; approved_by: string }>(
                `select map_version, encode(map_sha256, 'hex') as hash, approved_by
                   from public.form_templates where id = $1`,
                [map],
              );
            const [before] = await row();
            await retired(map);
            expect(await statuses(map)).toEqual(['superseded']);
            expect(await row()).toEqual([before]);
            expect(await payload('rag_form_map_retired', map)).toEqual([
              {
                document_version_id: version,
                map_version: before.map_version,
                map_sha256: before.hash,
                reason: 'revision withdrawn',
              },
            ]);
            refused(await approveMap(map), 'template map is not a draft');
            refused(await retire(map), notApproved);
          });

          it('audits the staff actor, the subject and the owning organisation', async () => {
            const version = await newForm();
            await sqlSuperuserQuery(
              `update public.documents set scope_type = 'organisation_private', owner_organisation_id = $1
                where id = (select document_id from public.document_versions where id = $2)`,
              [DEFAULT_ORG, version],
            );
            const map = await readyTemplate(version);
            await approved(map);
            await retired(map);
            expect(
              await sqlSuperuserQuery(
                `select actor_user_id, actor_role, subject_type, organisation_id from public.audit_events
                  where event_type = 'rag_form_map_retired' and subject_id = $1`,
                [map],
              ),
            ).toEqual([
              {
                actor_user_id: staffUser.id,
                actor_role: 'eventar_staff',
                subject_type: 'form_template',
                organisation_id: DEFAULT_ORG,
              },
            ]);
          });

          it('restores the old form after a withdrawn revision: retire, unlink, new map', async () => {
            const [older, newer] = [await newForm(), await newForm()];
            const olderMap = await readyTemplate(older);
            const newerMap = await readyTemplate(newer);
            await approved(olderMap);
            await linked(newer, olderMap);
            await approved(newerMap);
            await retired(newerMap);
            expect(await statuses(olderMap, newerMap)).toEqual(['superseded', 'superseded']);
            const restored = await readyTemplate(older);
            refused(await approveMap(restored), newerRevision); // the link still blocks after retire
            const unlink = await admin.rpc('rag_unlink_form_revision', {
              p_superseded_template_id: olderMap,
              p_reason: 'revision withdrawn',
              p_actor: staffUser.id,
              p_actor_role: 'eventar_staff',
            });
            expect(unlink.error).toBeNull();
            await approved(restored);
          });

          it('retires only the named map', async () => {
            const [one, two] = [await readyTemplate(await newForm()), await readyTemplate(await newForm())];
            await approved(one);
            await approved(two);
            await retired(one);
            expect(await statuses(one, two)).toEqual(['superseded', 'approved']);
          });

          // Retiring is not a withdrawal. Only a recorded withdrawal stops the next map on that version.
          it('leaves the version approvable until the withdrawal is recorded', async () => {
            const version = await newForm();
            const map = await readyTemplate(version);
            await approved(map);
            await retired(map);
            const again = await readyTemplate(version);
            const record = await admin.rpc('rag_record_document_approval', {
              p_document_version_id: version,
              p_approval_status: 'withdrawn',
              p_approval_basis: 'B9S1A fixture',
            });
            expect(record.error).toBeNull();
            refused(await approveMap(again), 'template document version is not approved');
            await approveVersion(version);
            await approved(again);
          });

          it('keeps an older version of the same document refused after the retire', async () => {
            const older = await newForm();
            const [sibling] = await sqlSuperuserQuery<{ id: string }>(
              `insert into public.document_versions (document_id, declared_version, parser_policy_version)
               select document_id, 'B9S1A v2', 'p1' from public.document_versions where id = $1 returning id`,
              [older],
            );
            await sqlSuperuserQuery('update public.document_versions set effective_from = $1 where id = $2', ['2025-01-01', older]);
            await sqlSuperuserQuery('update public.document_versions set effective_from = $1 where id = $2', ['2026-01-01', sibling.id]);
            const siblingMap = await readyTemplate(sibling.id);
            await approved(siblingMap);
            await retired(siblingMap);
            refused(await approveMap(await readyTemplate(older)), 'a newer document version already has an approved map');
          });

          it('refuses a draft, an unknown id, a blank reason and a body_admin', async () => {
            const draft = (await newTemplate(await newForm())).id;
            const map = await readyTemplate(await newForm());
            await approved(map);
            refused(await retire(draft), notApproved);
            refused(await retire(BOGUS), 'template not found');
            for (const reason of [null, '', ' \n\t ']) {
              refused(await retire(map, reason), 'retiring needs a reason');
            }
            refused(await retire(map, 'x', 'body_admin'), 'retiring needs an eventar_staff actor');
            const noActor = await admin.rpc('rag_retire_form_map', {
              p_template_id: map,
              p_reason: 'x',
              p_actor_role: 'eventar_staff',
            });
            refused(noActor, 'retiring needs an eventar_staff actor');
            expect(await statuses(draft, map)).toEqual(['draft', 'approved']);
            expect(await payload('rag_form_map_retired', map)).toEqual([]);
          });
        });

        it('keeps the chain helper closed to every API role', async () => {
          for (const client of [admin, staffUser.client, createAnonClient()]) {
            const { error } = await client.rpc('rag_form_chain', { p_document_id: BOGUS, p_newer: true });
            expect(error?.code).toBe(PERMISSION_DENIED);
            expect(error?.message).toContain('permission denied for function');
          }
        });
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

  // Ivan 2026-12-03 (ruling 3): review_status moves only through rag_record_document_approval.
  describe('document_versions.review_status is definer-only', () => {
    it('no API role holds a column grant on it, and service_role keeps every other column', async () => {
      const rows = await sqlSuperuserQuery<{ role: string; col: string; priv: string; ok: boolean }>(
        `select r.role, c.col, p.priv, has_column_privilege(r.role, 'public.document_versions', c.col, p.priv) as ok
           from (values ('anon'), ('authenticated'), ('service_role')) r(role)
          cross join (select column_name as col from information_schema.columns
                       where table_schema = 'public' and table_name = 'document_versions') c
          cross join (values ('INSERT'), ('UPDATE')) p(priv)`,
      );
      for (const r of rows) {
        const expected = r.role === 'service_role' && r.col !== 'review_status';
        if (r.role !== 'service_role') expect(r.ok, `${r.role} ${r.priv} ${r.col}`).toBe(false);
        else expect(r.ok, `service_role ${r.priv} ${r.col}`).toBe(expected);
      }
      expect(rows.filter((r) => r.role === 'service_role' && r.ok).length).toBeGreaterThan(20);
    });

    it('service_role UPDATE of review_status is 42501, in one column or among others', async () => {
      for (const patch of [{ review_status: 'approved' }, { review_status: 'approved', effective_to: '2099-01-01' }]) {
        const upd = await admin.from('document_versions').update(patch).eq('id', otherVersionId);
        expect(upd.error?.code).toBe(PERMISSION_DENIED);
      }
      const [row] = await sqlSuperuserQuery<{ review_status: string; effective_to: string | null }>(
        'select review_status, effective_to::text from public.document_versions where id = $1',
        [otherVersionId],
      );
      expect(row.effective_to).toBeNull();
      expect(row.review_status).not.toBe('approved');
    });

    it('service_role INSERT that names review_status is 42501; one that omits it works', async () => {
      const [doc] = await sqlSuperuserQuery<{ id: string }>(
        `select document_id as id from public.document_versions where id = $1`,
        [otherVersionId],
      );
      const named = await admin
        .from('document_versions')
        .insert({ document_id: doc.id, declared_version: `B9S1A rs ${ts}`, parser_policy_version: 'p1', review_status: 'approved' });
      expect(named.error?.code).toBe(PERMISSION_DENIED);
      const plain = await admin
        .from('document_versions')
        .insert({ document_id: doc.id, declared_version: `B9S1A rs ${ts}`, parser_policy_version: 'p1' })
        .select('id, review_status')
        .single();
      expect(plain.error).toBeNull();
      expect(plain.data?.review_status).toBe('pending');
      const del = await admin.from('document_versions').delete().eq('id', plain.data?.id as string);
      expect(del.error).toBeNull();
    });

    it('service_role can still update the other columns', async () => {
      const upd = await admin.from('document_versions').update({ revision_label: 'B9S1A' }).eq('id', otherVersionId);
      expect(upd.error).toBeNull();
    });

    it('the definer function still moves review_status', async () => {
      const before = await sqlSuperuserQuery<{ review_status: string }>(
        'select review_status from public.document_versions where id = $1',
        [otherVersionId],
      );
      const r = await admin.rpc('rag_record_document_approval', {
        p_document_version_id: otherVersionId,
        p_approval_status: 'rejected',
        p_approval_basis: 'B9S1A fixture',
      });
      expect(r.error).toBeNull();
      const after = await sqlSuperuserQuery<{ review_status: string }>(
        'select review_status from public.document_versions where id = $1',
        [otherVersionId],
      );
      expect([before[0].review_status, after[0].review_status]).toEqual(['pending', 'rejected']);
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
    // B9-S4-A (R5.4 item 11): the embedding tables, in the same block. service_role keeps
    // insert and delete, so its own statement revokes update only.
    for (const t of ['emb_0b6e00f0', 'emb_0b6e0001', 'emb_0b6e0002', 'emb_0b6e0003', 'emb_0b6e0004', 'emb_0b6e0005']) {
      it(`${t}: revoked from anon and authenticated; update revoked from service_role`, () => {
        expect(has(stmt('anon'), t)).toBe(true);
        expect(has(stmt('authenticated'), t)).toBe(true);
        expect(statements.some((s) => /^revoke update on /m.test(s) && /from service_role\s*$/.test(s.trim()) && has(s, t))).toBe(true);
      });
    }
    it('document_relationships: revoked from service_role after the forms block', () => {
      const after = seed.slice(seed.indexOf('-- B9 revision links.')).split(';');
      expect(seed.indexOf('-- B9 revision links.')).toBeGreaterThan(seed.indexOf('-- B9 forms.'));
      expect(has(after.find((x) => /from service_role\s*$/.test(x.trim())) ?? '', LINK_TABLE)).toBe(true);
    });
    it('the review_status block takes insert and update from service_role and grants back every column but review_status', () => {
      const at = seed.indexOf('-- B9 review status.');
      expect(at).toBeGreaterThan(seed.indexOf('-- B9 revision links.'));
      const text = seed.slice(at);
      expect(text).toMatch(/revoke insert, update on public\.document_versions from service_role;/);
      expect(text).toMatch(/column_name <> 'review_status'/);
    });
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
