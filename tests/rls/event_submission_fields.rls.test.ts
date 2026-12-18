// Phase 1 (20261218000000_event_submission_fields.sql): the new event columns, their only writer, and the occurrence writers.
// Every refusal asserts its specific SQLSTATE, so a different failure (a NOT NULL, a typo) can not pass for the guard.
// Gated: only runs under `pnpm test:rls` (RLS_TESTS=1).
import { describe, it, expect, beforeAll, afterAll } from 'vitest';
import { admin, createTestUser, deleteTestUser, sqlSuperuserQuery } from '../helpers/clients';
import { mustDelete } from '../helpers/mustDelete';

const DEFAULT_ORG = '00000000-0000-0000-0000-000000000001';
const CHECK = '23514';
const DAY = 86_400_000;
const at = (h: number) => new Date(Date.UTC(2031, 0, 10, h)).toISOString();

describe.skipIf(!process.env.RLS_TESTS)('event submission fields and occurrence writers', () => {
  const made: { staff: string[]; events: string[] } = { staff: [], events: [] };
  let admin1: string; // organiser_admin, owns the events
  let admin2: string; // another organiser_admin, not the owner
  let body: string;

  async function staff(role: string, tag: string): Promise<string> {
    const { data, error } = await admin.from('staff')
      .insert({ email: `sub-${tag}-${Date.now()}-${Math.random().toString(36).slice(2, 7)}@example.com`, role, full_name: `Sub ${tag}`, organisation_id: DEFAULT_ORG, status: 'active' })
      .select('id').single();
    if (error || !data) throw new Error(`staff fixture: ${error?.message}`);
    made.staff.push(data.id as string);
    return data.id as string;
  }
  async function event(status = 'draft', owner = admin1): Promise<string> {
    const { data, error } = await admin.from('events').insert({
      title: 'Submission fixture', start_time: at(9), end_time: at(17), timezone: 'Asia/Hong_Kong', venue_name: 'V', city: 'Hong Kong', country: 'HK',
      latitude: 22.3, longitude: 114.1, created_by: owner, organisation_id: DEFAULT_ORG, status,
    }).select('id').single();
    if (error || !data) throw new Error(`event fixture: ${error?.message}`);
    made.events.push(data.id as string);
    return data.id as string;
  }
  const details = (id: string, p: Record<string, unknown>, actor = admin1) =>
    admin.rpc('set_event_submission_details', { p_event_id: id, p_details: p, p_actor_override: actor });
  const row = async (id: string) => (await admin.from('events').select('*').eq('id', id).single()).data as Record<string, unknown>;

  beforeAll(async () => {
    admin1 = await staff('organiser_admin', 'a1');
    admin2 = await staff('organiser_admin', 'a2');
    const { data } = await admin.from('accrediting_bodies').select('id').limit(1).single();
    body = data!.id as string;
  }, 60_000);

  afterAll(async () => {
    for (const id of made.events) await mustDelete(admin.from('events').delete().eq('id', id), 'events fixture');
    for (const id of made.staff) await mustDelete(admin.from('staff').delete().eq('id', id), 'staff fixture');
  }, 60_000);

  describe('set_event_submission_details', () => {
    it('writes every field, leaves absent keys alone, clears on null, and audits field names only', async () => {
      const id = await event();
      const full = {
        delivery_mode: 'hybrid', learning_objectives: ['Describe X', 'Discuss Y'], co_organiser: 'Co Ltd', sponsor: 'Sponsor Ltd',
        contact_title: 'Dr.', contact_name: 'Casey Contact', contact_tel: '+852 0000 1111', contact_fax: '+852 0000 2222',
        contact_email: 'casey@placeholder.example.invalid', submitter_name: 'Sam Submit', submitter_post: 'Secretary',
        submitter_organisation: 'Placeholder Society', attachments: ['programme.pdf'],
      };
      expect((await details(id, full)).error).toBeNull();
      expect(await row(id)).toMatchObject(full);
      expect((await details(id, { sponsor: 'Other Ltd' })).error).toBeNull();
      expect(await row(id)).toMatchObject({ sponsor: 'Other Ltd', contact_name: 'Casey Contact', delivery_mode: 'hybrid' });
      expect((await details(id, { contact_fax: null, attachments: null })).error).toBeNull();
      expect(await row(id)).toMatchObject({ contact_fax: null, attachments: null });
      const audit = await sqlSuperuserQuery<{ payload: { fields: string[] } }>(
        "select payload from audit_events where event_type = 'event_submission_details_set' and subject_id = $1 order by chain_seq", [id]);
      expect(audit).toHaveLength(3);
      expect(audit[0].payload.fields).toContain('contact_email');
      expect(JSON.stringify(audit)).not.toContain('casey@');
    }, 30_000);

    it('attachments is a list or none, never both, never empty', async () => {
      const id = await event();
      expect((await details(id, { attachments: 'none' })).error).toBeNull();
      expect((await row(id)).attachments).toBe('none');
      expect((await details(id, { attachments: ['a.pdf', 'b.pdf'] })).error).toBeNull();
      for (const bad of [[], ['none'], ['a.pdf', 'none'], [' a.pdf'], [''], ['x\u0001y'], Array(11).fill('f.pdf'), 5, { none: true }]) {
        expect((await details(id, { attachments: bad })).error?.code, JSON.stringify(bad)).toBe(CHECK);
      }
      expect((await row(id)).attachments).toEqual(['a.pdf', 'b.pdf']);
    }, 30_000);

    it('refuses blank, untrimmed, control-character and over-long text, a bad email, a bad mode, and bad objectives', async () => {
      const id = await event();
      const cases: Record<string, unknown>[] = [
        { contact_name: '  ' }, { contact_name: ' Casey' }, { contact_name: 'Ca\nsey' }, { sponsor: 'x'.repeat(201) },
        { contact_email: 'no-at-sign' }, { contact_email: 'a@b c' }, { delivery_mode: 'remote' },
        { learning_objectives: [] }, { learning_objectives: ['ok', ' '] }, { learning_objectives: ['ok', 3] }, { learning_objectives: Array(11).fill('o') },
      ];
      for (const c of cases) expect((await details(id, c)).error?.code, JSON.stringify(c)).toBe(CHECK);
      expect(await row(id)).toMatchObject({ contact_name: null, sponsor: null, delivery_mode: null, learning_objectives: null });
    }, 30_000);

    it('refuses an unknown field, a completed or cancelled event, a non-event role, and a direct write by a signed-in user', async () => {
      const id = await event();
      expect((await details(id, { title: 'x' })).error?.code).toBe('22023');
      expect((await details(id, { delivery_mode: 'online' }, await staff('auditor', 'aud'))).error?.code).toBe('42501');
      for (const locked of ['completed', 'cancelled']) {
        const lid = await event(locked);
        const res = await details(lid, { delivery_mode: 'online' });
        expect(res.error?.code, locked).toBe('22023');
        expect(res.error?.message, locked).toContain('event_locked');
        expect((await row(lid)).delivery_mode, locked).toBeNull();
      }
      const user = await createTestUser('sub-direct');
      try {
        const res = await user.client.from('events').update({ delivery_mode: 'online' }).eq('id', id);
        expect(res.error?.code).toBe('42501');
      } finally {
        await deleteTestUser(user);
      }
    }, 60_000);
  });

  describe('after publish', () => {
    it('a published event keeps its application details editable, and the audit entry names only the columns that changed', async () => {
      const id = await event('published');
      expect((await details(id, { delivery_mode: 'online', sponsor: 'Acme' })).error).toBeNull();
      expect((await details(id, { delivery_mode: 'online', sponsor: 'Acme Ltd' })).error).toBeNull();
      expect(await row(id)).toMatchObject({ delivery_mode: 'online', sponsor: 'Acme Ltd' });
      const { data } = await admin.from('audit_events').select('payload').eq('subject_id', id).eq('event_type', 'event_submission_details_set').order('chain_seq');
      expect(data!.map((a) => (a.payload as { fields: string[] }).fields)).toEqual([['delivery_mode', 'sponsor'], ['sponsor']]);
      expect(JSON.stringify(data)).not.toContain('Acme');
    }, 30_000);
  });

  describe('occurrence writers', () => {
    const add = (id: string, s: number, e: number, actor = admin1) =>
      admin.rpc('add_event_occurrence', { p_event_id: id, p_starts_at: at(s), p_ends_at: at(e), p_actor_override: actor });
    const upd = (occ: string, s: number, e: number) =>
      admin.rpc('update_event_occurrence', { p_occurrence_id: occ, p_starts_at: at(s), p_ends_at: at(e), p_actor_override: admin1 });
    const occs = async (id: string) =>
      (await admin.from('event_occurrences').select('id, ordinal, starts_at, ends_at').eq('event_id', id).order('ordinal')).data!;

    it('shrink the default, add a second, and the table rules still hold', async () => {
      const id = await event();
      const [def] = await occs(id);
      expect((await add(id, 10, 11)).error?.code, 'overlaps the default occurrence').toBe('23P01');
      expect((await upd(def.id as string, 9, 12)).error).toBeNull();
      expect((await add(id, 13, 15)).error).toBeNull();
      expect((await add(id, 14, 16)).error?.code).toBe('23P01');
      expect((await add(id, 8, 9)).error?.code, 'starts before the event').toBe(CHECK);
      expect((await add(id, 16, 18)).error?.code, 'ends after the event').toBe(CHECK);
      expect((await add(id, 12, 12)).error?.code, 'ends_at must be after starts_at').toBe(CHECK);
      expect((await occs(id)).map((o) => o.ordinal)).toEqual([1, 2]);
    }, 30_000);

    it('refuses removing the last occurrence, a non-owner, a published event, and an occurrence an accreditation links', async () => {
      const id = await event();
      const [def] = await occs(id);
      const rm = (occ: string, actor = admin1) => admin.rpc('remove_event_occurrence', { p_occurrence_id: occ, p_actor_override: actor });
      expect((await rm(def.id as string)).error?.code).toBe('22023');
      expect((await add(id, 10, 11, admin2)).error?.code).toBe('42501');
      expect((await upd(def.id as string, 9, 12)).error).toBeNull();
      const second = (await add(id, 13, 15)).data as { id: string };
      const [g] = await sqlSuperuserQuery<{ id: string }>(
        "insert into event_accreditation_groups (event_id, body_id, award_scheme) values ($1, $2, 'proportional') returning id", [id, body]);
      const [a] = await sqlSuperuserQuery<{ id: string }>('insert into event_accreditations (accreditation_group_id, credit_value) values ($1, 1) returning id', [g.id]);
      await sqlSuperuserQuery('insert into event_accreditation_occurrences (accreditation_id, occurrence_id) values ($1, $2)', [a.id, second.id]);
      expect((await rm(second.id)).error?.code, 'linked occurrence').toBe('23503');
      const pub = await event('published');
      expect((await add(pub, 10, 11)).error?.code).toBe('22023');
    }, 30_000);

    it('moving the event window carries a sole whole-window occurrence, and leaves several alone', async () => {
      const one = await event();
      expect((await admin.from('events').update({ start_time: at(9 + 24), end_time: at(17 + 24) }).eq('id', one)).error).toBeNull();
      expect((await occs(one)).map((o) => [Date.parse(o.starts_at as string), Date.parse(o.ends_at as string)])).toEqual([[Date.parse(at(9)) + DAY, Date.parse(at(17)) + DAY]]);
      const two = await event();
      const [def] = await occs(two);
      await upd(def.id as string, 9, 12);
      await add(two, 13, 15);
      expect((await admin.from('events').update({ start_time: at(8), end_time: at(18) }).eq('id', two)).error).toBeNull();
      expect((await occs(two)).map((o) => Date.parse(o.starts_at as string))).toEqual([Date.parse(at(9)), Date.parse(at(13))]);
    }, 30_000);
  });
});
