// 20261218040000: event_application_snapshots is permanent and append-only (Hard Rule 11), organisation-scoped, written only by
// create_event_application_snapshot (definer, audited last). Denials assert 42501, never a bare "an error occurred".
import { describe, it, expect, beforeAll, afterAll } from 'vitest';
import { admin, createAnonClient, createTestUser, deleteTestUser, sqlSuperuser, sqlSuperuserQuery, type TestUser } from '../helpers/clients';
import { mustDelete } from '../helpers/mustDelete';

const DEFAULT_ORG = '00000000-0000-0000-0000-000000000001';
const TABLE = 'event_application_snapshots';
const sha = (c: string) => c.repeat(64);

describe.skipIf(!process.env.RLS_TESTS)('event_application_snapshots', () => {
  let staffId: string, otherStaffId: string, otherOrg: string, eventId: string, body: string;
  const users: TestUser[] = [];
  const snap = (actor: string, event = eventId, over: Record<string, unknown> = {}) => admin.rpc('create_event_application_snapshot', {
    p_event_id: event, p_body_id: body, p_contract_version: 'c1', p_rules_version: 'r1', p_mapping_version: 'm1',
    p_record: { title: 'T' }, p_lineage: { 'a.b': [] }, p_review: {}, p_hours: { computed: '1' }, p_record_sha256: sha('a'), p_output_sha256: sha('b'),
    p_actor_override: actor, ...over,
  });

  beforeAll(async () => {
    const mk = async (org: string, tag: string) => (await admin.from('staff').insert({ email: `snap-${tag}-${Date.now()}@example.com`, role: 'organiser_admin', full_name: tag, organisation_id: org, status: 'active' }).select('id').single()).data!.id as string;
    otherOrg = (await sqlSuperuserQuery<{ id: string }>("insert into public.organisations (name, slug) values ('Snap other', 'snap-other-' || gen_random_uuid()) returning id"))[0].id;
    staffId = await mk(DEFAULT_ORG, 'a'); otherStaffId = await mk(otherOrg, 'b');
    body = (await admin.from('accrediting_bodies').select('id').limit(1).single()).data!.id as string;
    eventId = (await admin.from('events').insert({ title: 'Snap fixture', start_time: '2031-06-01T01:00:00Z', end_time: '2031-06-01T09:00:00Z', timezone: 'Asia/Hong_Kong', venue_name: 'V', city: 'Hong Kong', country: 'HK', latitude: 22.3, longitude: 114.1, created_by: staffId, organisation_id: DEFAULT_ORG }).select('id').single()).data!.id as string;
    await sqlSuperuser(`insert into public.event_accreditation_groups (event_id, body_id, unit, award_scheme) values ('${eventId}', '${body}', 'hours', 'explicit_schedule')`);
  }, 60_000);

  afterAll(async () => {
    for (const u of users) await deleteTestUser(u);
    await sqlSuperuser(`delete from public.event_application_snapshots where event_id = '${eventId}'`);
    await mustDelete(admin.from('events').delete().eq('id', eventId), 'events');
    for (const id of [staffId, otherStaffId]) await mustDelete(admin.from('staff').delete().eq('id', id), 'staff');
    await sqlSuperuser(`delete from public.organisations where id = '${otherOrg}'`);
  }, 60_000);

  it('the RPC stores the row for the event organisation and audits hashes and ids, never the record', async () => {
    const { data, error } = await snap(staffId);
    expect(error).toBeNull();
    expect(data).toMatchObject({ event_id: eventId, organisation_id: DEFAULT_ORG, record: { title: 'T' }, output_sha256: sha('b'), created_by: staffId });
    const [a] = await sqlSuperuserQuery<{ event_type: string; payload: Record<string, string> }>("select event_type, payload from audit_events where subject_id = $1 and event_type = 'event_application_snapshot_created'", [eventId]);
    expect(a.payload).toMatchObject({ snapshot_id: (data as { id: string }).id, record_sha256: sha('a'), output_sha256: sha('b') });
    expect(JSON.stringify(a)).not.toContain('"T"');
  }, 30_000);

  it('refuses another organisation (42501), a missing event (P0002), a body the event is not accredited with (22023) and a malformed hash (23514)', async () => {
    expect((await snap(otherStaffId)).error?.code).toBe('42501');
    expect((await snap(staffId, '00000000-0000-0000-0000-0000000000ee')).error?.code).toBe('P0002');
    expect((await snap(staffId, eventId, { p_output_sha256: 'nope' })).error?.code).toBe('23514');
    expect((await snap(staffId, eventId, { p_body_id: '00000000-0000-0000-0000-0000000000ee' })).error?.code).toBe('22023');
  }, 30_000);

  it('a signed-in organiser cannot call the RPC at all (42501): the record and hashes come only from the rag service', async () => {
    const u = await createTestUser('snap-forge'); users.push(u);
    const { error } = await u.client.rpc('create_event_application_snapshot', { p_event_id: eventId, p_body_id: body, p_contract_version: 'x', p_rules_version: 'y', p_mapping_version: 'z',
      p_record: { forged: 1 }, p_lineage: {}, p_review: {}, p_hours: {}, p_record_sha256: sha('0'), p_output_sha256: sha('0') });
    expect(error?.code).toBe('42501');
  }, 30_000);

  it('no role writes the table directly: service_role, authenticated and anon get 42501 on INSERT, UPDATE and DELETE', async () => {
    const u = await createTestUser('snap-direct'); users.push(u);
    const row = { event_id: eventId, organisation_id: DEFAULT_ORG, body_id: body, contract_version: 'c', rules_version: 'r', mapping_version: 'm', record: {}, lineage: {}, review: {}, hours: {}, record_sha256: sha('a'), output_sha256: sha('b') };
    for (const [who, c] of [['service_role', admin], ['authenticated', u.client], ['anon', createAnonClient()]] as const) {
      expect((await c.from(TABLE).insert(row)).error?.code, `${who} INSERT`).toBe('42501');
      expect((await c.from(TABLE).update({ rules_version: 'x' }).eq('event_id', eventId)).error?.code, `${who} UPDATE`).toBe('42501');
      expect((await c.from(TABLE).delete().eq('event_id', eventId)).error?.code, `${who} DELETE`).toBe('42501');
    }
  }, 30_000);

  it('organisation scope: a member reads their own snapshots, another organisation reads none, anon cannot read', async () => {
    const own = await createTestUser('snap-own'); const other = await createTestUser('snap-other'); users.push(own, other);
    await admin.from('staff').update({ email: own.email }).eq('id', staffId);
    await admin.from('staff').update({ email: other.email }).eq('id', otherStaffId);
    expect((await own.client.from(TABLE).select('id').eq('event_id', eventId)).data!.length).toBeGreaterThan(0);
    expect((await other.client.from(TABLE).select('id').eq('event_id', eventId)).data).toEqual([]);
    expect((await createAnonClient().from(TABLE).select('id')).error?.code).toBe('42501');
  }, 30_000);
});
