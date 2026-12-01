import fs from 'node:fs';
import { describe, expect, it } from 'vitest';

// Ivan, 2026-11-29, row A: every record list uses one minimum row height (4rem) and one heading height (2.75rem).
// The rendered heights are measured live; this guard stops a list from dropping the shared class.
const read = (f: string) => fs.readFileSync(f, 'utf8');

const LISTS: [file: string, rows: number, heads: number][] = [
  ['app/events/[id]/checkin/RosterClient.tsx', 1, 1],
  ['app/events/[id]/checkin/SpeakersCard.tsx', 1, 0],
  ['app/events/[id]/registrations/RegistrationsClient.tsx', 1, 0],
  ['app/participants/ParticipantsClient.tsx', 1, 1],
  ['app/settings/team/TeamClient.tsx', 1, 1],
  ['components/details/EmailDeliveryStrip.tsx', 1, 1],
  ['components/details/AttendanceSection.tsx', 1, 0],
  ['app/account/profile/ProfileClient.tsx', 1, 0],
  ['app/account/complete/CompleteClient.tsx', 1, 0],
  ['app/account/record/RecordClient.tsx', 2, 0],
  ['app/account/registrations/RegistrationRows.tsx', 1, 0],
  ['app/account/AccountClient.tsx', 1, 0],
];

describe('one row height for every record list', () => {
  it('globals.css sets 4rem rows and 2.75rem headings, for list items and table rows', () => {
    const css = read('app/globals.css');
    expect(css).toMatch(/\.record-row \{[^}]*min-height: 4rem/);
    expect(css).toMatch(/tr\.record-row \{[^}]*height: 4rem/);
    expect(css).toMatch(/\.record-head \{[^}]*min-height: 2\.75rem/);
    expect(css).toMatch(/tr\.record-head \{[^}]*height: 2\.75rem/);
  });

  it.each(LISTS)('%s uses the shared row classes', (file, rows, heads) => {
    const src = read(file);
    expect(src.match(/\brecord-row\b/g)?.length ?? 0).toBeGreaterThanOrEqual(rows);
    expect(src.match(/\brecord-head\b/g)?.length ?? 0).toBeGreaterThanOrEqual(heads);
  });
});
