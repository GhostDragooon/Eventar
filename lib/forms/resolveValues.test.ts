import { describe, it, expect } from 'vitest';
import type { SupabaseClient } from '@supabase/supabase-js';
import { resolveValues } from './resolveValues';
import type { FormMap, ValueSource } from './valueSources';

type Result = { data: unknown; error: { message: string } | null };
type Call = { table: string; ops: [string, unknown[]][] };

// Fake security-rule client: one canned result per table, every chained call recorded.
function fakeClient(opts: {
  user?: { id: string; email?: string; email_confirmed_at?: string | null } | null;
  authError?: boolean;
  authErrorWithUser?: boolean;
  tables?: Record<string, Result | Result[]>;
}) {
  const calls: Call[] = [];
  let getUserCalls = 0;
  const client = {
    auth: {
      getUser: async () => {
        getUserCalls++;
        if (opts.authError) return { data: { user: null }, error: { message: 'jwt expired' } };
        if (opts.authErrorWithUser) return { data: { user: opts.user }, error: { message: 'jwt expired' } };
        return { data: { user: opts.user ?? null }, error: null };
      },
    },
    from(table: string) {
      const call: Call = { table, ops: [] };
      calls.push(call);
      const b: Record<string, unknown> = {};
      for (const m of ['select', 'eq', 'is', 'in', 'order', 'limit']) {
        b[m] = (...args: unknown[]) => {
          call.ops.push([m, args]);
          return b;
        };
      }
      b.maybeSingle = async () => {
        const r = opts.tables?.[table];
        if (!r) throw new Error(`unexpected query on ${table}`);
        return Array.isArray(r) ? r.shift()! : r;
      };
      return b;
    },
  };
  return { client: client as unknown as SupabaseClient, calls, getUserCalls: () => getUserCalls };
}
const ok = (data: unknown): Result => ({ data, error: null });
const fail: Result = { data: null, error: { message: 'boom' } };

const UID = '11111111-1111-1111-1111-111111111111';
const REG = '22222222-2222-2222-2222-222222222222';
const EV = '33333333-3333-3333-3333-333333333333';
const BODY = '44444444-4444-4444-4444-444444444444';
const confirmed = { id: UID, email: 'a@example.invalid', email_confirmed_at: '2026-01-01T00:00:00Z' };

function mapOf(...sources: (ValueSource | [string, ValueSource])[]): FormMap {
  return {
    template_sha256: 'a'.repeat(64),
    fill_method: 'overlay',
    page_count: 1,
    value_registry_version: 'vr-1',
    fields: sources.map((s, i) => {
      const [key, src] = Array.isArray(s) ? s : [`f${i}`, s];
      return {
        field_key: key,
        pdf_field_name: null,
        page: 1,
        rect: { x: 0, y: 0, w: 10, h: 10 },
        field_type: 'text' as const,
        required: false,
        condition: null,
        value_source: src,
      };
    }),
  };
}
const usersRow = {
  first_name: 'Ada',
  last_name: 'Lovelace',
  full_name: 'Ada Lovelace',
  salutation: 'Dr',
  phone: '91234567',
  phone_country_code: '+852',
};
const eventRow = {
  title: 'Spring CPD',
  venue_name: 'Hall A',
  organized_by: [{ name: 'HKCP' }, { name: 'Dept X' }],
  start_time: '2026-03-10T18:00:00Z',
  end_time: '2026-03-10T20:00:00Z',
  timezone: 'Asia/Hong_Kong',
};
const regRow = { event_id: EV, check_in_at: '2026-03-10T18:30:00Z', status: 'registered' };

async function run(
  map: FormMap,
  o: {
    self?: Parameters<typeof fakeClient>[0];
    reader?: Parameters<typeof fakeClient>[0];
    registrationId?: string | null;
    attendeeValues?: Record<string, string>;
  } = {},
) {
  const self = fakeClient(o.self ?? { user: confirmed });
  const reader = fakeClient(o.reader ?? {});
  const values = await resolveValues(
    { self: self.client, eventReader: reader.client },
    { map, bodyId: BODY, registrationId: o.registrationId ?? null, attendeeValues: o.attendeeValues ?? {} },
  );
  return { values, self, reader };
}

describe('resolveValues: identity', () => {
  it('throws not_signed_in on an auth error, on no user, even when every field is typed input', async () => {
    const m = mapOf(['n', 'attendee_entered']);
    await expect(run(m, { self: { authError: true } })).rejects.toThrow('not_signed_in');
    await expect(run(m, { self: { user: null } })).rejects.toThrow('not_signed_in');
    await expect(run(m, { self: { user: confirmed, authErrorWithUser: true } })).rejects.toThrow('not_signed_in');
  });
  it('reads the users row by the id from getUser, never from the arguments', async () => {
    const { values, self } = await run(mapOf('practitioner.first_name'), { self: { user: confirmed, tables: { users: ok(usersRow) } } });
    expect(values).toEqual({ f0: 'Ada' });
    expect(self.calls[0]).toEqual({ table: 'users', ops: [['select', ['first_name,last_name,full_name,salutation,phone,phone_country_code']], ['eq', ['id', UID]]] });
  });
  it('email is null unless confirmed', async () => {
    const m = mapOf('practitioner.email');
    expect((await run(m)).values).toEqual({ f0: 'a@example.invalid' });
    const r = await run(m, { self: { user: { id: UID, email: 'a@example.invalid', email_confirmed_at: null } } });
    expect(r.values).toEqual({ f0: null });
  });
});

describe('resolveValues: practitioner and profile', () => {
  it('maps names, salutation, workplace and department', async () => {
    const { values } = await run(
      mapOf('practitioner.full_name', 'practitioner.first_name', 'practitioner.last_name', 'practitioner.salutation', 'profile.workplace', 'profile.department'),
      { self: { user: confirmed, tables: { users: ok(usersRow), professional_profiles: ok({ workplace_text: ' QMH ', department_text: 'ICU' }) } } },
    );
    expect(values).toEqual({ f0: 'Ada Lovelace', f1: 'Ada', f2: 'Lovelace', f3: 'Dr', f4: 'QMH', f5: 'ICU' });
  });
  it.each([
    ['blank first name', { ...usersRow, first_name: '  ' }],
    ['null first name', { ...usersRow, first_name: null }],
    ['blank last name', { ...usersRow, last_name: '' }],
    ['null last name', { ...usersRow, last_name: null }],
  ])('full name is null for a %s (the stored default is the email prefix)', async (_n, row) => {
    const { values } = await run(mapOf('practitioner.full_name'), {
      self: { user: confirmed, tables: { users: ok({ ...row, full_name: 'a' }) } },
    });
    expect(values).toEqual({ f0: null });
  });
  it.each([
    [{ phone: '91234567', phone_country_code: '+852' }, '+852 91234567'],
    [{ phone: '91234567', phone_country_code: null }, '91234567'],
    [{ phone: '91234567', phone_country_code: '  ' }, '91234567'],
    [{ phone: null, phone_country_code: '+852' }, null],
    [{ phone: '  ', phone_country_code: '+852' }, null],
  ])('phone %j gives %j', async (row, expected) => {
    const { values } = await run(mapOf('practitioner.phone'), { self: { user: confirmed, tables: { users: ok({ ...usersRow, ...row }) } } });
    expect(values).toEqual({ f0: expected });
  });
  it('selects exactly the profile columns', async () => {
    const { self } = await run(mapOf('profile.workplace'), { self: { user: confirmed, tables: { professional_profiles: ok(null) } } });
    expect(self.calls[0].ops).toEqual([['select', ['workplace_text,department_text']], ['eq', ['user_id', UID]]]);
  });
  it('a missing users or profile row gives null values', async () => {
    const { values } = await run(mapOf('practitioner.first_name', 'profile.workplace'), {
      self: { user: confirmed, tables: { users: ok(null), professional_profiles: ok(null) } },
    });
    expect(values).toEqual({ f0: null, f1: null });
  });
});

describe('resolveValues: licence', () => {
  it('reads the first verified licence of the body with the documented order', async () => {
    const { values, self } = await run(mapOf('licence.number', 'licence.type', 'licence.track', 'licence.cycle_started_on'), {
      self: { user: confirmed, tables: { practitioner_licences: ok({ licence_number: 'L-1', licence_type: 'Full', track: 'general', cycle_started_on: '2026-01-31' }) } },
    });
    expect(values).toEqual({ f0: 'L-1', f1: 'Full', f2: 'general', f3: '31/01/2026' });
    expect(self.calls[0].ops).toEqual([
      ['select', ['licence_number,licence_type,track,cycle_started_on']],
      ['eq', ['user_id', UID]],
      ['eq', ['body_id', BODY]],
      ['eq', ['status', 'verified']],
      ['order', ['is_primary', { ascending: false }]],
      ['order', ['verified_at', { ascending: false, nullsFirst: false }]],
      ['order', ['id']],
      ['limit', [1]],
    ]);
  });
  it('no verified licence gives null licence values', async () => {
    const { values } = await run(mapOf('licence.number', 'licence.cycle_started_on'), {
      self: { user: confirmed, tables: { practitioner_licences: ok(null) } },
    });
    expect(values).toEqual({ f0: null, f1: null });
  });
});

describe('resolveValues: event and attendance', () => {
  const m = mapOf('event.title', 'event.venue_name', 'event.organiser_name', 'event.start_date', 'event.end_date', 'attendance.check_in_date');
  const tables = { registrations: ok(regRow) };

  it('reads the registration as the caller, then the event through the event reader by that registration\'s event id', async () => {
    const { values, self, reader } = await run(m, {
      registrationId: REG,
      self: { user: confirmed, tables },
      reader: { tables: { events: ok(eventRow) } },
    });
    expect(values).toEqual({
      f0: 'Spring CPD',
      f1: 'Hall A',
      f2: 'HKCP, Dept X',
      f3: '11/03/2026',
      f4: '11/03/2026',
      f5: '11/03/2026',
    });
    expect(self.calls.map((c) => c.table)).toEqual(['registrations']);
    expect(self.calls[0].ops).toEqual([
      ['select', ['event_id,check_in_at,status']],
      ['eq', ['id', REG]],
      ['eq', ['user_id', UID]],
    ]);
    expect(reader.calls).toHaveLength(1);
    expect(reader.calls[0]).toEqual({
      table: 'events',
      ops: [
        ['select', ['title,venue_name,organized_by,start_time,end_time,timezone']],
        ['eq', ['id', EV]],
        ['is', ['deleted_at', null]],
        ['in', ['status', ['published', 'completed']]],
      ],
    });
  });
  it('blanks every event and attendance value for a null registration id, a missing row, and a cancelled registration, without querying events', async () => {
    for (const o of [
      { registrationId: null, tables },
      { registrationId: REG, tables: { registrations: ok(null) } },
      { registrationId: REG, tables: { registrations: ok({ ...regRow, status: 'cancelled' }) } },
    ]) {
      const { values, reader } = await run(m, { registrationId: o.registrationId, self: { user: confirmed, tables: o.tables }, reader: { tables: { events: ok(eventRow) } } });
      expect(Object.values(values).every((v) => v === null)).toBe(true);
      expect(reader.calls).toHaveLength(0);
    }
  });
  it('no event row (deleted or draft) blanks event values and the check-in date', async () => {
    const { values } = await run(m, { registrationId: REG, self: { user: confirmed, tables }, reader: { tables: { events: ok(null) } } });
    expect(Object.values(values).every((v) => v === null)).toBe(true);
  });
  it('a null check-in time gives a null check-in date', async () => {
    const { values } = await run(mapOf('attendance.check_in_date', 'event.title'), {
      registrationId: REG,
      self: { user: confirmed, tables: { registrations: ok({ ...regRow, check_in_at: null }) } },
      reader: { tables: { events: ok(eventRow) } },
    });
    expect(values).toEqual({ f0: null, f1: 'Spring CPD' });
  });
  it('prints dates in the event timezone: one instant, two different dates', async () => {
    const instant = '2026-03-10T18:00:00Z'; // 11 March 02:00 in Hong Kong, 10 March 14:00 in New York
    const dates = mapOf('event.start_date', 'attendance.check_in_date');
    const go = (timezone: string) =>
      run(dates, {
        registrationId: REG,
        self: { user: confirmed, tables: { registrations: ok({ ...regRow, check_in_at: instant }) } },
        reader: { tables: { events: ok({ ...eventRow, start_time: instant, timezone }) } },
      });
    expect((await go('Asia/Hong_Kong')).values).toEqual({ f0: '11/03/2026', f1: '11/03/2026' });
    expect((await go('America/New_York')).values).toEqual({ f0: '10/03/2026', f1: '10/03/2026' });
  });
  it('organiser name keeps the non-blank names; none or a non-array gives null', async () => {
    const go = (organized_by: unknown) =>
      run(mapOf('event.organiser_name'), { registrationId: REG, self: { user: confirmed, tables }, reader: { tables: { events: ok({ ...eventRow, organized_by }) } } });
    expect((await go([{ name: ' A ' }, { name: '' }, { name: 5 }, {}, null, { name: 'B' }])).values).toEqual({ f0: 'A, B' });
    expect((await go([])).values).toEqual({ f0: null });
    expect((await go(null)).values).toEqual({ f0: null });
  });
  it('does not touch the events table when no field needs an event', async () => {
    const { reader } = await run(mapOf('practitioner.email'), { registrationId: REG });
    expect(reader.calls).toHaveLength(0);
  });
});

describe('resolveValues: typed input', () => {
  const m = mapOf(['typed', 'attendee_entered'], ['first', 'practitioner.first_name']);
  const tables = { users: ok(usersRow) };

  it('fills attendee_entered fields only, trimmed; empty becomes null; a missing key is null', async () => {
    expect((await run(m, { self: { user: confirmed, tables }, attendeeValues: { typed: '  hello ' } })).values).toEqual({ typed: 'hello', first: 'Ada' });
    expect((await run(m, { self: { user: confirmed, tables }, attendeeValues: { typed: '   ' } })).values.typed).toBeNull();
    expect((await run(m, { self: { user: confirmed, tables } })).values.typed).toBeNull();
  });
  it('typed input never replaces a record value, and an invalid value under a record key is ignored', async () => {
    const r = await run(m, { self: { user: confirmed, tables }, attendeeValues: { first: 'Mallory', typed: 'x' } });
    expect(r.values.first).toBe('Ada');
    const r2 = await run(m, { self: { user: confirmed, tables }, attendeeValues: { first: 'x'.repeat(9999) as string } });
    expect(r2.values.first).toBe('Ada');
  });
  it('reads own keys only: an inherited name is not typed input', async () => {
    const r = await run(mapOf(['constructor', 'attendee_entered']), { attendeeValues: {} });
    expect(r.values).toEqual({ constructor: null });
  });
  it('rejects a value over 500 characters, measured before trimming, and a non-string', async () => {
    const go = (v: unknown) => run(m, { self: { user: confirmed, tables }, attendeeValues: { typed: v as string } });
    await expect(go('x'.repeat(501))).rejects.toThrow('invalid_attendee_value');
    await expect(go(' '.repeat(2) + 'x'.repeat(499))).rejects.toThrow('invalid_attendee_value');
    await expect(go(42)).rejects.toThrow('invalid_attendee_value');
    await expect(go(null)).rejects.toThrow('invalid_attendee_value');
    expect((await go('x'.repeat(500))).values.typed).toBe('x'.repeat(500));
  });
  it('a map that skipped the schema with a value_source such as constructor or __proto__ yields null, not a prototype member', async () => {
    const m = mapOf('practitioner.email');
    m.fields[0].value_source = 'constructor' as ValueSource;
    m.fields.push({ ...m.fields[0], field_key: 'g', value_source: '__proto__' as ValueSource });
    expect((await run(m)).values).toEqual({ f0: null, g: null });
  });
  it('returns one key per map field', async () => {
    const r = await run(mapOf('practitioner.first_name', 'licence.number', 'event.title'), {
      self: { user: confirmed, tables: { users: ok(usersRow), practitioner_licences: ok(null) } },
    });
    expect(Object.keys(r.values)).toEqual(['f0', 'f1', 'f2']);
  });
});

describe('resolveValues: failures are visible', () => {
  it.each([
    ['users', mapOf('practitioner.first_name')],
    ['professional_profiles', mapOf('profile.workplace')],
    ['practitioner_licences', mapOf('licence.number')],
    ['registrations', mapOf('event.title')],
  ])('a %s query error throws query_failed, with no value in the message', async (table, m) => {
    const err = await run(m, { registrationId: REG, self: { user: confirmed, tables: { [table]: fail } } }).catch((e: Error) => e);
    expect(err).toBeInstanceOf(Error);
    expect((err as Error).message).toBe('query_failed');
  });
  it('an events query error throws query_failed', async () => {
    await expect(
      run(mapOf('event.title'), { registrationId: REG, self: { user: confirmed, tables: { registrations: ok(regRow) } }, reader: { tables: { events: fail } } }),
    ).rejects.toThrow('query_failed');
  });
});
