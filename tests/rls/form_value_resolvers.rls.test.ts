// B9-F3-A: resolveValues against the real local database. Each value must come through the
// caller's own security rules (users, professional_profiles, practitioner_licences, registrations),
// plus the one narrow service-role read of the event named by the caller's own registration.
//
// Fixtures carry the prefix `b9f3a-` (users) and `B9F3A` (events, licences). Cleanup deletes them
// by recorded id, then counts what is left by id and by email prefix: global counts move while
// other files run, so only this file's rows are counted.
//
// Everything, hooks included, sits inside describe.skipIf(!RLS_TESTS): a plain `vitest run`
// writes nothing anywhere. Only `pnpm test:rls` sets the flag.
import { describe, it, expect, beforeAll, afterAll } from 'vitest';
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
import { mustDelete } from '../helpers/mustDelete';
import { resolveValues } from '../../lib/forms/resolveValues';
import type { FormMap, ValueSource } from '../../lib/forms/valueSources';

const DEFAULT_ORG = '00000000-0000-0000-0000-000000000001';

function mapOf(...sources: ValueSource[]): FormMap {
  return {
    template_sha256: 'a'.repeat(64),
    fill_method: 'overlay',
    page_count: 1,
    value_registry_version: 'vr-1',
    fields: sources.map((s, i) => ({
      field_key: `f${i}`,
      pdf_field_name: null,
      page: 1,
      rect: { x: 0, y: 0, w: 10, h: 10 },
      field_type: 'text' as const,
      required: false,
      condition: null,
      value_source: s,
    })),
  };
}
const ALL_RECORD_SOURCES: ValueSource[] = [
  'practitioner.full_name',
  'practitioner.first_name',
  'practitioner.last_name',
  'practitioner.salutation',
  'practitioner.email',
  'practitioner.phone',
  'profile.workplace',
  'profile.department',
  'licence.number',
  'licence.type',
  'licence.track',
  'licence.cycle_started_on',
  'event.title',
  'event.start_date',
  'event.end_date',
  'event.venue_name',
  'event.organiser_name',
  'attendance.check_in_date',
];
const EVENT_SOURCES = ALL_RECORD_SOURCES.filter((s) => s.startsWith('event.') || s.startsWith('attendance.'));
const LICENCE_SOURCES = ALL_RECORD_SOURCES.filter((s) => s.startsWith('licence.'));

describe.skipIf(!process.env.RLS_TESTS)('B9 value resolvers (real database)', () => {
  const tag = `${Date.now()}`;
  const ids = { events: [] as string[], regs: [] as string[], licences: [] as string[], staff: [] as string[] };
  const users: TestUser[] = [];
  let a: TestUser;
  let b: TestUser;
  let hkcp: string;
  let ptb: string;
  let staffId: string;
  let publishedEvent: string;
  let completedEvent: string;
  let deletedEvent: string;
  let regA: string;
  let regAcompleted: string;
  let regAdeleted: string;
  let regB: string;

  const mkEvent = async (title: string, status: 'published' | 'completed', extra: Record<string, unknown> = {}) => {
    const { data, error } = await admin
      .from('events')
      .insert({
        title,
        start_time: '2026-03-10T18:00:00Z',
        end_time: '2026-03-10T20:00:00Z',
        timezone: 'Asia/Hong_Kong',
        created_by: staffId,
        venue_name: 'B9F3A Hall',
        city: 'HK',
        country: 'HK',
        latitude: 22.3,
        longitude: 114.2,
        status,
        organisation_id: DEFAULT_ORG,
        organized_by: [{ name: 'B9F3A Org One' }, { name: 'B9F3A Org Two' }],
        ...extra,
      })
      .select('id')
      .single();
    if (error || !data) throw new Error(`event ${title}: ${error?.message}`);
    ids.events.push(data.id as string);
    return data.id as string;
  };
  const mkReg = async (eventId: string, user: TestUser, tagName: string, checkIn: string | null) => {
    const { data, error } = await admin
      .from('registrations')
      .insert({ event_id: eventId, email: user.email, full_name: tagName, registration_code: fixtureCode('F3'), user_id: user.id })
      .select('id')
      .single();
    if (error || !data) throw new Error(`registration ${tagName}: ${error?.message}`);
    ids.regs.push(data.id as string);
    if (checkIn) {
      const { error: uErr } = await admin.from('registrations').update({ check_in_at: checkIn }).eq('id', data.id);
      if (uErr) throw new Error(`check_in_at ${tagName}: ${uErr.message}`);
    }
    return data.id as string;
  };
  const mkLicence = async (user: TestUser, bodyId: string, status: string, number: string) => {
    // practitioner_licences has no insert path for any API role (Hard Rule 11): fixtures go in as superuser.
    const rows = await sqlSuperuserQuery<{ id: string }>(
      `insert into public.practitioner_licences
         (user_id, body_id, licence_number, licence_type, status, verified_at, track, cycle_started_on, is_primary)
       values ($1, $2, $3, 'Full', $4, case when $4 = 'verified' then now() end, 'mchk', '2026-01-31', $4 = 'verified')
       returning id`,
      [user.id, bodyId, number, status],
    );
    ids.licences.push(rows[0].id);
  };
  const resolve = (
    client: TestUser['client'],
    sources: ValueSource[],
    o: { registrationId?: string | null; bodyId?: string } = {},
  ) =>
    resolveValues(
      { self: client, eventReader: admin },
      { map: mapOf(...sources), bodyId: o.bodyId ?? hkcp, registrationId: o.registrationId ?? null, attendeeValues: {} },
    );
  const byKey = (sources: ValueSource[], values: Record<string, string | null>) =>
    Object.fromEntries(sources.map((s, i) => [s, values[`f${i}`]]));

  beforeAll(async () => {
    const { data: bodies, error: bErr } = await admin.from('accrediting_bodies').select('id,short_name').in('short_name', ['HKCP', 'PTB']);
    if (bErr) throw new Error(`bodies: ${bErr.message}`);
    hkcp = bodies?.find((x) => x.short_name === 'HKCP')?.id as string;
    ptb = bodies?.find((x) => x.short_name === 'PTB')?.id as string;
    if (!hkcp || !ptb) throw new Error('seeded HKCP and PTB bodies are missing');

    const staffUser = await createTestUser(`b9f3a-staff-${tag}`);
    users.push(staffUser);
    const { data: s, error: sErr } = await admin
      .from('staff')
      .insert({ email: staffUser.email, role: 'organiser_admin', full_name: 'B9F3A Staff', organisation_id: DEFAULT_ORG, status: 'active' })
      .select('id')
      .single();
    if (sErr || !s) throw new Error(`staff: ${sErr?.message}`);
    staffId = s.id as string;
    ids.staff.push(staffUser.email);

    a = await createTestUser(`b9f3a-a-${tag}`);
    b = await createTestUser(`b9f3a-b-${tag}`);
    users.push(a, b);
    for (const [u, first, last, phone] of [
      [a, 'Ada', 'Lovelace', '91234567'],
      [b, 'Bob', 'Babbage', '98765432'],
    ] as const) {
      const { error } = await admin
        .from('users')
        .update({ first_name: first, last_name: last, full_name: `${first} ${last}`, salutation: 'Dr', phone, phone_country_code: '+852' })
        .eq('id', u.id);
      if (error) throw new Error(`users update: ${error.message}`);
      const { error: pErr } = await admin
        .from('professional_profiles')
        .insert({ user_id: u.id, workplace_text: `B9F3A Workplace ${first}`, department_text: `B9F3A Dept ${first}` });
      if (pErr) throw new Error(`profile: ${pErr.message}`);
    }
    await mkLicence(a, hkcp, 'verified', `B9F3A-A-${tag}`);
    await mkLicence(b, hkcp, 'declared', `B9F3A-B-${tag}`); // declared, never verified

    publishedEvent = await mkEvent(`B9F3A Published ${tag}`, 'published');
    completedEvent = await mkEvent(`B9F3A Completed ${tag}`, 'completed');
    deletedEvent = await mkEvent(`B9F3A Deleted ${tag}`, 'published', { deleted_at: new Date().toISOString() });
    regA = await mkReg(publishedEvent, a, 'B9F3A A', '2026-03-10T18:30:00Z');
    regAcompleted = await mkReg(completedEvent, a, 'B9F3A A completed', null);
    regAdeleted = await mkReg(deletedEvent, a, 'B9F3A A deleted', null);
    regB = await mkReg(publishedEvent, b, 'B9F3A B', null);
  }, 120_000);

  afterAll(async () => {
    // Children first. Licences have no API insert path, but service_role keeps DELETE (Hard Rule 11).
    if (ids.regs.length) await mustDelete(admin.from('registrations').delete().in('id', ids.regs), 'registrations');
    if (ids.licences.length) await mustDelete(admin.from('practitioner_licences').delete().in('id', ids.licences), 'practitioner_licences');
    if (users.length) await mustDelete(admin.from('professional_profiles').delete().in('user_id', users.map((u) => u.id)), 'professional_profiles');
    if (ids.events.length) await mustDelete(admin.from('events').delete().in('id', ids.events), 'events');
    for (const email of ids.staff) await mustDelete(admin.from('staff').delete().eq('email', email), `staff ${email}`);
    for (const u of users) await deleteTestUser(u);

    // Count only what this file created: by recorded id, and by the email prefix.
    const uuids = (xs: string[]) => (xs.length ? xs : ['00000000-0000-0000-0000-000000000000']);
    const count = async (sql: string, params: unknown[]) => Number((await sqlSuperuserQuery<{ n: string }>(sql, params))[0].n);
    const userIds = uuids(users.map((u) => u.id));
    const left = {
      registrations: await count('select count(*) n from public.registrations where id = any($1::uuid[])', [uuids(ids.regs)]),
      licences: await count('select count(*) n from public.practitioner_licences where id = any($1::uuid[]) or user_id = any($2::uuid[])', [uuids(ids.licences), userIds]),
      profiles: await count('select count(*) n from public.professional_profiles where user_id = any($1::uuid[])', [userIds]),
      events: await count('select count(*) n from public.events where id = any($1::uuid[])', [uuids(ids.events)]),
      staff: await count("select count(*) n from public.staff where email like 'b9f3a-%'", []),
      users: await count('select count(*) n from public.users where id = any($1::uuid[])', [userIds]),
      auth_users: await count("select count(*) n from auth.users where email like 'b9f3a-%'", []),
    };
    expect(left).toEqual({ registrations: 0, licences: 0, profiles: 0, events: 0, staff: 0, users: 0, auth_users: 0 });
  });

  it("user A gets A's own values from every table", async () => {
    const values = byKey(ALL_RECORD_SOURCES, await resolve(a.client, ALL_RECORD_SOURCES, { registrationId: regA }));
    expect(values).toEqual({
      'practitioner.full_name': 'Ada Lovelace',
      'practitioner.first_name': 'Ada',
      'practitioner.last_name': 'Lovelace',
      'practitioner.salutation': 'Dr',
      'practitioner.email': a.email,
      'practitioner.phone': '+852 91234567',
      'profile.workplace': 'B9F3A Workplace Ada',
      'profile.department': 'B9F3A Dept Ada',
      'licence.number': `B9F3A-A-${tag}`,
      'licence.type': 'Full',
      'licence.track': 'mchk',
      'licence.cycle_started_on': '31/01/2026',
      'event.title': `B9F3A Published ${tag}`,
      'event.start_date': '11/03/2026',
      'event.end_date': '11/03/2026',
      'event.venue_name': 'B9F3A Hall',
      'event.organiser_name': 'B9F3A Org One, B9F3A Org Two',
      'attendance.check_in_date': '11/03/2026',
    });
  });

  it("A passing B's registration id gets null event values, and never B's", async () => {
    const values = byKey(EVENT_SOURCES, await resolve(a.client, EVENT_SOURCES, { registrationId: regB }));
    expect(Object.values(values).every((v) => v === null)).toBe(true);
    const own = await resolve(a.client, ['practitioner.first_name', 'profile.workplace'], { registrationId: regB });
    expect(own).toEqual({ f0: 'Ada', f1: 'B9F3A Workplace Ada' });
  });

  it('a completed event resolves its title', async () => {
    const v = await resolve(a.client, ['event.title'], { registrationId: regAcompleted });
    expect(v).toEqual({ f0: `B9F3A Completed ${tag}` });
  });

  it('a soft-deleted event does not resolve, though the registration itself is readable', async () => {
    const { data } = await a.client.from('registrations').select('id').eq('id', regAdeleted);
    expect(data).toHaveLength(1);
    const v = byKey(EVENT_SOURCES, await resolve(a.client, EVENT_SOURCES, { registrationId: regAdeleted }));
    expect(Object.values(v).every((x) => x === null)).toBe(true);
  });

  it('a cancelled registration blanks event values', async () => {
    await sqlSuperuser(`update public.registrations set status = 'cancelled' where id = '${regA}'`);
    try {
      const v = await resolve(a.client, ['event.title', 'attendance.check_in_date'], { registrationId: regA });
      expect(v).toEqual({ f0: null, f1: null });
    } finally {
      await sqlSuperuser(`update public.registrations set status = 'registered' where id = '${regA}'`);
    }
  });

  it('no verified licence for the body gives null licence values: other body, declared only, no licence at all', async () => {
    const nulls = { f0: null, f1: null, f2: null, f3: null };
    expect(await resolve(a.client, LICENCE_SOURCES, { bodyId: ptb })).toEqual(nulls); // A is verified in HKCP only
    expect(await resolve(b.client, LICENCE_SOURCES)).toEqual(nulls); // B's HKCP licence is only declared
    expect(await resolve(b.client, LICENCE_SOURCES, { bodyId: ptb })).toEqual(nulls); // B has none in PTB
  });

  it('a signed-out client throws not_signed_in', async () => {
    await expect(resolve(createAnonClient(), ['practitioner.first_name'])).rejects.toThrow('not_signed_in');
  });
});
