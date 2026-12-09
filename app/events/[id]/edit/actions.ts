'use server';
import { revalidatePath } from 'next/cache';
import { requireStaff, canManageEvent, canPublishEvents } from '@/lib/auth';
import { NOT_EVENT_WRITER } from '@/lib/lifecycle/eventLifecycle';
import { supabaseServer } from '@/lib/supabase/server';
import { supabaseAdmin } from '@/lib/supabase/admin';
import { buildEventQrPng } from '@/lib/qr';
import { getRequestOrigin } from '@/lib/origin';
import { buildCsv } from '@/lib/csv';
import { isoInTz, resolveViewerTz, ymdInTz } from '@/lib/tz';
import { EVENT_DATE_PAST_PUBLISH } from '@/app/events/new/schema';
import { headers } from 'next/headers';
import { slugifyTitle } from '@/lib/slugify';

const PUBLISH_ROLE_REFUSED = "Your role cannot publish events. Ask an organizer admin to publish this draft.";

// `stale`: the event is no longer a current draft, so the page the organiser is looking at is out of date.
type PublishResult = { ok: true } | { error: string; stale?: true };

// Refusals come back as a result the draft card shows inline; they used to be
// thrown, which ended on the crash page for something an organiser can fix by
// asking a colleague. An unexpected database failure still throws, into the
// organiser error boundary (CLAUDE.md rule 12: never report success).
export async function publishEvent(id: string): Promise<PublishResult> {
  const staff = await requireStaff();
  // Said before the database is asked, in the same words the form uses.
  if (!canPublishEvents(staff.role)) return { error: PUBLISH_ROLE_REFUSED };
  const supabase = await supabaseServer();
  // A draft may keep a past date while it is edited (updateEvent), but it cannot go live on one. Read through the
  // caller's own RLS: a row they cannot see comes back null and the RPC below gives its usual refusal, so this
  // check never tells a stranger anything about another organisation's event.
  const { data: row, error: rowErr } = await supabase.from('events').select('start_time, timezone').eq('id', id).maybeSingle();
  if (rowErr) throw rowErr;
  if (row && ymdInTz(row.start_time, row.timezone) < ymdInTz(new Date(), row.timezone)) return { error: EVENT_DATE_PAST_PUBLISH };
  // Atomic + audited via publish_event() (SECURITY DEFINER): owner-exclusive
  // check happens in-function now. With the role already vetted above, a 42501
  // here means "event not found or not in your organisation".
  // p_actor_override: inert for a real session (only honoured when
  // auth.role()='service_role', which a forged JWT cannot produce) — makes
  // this callable under review mode too, see 20260814020000.
  const { error } = await supabase.rpc('publish_event', { p_event_id: id, p_actor_override: staff.id });
  if (error) {
    // Q51: the event belongs to someone this account may not act for.
    if (error.code === '42501' && error.details === 'not_event_writer') return { error: NOT_EVENT_WRITER };
    if (error.code === '42501') {
      return { error: 'Cannot publish: event not found or not in your organisation.' };
    }
    // 20261002010000: only an active draft can be published.
    if (error.code === '22023' && error.message.startsWith('publish_event:')) {
      return { error: "This event cannot be published because it is no longer a current draft. It may have been cancelled or deleted.", stale: true };
    }
    throw error;
  }
  revalidatePath(`/events/${id}/edit`);
  revalidatePath(`/events/${id}`);
  revalidatePath('/dashboard');
  return { ok: true };
}

export async function getEventQrPng(
  eventId: string,
): Promise<{ pngBase64: string; filename: string } | { error: string }> {
  const staff = await requireStaff();
  const supabase = await supabaseServer();

  const { data: event, error: readErr } = await supabase
    .from('events')
    .select('id, title, status, organisation_id')
    .eq('id', eventId)
    .maybeSingle();
  if (readErr) throw readErr;

  // Silent-failure-visibility: surface "not found" rather than letting RLS
  // turn this into a 0-row success (CLAUDE.md rule 12). Same pattern as
  // publishEvent above.
  if (!event) {
    return { error: 'Event not found.' };
  }

  // Ownership gate — NOT provided by the read above: supabaseServer() is an
  // anon-scoped client whose only matching policy is events_public_read_published
  // (any authenticated principal reads any published event), so requireStaff()
  // alone would let a non-owner staffer mint this event's QR. Owner-or-manager,
  // same shape as emailActions.ts::authorizeEvent. 'Event not found' hides
  // existence from a non-owner (matches the not-found copy above).
  const canManage = canManageEvent(event, staff);
  if (!canManage) return { error: 'Event not found.' };

  // Defense in depth — the UI also gates on event.status === 'published',
  // but a future refactor that exposes this action elsewhere would skip the
  // UI guard. Belt + braces.
  if (event.status !== 'published') {
    return { error: 'QR is available after publishing.' };
  }

  // Origin via NEXT_PUBLIC_SITE_URL (with header fallback in dev) — prevents
  // host-header spoofing from poisoning the QR URL. See lib/origin.ts.
  const origin = await getRequestOrigin();

  return buildEventQrPng({ id: event.id, title: event.title }, origin);
}

export async function exportRegistrantsCsv(
  eventId: string,
  viewerTz?: string,
): Promise<{ csvBase64: string; filename: string } | { error: string }> {
  const staff = await requireStaff();
  const supabase = await supabaseServer();

  // .maybeSingle() lets us surface "not found" as a real error rather than
  // letting a silently-empty result trickle through (CLAUDE.md rule 12).
  const { data: event, error: readErr } = await supabase
    .from('events')
    .select('id, title, start_time, end_time, timezone, venue_name, max_attendees, organisation_id')
    .eq('id', eventId)
    .maybeSingle();
  if (readErr) throw readErr;
  if (!event) return { error: 'Event not found.' };

  // Ownership gate. The old comment claimed "RLS gates the event read to the
  // organizer / manager" — it does not: supabaseServer() reads via the anon
  // events_public_read_published policy (any authenticated principal reads any
  // published event), and the registrant rows below are read via supabaseAdmin()
  // (RLS bypassed). Without this check any active staff row could export another
  // organiser's full registrant name+email list. Owner-or-manager, matching
  // emailActions.ts::authorizeEvent; 'Event not found' hides existence.
  const canManage = canManageEvent(event, staff);
  if (!canManage) return { error: 'Event not found.' };

  // Single rows query is the source of truth for both the gate and the
  // metadata count — eliminates the race window where a separate `count`
  // query and the rows query could disagree if a registration lands in
  // between. Safe at the 200-attendee project scale.
  //
  // Service-role row read: organizer has already passed requireStaff and RLS
  // gated their event read above. The rows-themselves SELECT under admin
  // mirrors the email_log + capacity-count pattern used elsewhere.
  const admin = supabaseAdmin();
  const { data: rows, error: rowsErr } = await admin
    .from('registrations')
    .select('full_name, email, registered_at')
    .eq('event_id', event.id)
    .order('registered_at', { ascending: true });
  if (rowsErr) throw rowsErr;

  // "Registration closed" gate: event over OR at capacity. Same trigger logic
  // documented in design doc §C.
  const registeredCount = rows?.length ?? 0;
  const endTimeMs = new Date(event.end_time).getTime();
  const atCapacity =
    event.max_attendees != null && registeredCount >= event.max_attendees;
  const ended = endTimeMs < Date.now();

  if (!atCapacity && !ended) {
    return { error: 'Registration is not closed yet.' };
  }

  // CSV layout per design doc §C: event metadata header, blank separator row,
  // column header, data rows. Times are emitted as ISO in the exporting person's zone
  // (see the zone note below) with its offset, plus (timezone), so the organizer can re-parse them deterministically; the venue/title go through
  // buildCsv's escape so commas in titles don't break parsing.
  // An event's time belongs to its venue (Ivan 2026-11-21: HK event, HK clock), and the reader sees it relative to
  // their own clock too. So Start and End keep the venue's zone, and when the exporter is elsewhere (browser zone,
  // else IP zone) two more rows give the same instants in their zone, so the difference is already worked out.
  const viewerZone = resolveViewerTz([viewerTz, (await headers()).get('x-vercel-ip-timezone')], event.timezone);
  const metadata: string[][] = [
    ['Event', event.title],
    ['Start', `${isoInTz(event.start_time, event.timezone)} (${event.timezone})`],
    ['End', `${isoInTz(event.end_time, event.timezone)} (${event.timezone})`],
    ...(viewerZone === event.timezone
      ? []
      : [
          ['Start (your time)', `${isoInTz(event.start_time, viewerZone)} (${viewerZone})`],
          ['End (your time)', `${isoInTz(event.end_time, viewerZone)} (${viewerZone})`],
        ]),
    ['Venue', event.venue_name],
    ['Total registered', String(registeredCount)],
    [''], // blank separator row
    ['full_name', 'email', 'registered_at'],
  ];
  const dataRows: string[][] = (rows ?? []).map(r => [
    r.full_name,
    r.email,
    r.registered_at,
  ]);

  const csv = buildCsv([...metadata, ...dataRows]);
  const csvBase64 = Buffer.from(csv, 'utf-8').toString('base64');

  // YYYYMMDD in UTC for filename stability across timezones. Slug fallback
  // matches the QR filename pattern.
  const slug = slugifyTitle(event.title);
  const today = new Date().toISOString().slice(0, 10).replace(/-/g, '');
  const filename = `registrants-${slug || event.id}-${today}.csv`;

  return { csvBase64, filename };
}
