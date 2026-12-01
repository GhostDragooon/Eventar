import { NextResponse, type NextRequest } from 'next/server';
import { z } from 'zod';
import { supabaseServer } from '@/lib/supabase/server';
import { rateLimitByIp } from '@/lib/rateLimit';
import { getRequestOrigin } from '@/lib/origin';
import { buildIcs } from '@/lib/calendarLinks';

// Public .ics download — the "Apple Calendar" link in Email #1. Published
// events only (anon RLS enforces the same); rate-limited like every public
// GET endpoint. Not under /api/* (that namespace is reserved for Phase 9
// cron callbacks); this is a public resource of the event page.
export async function GET(
  _req: NextRequest,
  { params }: { params: Promise<{ id: string }> },
) {
  const { id } = await params;

  const limit = await rateLimitByIp('calendarIcs', { windowMs: 60_000, max: 60 });
  if (!limit.allowed) return new NextResponse('Too many requests', { status: 429 });

  // A malformed id is a permanent "no such event"; the database would refuse it and read as a 503.
  if (!z.guid().safeParse(id).success) return new NextResponse('Not found', { status: 404 });

  const supabase = await supabaseServer();
  const { data: event, error: eventErr } = await supabase
    .from('events')
    .select('id, title, status, start_time, end_time, venue_name, venue_address')
    .eq('id', id)
    .maybeSingle();
  // 503, not 404: a discarded error told the calendar client the event does
  // not exist, which is a permanent answer to a temporary problem — some
  // clients stop retrying a subscription on 404 (rule 12).
  if (eventErr) return new NextResponse('Service unavailable', { status: 503 });
  if (!event || event.status !== 'published') {
    return new NextResponse('Not found', { status: 404 });
  }

  const origin = await getRequestOrigin();
  const venue = event.venue_address ? `${event.venue_name}, ${event.venue_address}` : event.venue_name;
  const ics = buildIcs({
    title: event.title,
    startIso: event.start_time,
    endIso: event.end_time,
    venue,
    detailsUrl: `${origin}/events/${event.id}`,
    uid: event.id,
  });

  return new NextResponse(ics, {
    status: 200,
    headers: {
      'Content-Type': 'text/calendar; charset=utf-8',
      'Content-Disposition': 'attachment; filename="event.ics"',
    },
  });
}
