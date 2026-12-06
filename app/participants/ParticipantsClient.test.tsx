/** @vitest-environment jsdom */
import { vi } from 'vitest';

vi.mock('./actions', () => ({ exportParticipantsCsv: vi.fn() }));

import { afterEach, describe, expect, it } from 'vitest';
import { cleanup, render, screen, within } from '@testing-library/react';
import { ParticipantsClient } from './ParticipantsClient';

afterEach(cleanup);

// Ivan, 2026-11-29, records A: below the wide breakpoint a participant is one 4rem row, with no sideways scroll.
describe('Participants on a phone', () => {
  it('stacks the email under the name, puts both counts in one cell and drops Last registration', () => {
    render(
      <ParticipantsClient
        participants={[{ email: 'alex@example.invalid', full_name: 'Alex Wong', events_count: 1, attended_count: 0, last_registration: '2026-11-01T00:00:00Z' }]}
      />,
    );
    const cells = within(screen.getAllByRole('row')[1]).getAllByRole('cell');
    // The arrow that says the row opens (an icon, no text) sits in the first cell with the name and the email (pick 4A, 2026-11-30).
    expect(cells[0].textContent).toBe('Alex Wongalex@example.invalid');
    expect(cells[0].querySelector('[data-icon="expand_more"]')).not.toBeNull();
    expect(within(cells[0]).getByText('alex@example.invalid').classList.contains('lg:hidden')).toBe(true);
    const phone = cells.find((c) => c.classList.contains('lg:hidden'))!;
    expect(phone.textContent).toBe('1 event0 attended');
    for (const c of cells.filter((c) => c !== cells[0] && c !== phone)) expect(c.className).toContain('max-lg:hidden');
    const heads = screen.getAllByRole('columnheader');
    expect(heads.filter((h) => h.classList.contains('lg:hidden')).map((h) => h.textContent)).toEqual(['Events']);
    expect(heads.filter((h) => h.classList.contains('max-lg:hidden')).map((h) => h.textContent)).toEqual(['Email', 'Events', 'Attended', 'Last registration']);
  });
});

// A22 (Ivan's pick A, 2026-12-06): a keyboard user can reach and scroll the table, and the table has a name
// (aria-label, not a caption: any caption grows a collapsed-border table by 0.5px in Chrome).
describe('Participants table wrapper', () => {
  it('is a focusable region named Participants around a named table', () => {
    render(
      <ParticipantsClient
        participants={[{ email: 'alex@example.invalid', full_name: 'Alex Wong', events_count: 1, attended_count: 0, last_registration: '2026-11-01T00:00:00Z' }]}
      />,
    );
    const region = screen.getByRole('region', { name: 'Participants' });
    expect(region.getAttribute('tabindex')).toBe('0');
    expect(within(region).getByRole('table', { name: 'Participants' })).toBeInTheDocument();
  });
});
