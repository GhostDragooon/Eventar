import { describe, expect, it } from 'vitest';
import { eventJsonLd, jsonLdScript } from './eventJsonLd';

const event = {
  title: 'Cardiology update',
  description: 'A one-day update.',
  start_time: '2026-12-10T00:30:00Z',
  end_time: '2026-12-11T04:15:00Z',
  timezone: 'Asia/Hong_Kong',
  venue_name: 'Harbour Hall',
  venue_address: '1 Pier Road',
};

const blocks = [
  { kind: 'break', title: 'Coffee', start_time: '2026-12-10T00:30:00Z', end_time: '2026-12-10T01:00:00Z', topics: [] },
  {
    kind: 'lecture',
    title: 'Troponin in CKD',
    start_time: '2026-12-10T01:00:00Z',
    end_time: '2026-12-10T02:00:00Z',
    topics: [
      { title: 'Part 1', speaker_name: 'Dr A', speaker_credential: 'MBBS' },
      { title: 'Part 2', speaker_name: 'Dr A' },
      { title: 'Part 3', speaker_name: 'Dr B' },
      { title: 'Part 4', speaker_name: '  ' },
    ],
  },
  { kind: 'keynote', title: 'Opening keynote', start_time: '2026-12-10T02:00:00Z', end_time: '2026-12-10T03:00:00Z', topics: null },
];

describe('eventJsonLd', () => {
  const ld = eventJsonLd(event, blocks);

  it('describes the event with venue-offset times and the venue as shown', () => {
    expect(ld).toMatchObject({
      '@context': 'https://schema.org',
      '@type': 'Event',
      name: 'Cardiology update',
      startDate: '2026-12-10T08:30:00+08:00',
      endDate: '2026-12-11T12:15:00+08:00',
      location: { '@type': 'Place', name: 'Harbour Hall', address: '1 Pier Road' },
    });
  });

  it('lists sessions as subEvents, leaves breaks out, and names each speaker once', () => {
    expect(ld.subEvent).toEqual([
      {
        '@type': 'Event',
        name: 'Troponin in CKD',
        startDate: '2026-12-10T09:00:00+08:00',
        endDate: '2026-12-10T10:00:00+08:00',
        location: { '@type': 'Place', name: 'Harbour Hall', address: '1 Pier Road' },
        performer: [
          { '@type': 'Person', name: 'Dr A' },
          { '@type': 'Person', name: 'Dr B' },
        ],
      },
      {
        '@type': 'Event',
        name: 'Opening keynote',
        startDate: '2026-12-10T10:00:00+08:00',
        endDate: '2026-12-10T11:00:00+08:00',
        location: { '@type': 'Place', name: 'Harbour Hall', address: '1 Pier Road' },
      },
    ]);
  });

  it('falls back to city and country when the venue has no street address', () => {
    expect(eventJsonLd({ ...event, venue_address: null, city: 'Hong Kong', country: 'China' }, []).location).toEqual({
      '@type': 'Place', name: 'Harbour Hall', address: 'Hong Kong, China',
    });
  });

  it('omits location when the event has no venue name', () => {
    expect(eventJsonLd({ ...event, venue_name: null }, []).location).toBeUndefined();
  });

  it('escapes < so an organizer title cannot close the script tag', () => {
    const out = jsonLdScript(eventJsonLd({ ...event, title: '</script><script>alert(1)</script>' }, []));
    expect(out).not.toContain('</script>');
    expect(JSON.parse(out).name).toBe('</script><script>alert(1)</script>');
  });
});
