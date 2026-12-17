// 20261218010000: create_event_with_blocks and update_event_with_blocks end with one audit entry (fields changed + block ids, no values).
import { describe, it, expect, beforeAll, afterAll } from 'vitest';
import { admin, sqlSuperuserQuery } from '../helpers/clients';
import { mustDelete } from '../helpers/mustDelete';

const DEFAULT_ORG = '00000000-0000-0000-0000-000000000001';
type Audit = { event_type: string; payload: { fields: string[]; block_ids: string[] }; subject_id: string };

describe.skipIf(!process.env.RLS_TESTS)('event create/edit audit', () => {
  let staffId: string;
  const events: string[] = [];
  const input = (extra: Record<string, unknown> = {}) => ({
    title: 'Audit fixture', start_time: '2031-04-01T01:00:00Z', end_time: '2031-04-01T09:00:00Z', timezone: 'Asia/Hong_Kong',
    venue_name: 'Hall', city: 'Hong Kong', country: 'HK', latitude: 22.3, longitude: 114.1, created_by: staffId, organized_by: [{ name: 'Soc', url: null }], ...extra,
  });
  const block = (title: string, id?: string) => ({ id, start_time: '2031-04-01T02:00:00Z', end_time: '2031-04-01T03:00:00Z', kind: 'lecture', title, topics: [] });
  const audits = (id: string) => sqlSuperuserQuery<Audit>("select event_type, payload, subject_id from audit_events where subject_id = $1 order by chain_seq", [id]);

  beforeAll(async () => {
    const { data, error } = await admin.from('staff').insert({ email: `audit-${Date.now()}@example.com`, role: 'organiser_admin', full_name: 'Audit', organisation_id: DEFAULT_ORG, status: 'active' }).select('id').single();
    if (error || !data) throw new Error(error?.message);
    staffId = data.id as string;
  }, 60_000);
  afterAll(async () => {
    for (const id of events) await mustDelete(admin.from('events').delete().eq('id', id), 'events');
    await mustDelete(admin.from('staff').delete().eq('id', staffId), 'staff');
  }, 60_000);

  it('create writes event_created with the tracked fields and the block ids', async () => {
    const { data, error } = await admin.rpc('create_event_with_blocks', { event_input: input(), blocks_input: [block('A')] });
    expect(error).toBeNull();
    const id = data as string; events.push(id);
    const a = await audits(id);
    expect(a.map((x) => x.event_type)).toEqual(['event_created']);
    expect(a[0].payload.fields).toEqual(['end_time', 'organized_by', 'start_time', 'title', 'venue_address', 'venue_name']);
    const ids = (await admin.from('agenda_blocks').select('id').eq('event_id', id)).data!.map((r) => r.id);
    expect(a[0].payload.block_ids).toEqual(ids);
  }, 30_000);

  it('update names only the columns it changed, and the audit carries no values', async () => {
    const id = (await admin.rpc('create_event_with_blocks', { event_input: input(), blocks_input: [block('A')] })).data as string; events.push(id);
    const bid = (await admin.from('agenda_blocks').select('id').eq('event_id', id).single()).data!.id as string;
    expect((await admin.rpc('update_event_with_blocks', { event_id_input: id, event_input: input({ title: 'Renamed' }), blocks_input: [block('A', bid)] })).error).toBeNull();
    expect((await admin.rpc('update_event_with_blocks', { event_id_input: id, event_input: input({ title: 'Renamed' }), blocks_input: [block('A', bid)] })).error).toBeNull();
    const a = await audits(id);
    expect(a.map((x) => x.event_type)).toEqual(['event_created', 'event_details_updated', 'event_details_updated']);
    expect(a[1].payload.fields).toEqual(['title']);
    expect(a[2].payload.fields).toEqual([]);
    expect(a[1].payload.block_ids).toEqual([bid]);
    expect(JSON.stringify(a)).not.toContain('Renamed');
  }, 30_000);

  it('create with status published ends with its publish audit', async () => {
    const id = (await admin.rpc('create_event_with_blocks', { event_input: input({ status: 'published' }), blocks_input: [block('A')] })).data as string; events.push(id);
    expect((await audits(id)).map((x) => x.event_type)).toEqual(['event_created', 'event_published']);
  }, 30_000);
});
