import { isSessionBlockKind } from '@/lib/agenda';
import { isoInTz } from '@/lib/tz';

// schema.org Event for the public event page, so search engines can read the programme. Sessions become subEvents;
// breaks and transitions are not events and stay out. Times carry the venue's offset, the same clock the page shows.

type LdEvent = {
  title: string;
  description?: string | null;
  start_time: string;
  end_time: string;
  timezone: string;
  venue_name?: string | null;
  venue_address?: string | null;
  city?: string | null;
  country?: string | null;
};

type LdBlock = { kind: string; title: string; start_time: string; end_time: string; topics: unknown };

export function eventJsonLd(event: LdEvent, blocks: LdBlock[]) {
  const tz = event.timezone;
  // Search engines reject a Place without an address: fall back to the city and country the page also holds.
  const address = event.venue_address || [event.city, event.country].filter(Boolean).join(', ');
  const location = event.venue_name
    ? { '@type': 'Place', name: event.venue_name, ...(address ? { address } : {}) }
    : undefined;
  const subEvent = blocks
    .filter((b) => isSessionBlockKind(b.kind))
    .map((b) => {
      const topics: unknown[] = Array.isArray(b.topics) ? b.topics : [];
      const names = [
        ...new Set(
          topics
            .map((t) => (t as { speaker_name?: unknown })?.speaker_name)
            .filter((n): n is string => typeof n === 'string' && n.trim() !== '')
            .map((n) => n.trim()),
        ),
      ];
      return {
        '@type': 'Event',
        name: b.title,
        startDate: isoInTz(b.start_time, tz),
        endDate: isoInTz(b.end_time, tz),
        ...(location ? { location } : {}),
        ...(names.length ? { performer: names.map((name) => ({ '@type': 'Person', name })) } : {}),
      };
    });
  return {
    '@context': 'https://schema.org',
    '@type': 'Event',
    name: event.title,
    ...(event.description ? { description: event.description } : {}),
    startDate: isoInTz(event.start_time, tz),
    endDate: isoInTz(event.end_time, tz),
    ...(location ? { location } : {}),
    ...(subEvent.length ? { subEvent } : {}),
  };
}

// Organizer text goes inside a <script> element: escape "<" so a title cannot close it.
export function jsonLdScript(ld: object): string {
  return JSON.stringify(ld).replace(/</g, '\\u003c');
}
