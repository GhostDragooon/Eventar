// B9-F3-A: turn an approved field map into the values to print, from Eventar records only
// (R3.4 of the RAG plan; registry vr-1). Plain code: it never calls the B9 service and writes
// nothing. Errors carry a code, never a value (no PII in messages or logs).
import type { SupabaseClient } from '@supabase/supabase-js';
import type { FormMap, ValueSource } from './valueSources';

type UserRow = {
  first_name: string | null;
  last_name: string | null;
  full_name: string | null;
  salutation: string | null;
  phone: string | null;
  phone_country_code: string | null;
};
type ProfileRow = { workplace_text: string | null; department_text: string | null };
type LicenceRow = {
  licence_number: string | null;
  licence_type: string | null;
  track: string | null;
  cycle_started_on: string | null;
};
type RegistrationRow = { event_id: string; check_in_at: string | null; status: string };
type EventRow = {
  title: string | null;
  venue_name: string | null;
  organized_by: unknown;
  start_time: string | null;
  end_time: string | null;
  timezone: string;
};

const MAX_TYPED = 500;

// A thenable query result: a query error throws a fixed code; no row is null.
async function one<T>(q: PromiseLike<{ data: unknown; error: unknown }>): Promise<T | null> {
  const { data, error } = await q;
  if (error) throw new Error('query_failed');
  return (data ?? null) as T | null;
}

const clean = (v: unknown): string | null => {
  if (typeof v !== 'string') return null;
  const t = v.trim();
  return t === '' ? null : t;
};

function formatInstant(iso: string | null, timeZone: string): string | null {
  if (!iso) return null;
  return new Intl.DateTimeFormat('en-GB', { day: '2-digit', month: '2-digit', year: 'numeric', timeZone }).format(new Date(iso));
}
// A date column has no time and no zone: reverse its parts, never shift it.
function formatDateColumn(d: string | null): string | null {
  const m = d ? /^(\d{4})-(\d{2})-(\d{2})$/.exec(d) : null;
  return m ? `${m[3]}/${m[2]}/${m[1]}` : null;
}

function organiserNames(organizedBy: unknown): string | null {
  if (!Array.isArray(organizedBy)) return null;
  const names = organizedBy
    .map((o) => clean((o as { name?: unknown } | null)?.name))
    .filter((n): n is string => n !== null);
  return names.length ? names.join(', ') : null;
}

/**
 * Resolves each map field to a value from Eventar records (registry vr-1), keyed by `field_key`.
 *
 * - `null` means "no value", for any of: no record, a licence that is not `verified` or is for another body, an
 *   unconfirmed email, a blank first or last name (which blanks `practitioner.full_name`), a null, cancelled or foreign
 *   `registrationId`, an event that is deleted or not published or completed, or no check-in yet. The cause is not reported.
 * - Typed input counts only for `attendee_entered` fields. A gap in a record value cannot be filled by typing: the map
 *   must use `attendee_entered` for that field, or the attendee must fix the record (profile, licence) and retry.
 * - `registrationId` is checked only against the signed-in user. F6 must choose it on the server for the form's own
 *   event, never from client input: another registration of the same user would print that event's facts on this form.
 * - Errors are `Error`s whose message is a code: `not_signed_in`, `query_failed`, `invalid_attendee_value`.
 */
export async function resolveValues(
  clients: { self: SupabaseClient; eventReader: SupabaseClient },
  args: { map: FormMap; bodyId: string; registrationId: string | null; attendeeValues: Record<string, string> },
): Promise<Record<string, string | null>> {
  const { self, eventReader } = clients;
  const { map, bodyId, registrationId, attendeeValues } = args;

  const { data: auth, error: authError } = await self.auth.getUser();
  if (authError || !auth.user) throw new Error('not_signed_in');
  const uid = auth.user.id;

  // Typed input counts only for attendee_entered fields; every other key is ignored.
  const typed = new Map<string, string | null>();
  for (const f of map.fields) {
    if (f.value_source !== 'attendee_entered' || !Object.hasOwn(attendeeValues, f.field_key)) continue;
    const v: unknown = attendeeValues[f.field_key];
    if (typeof v !== 'string' || v.length > MAX_TYPED) throw new Error('invalid_attendee_value');
    typed.set(f.field_key, clean(v));
  }

  const needs = (prefix: string) => map.fields.some((f) => f.value_source.startsWith(prefix));
  const known = new Map<ValueSource, string | null>();

  if (map.fields.some((f) => f.value_source.startsWith('practitioner.') && f.value_source !== 'practitioner.email')) {
    const u = await one<UserRow>(
      self.from('users').select('first_name,last_name,full_name,salutation,phone,phone_country_code').eq('id', uid).maybeSingle(),
    );
    const first = clean(u?.first_name);
    const last = clean(u?.last_name);
    const phone = clean(u?.phone);
    const code = clean(u?.phone_country_code);
    known.set('practitioner.first_name', first);
    known.set('practitioner.last_name', last);
    known.set('practitioner.full_name', first && last ? clean(u?.full_name) : null);
    known.set('practitioner.salutation', clean(u?.salutation));
    known.set('practitioner.phone', phone ? (code ? `${code} ${phone}` : phone) : null);
  }
  known.set('practitioner.email', auth.user.email_confirmed_at ? clean(auth.user.email) : null);

  if (needs('profile.')) {
    const p = await one<ProfileRow>(
      self.from('professional_profiles').select('workplace_text,department_text').eq('user_id', uid).maybeSingle(),
    );
    known.set('profile.workplace', clean(p?.workplace_text));
    known.set('profile.department', clean(p?.department_text));
  }

  if (needs('licence.')) {
    const l = await one<LicenceRow>(
      self
        .from('practitioner_licences')
        .select('licence_number,licence_type,track,cycle_started_on')
        .eq('user_id', uid)
        .eq('body_id', bodyId)
        .eq('status', 'verified')
        .order('is_primary', { ascending: false })
        .order('verified_at', { ascending: false, nullsFirst: false })
        .order('id')
        .limit(1)
        .maybeSingle(),
    );
    known.set('licence.number', clean(l?.licence_number));
    known.set('licence.type', clean(l?.licence_type));
    known.set('licence.track', clean(l?.track));
    known.set('licence.cycle_started_on', formatDateColumn(clean(l?.cycle_started_on)));
  }

  if ((needs('event.') || needs('attendance.')) && registrationId) {
    const reg = await one<RegistrationRow>(
      self.from('registrations').select('event_id,check_in_at,status').eq('id', registrationId).eq('user_id', uid).maybeSingle(),
    );
    if (reg && reg.status !== 'cancelled') {
      // The one service-role read: an attendee can read only published events, so a completed one needs
      // this lookup. The caller's own registration names the single id.
      const ev = await one<EventRow>(
        eventReader
          .from('events')
          .select('title,venue_name,organized_by,start_time,end_time,timezone')
          .eq('id', reg.event_id)
          .is('deleted_at', null)
          .in('status', ['published', 'completed'])
          .maybeSingle(),
      );
      if (ev) {
        known.set('event.title', clean(ev.title));
        known.set('event.venue_name', clean(ev.venue_name));
        known.set('event.organiser_name', organiserNames(ev.organized_by));
        known.set('event.start_date', formatInstant(ev.start_time, ev.timezone));
        known.set('event.end_date', formatInstant(ev.end_time, ev.timezone));
        known.set('attendance.check_in_date', formatInstant(reg.check_in_at, ev.timezone));
      }
    }
  }

  return Object.fromEntries(
    map.fields.map((f) => [f.field_key, f.value_source === 'attendee_entered' ? (typed.get(f.field_key) ?? null) : (known.get(f.value_source) ?? null)]),
  );
}
