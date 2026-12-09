/** @vitest-environment jsdom */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { cleanup, render, screen } from '@testing-library/react';
import DateTimeSection from './DateTimeSection';

// The typed time is read in the BROWSER's zone but stored against the venue's zone. The line under test tells the
// organiser what the attendees will see. The browser zone is pinned with TZ and the dates are fixed, one in winter
// and one in summer, so daylight saving is covered and nothing depends on today's date.
afterEach(() => {
  cleanup();
  vi.unstubAllEnvs();
});

// DatePicker has its own live region, so the line is found by its test id and its role is asserted here.
function line() {
  const el = screen.getByTestId('venue-time-line');
  expect(el).toHaveAttribute('role', 'status');
  return el;
}

function show(opts: { tz: string; venueTz: string | null; date: string; start: number | null }) {
  vi.stubEnv('TZ', opts.tz);
  return render(
    <DateTimeSection
      value={{ date: opts.date, startMinutes: opts.start, endMinutes: opts.start === null ? null : opts.start + 60 }}
      onChange={() => {}}
      venueTz={opts.venueTz}
    />,
  );
}

describe('DateTimeSection: what attendees will see', () => {
  beforeEach(() => vi.unstubAllEnvs());

  it('Hong Kong organizer, London venue, winter: 09:00 typed shows as 01:00', () => {
    show({ tz: 'Asia/Hong_Kong', venueTz: 'Europe/London', date: '2026-12-01', start: 9 * 60 });
    const el = line();
    expect(el).toHaveTextContent(
      'You entered 09:00 (Asia/Hong_Kong, GMT+8). Attendees will see 01:00 (Europe/London, GMT).',
    );
  });

  it('same pair in summer: London is on BST, so 09:00 typed shows as 02:00', () => {
    show({ tz: 'Asia/Hong_Kong', venueTz: 'Europe/London', date: '2026-07-01', start: 9 * 60 });
    expect(line()).toHaveTextContent(
      'You entered 09:00 (Asia/Hong_Kong, GMT+8). Attendees will see 02:00 (Europe/London, BST).',
    );
  });

  it('names the day when the venue is on another date', () => {
    show({ tz: 'Asia/Hong_Kong', venueTz: 'Europe/London', date: '2026-12-01', start: 5 * 60 });
    expect(line()).toHaveTextContent('Attendees will see 21:00 on 30 Nov 2026 (Europe/London, GMT).');
  });

  it.each([
    ['2026-12-01', 'EST', 'GMT-5', '22:00'],
    ['2026-07-01', 'EDT', 'GMT-4', '21:00'],
  ])('New York organizer, Hong Kong venue (%s)', (date, _name, label, shown) => {
    show({ tz: 'America/New_York', venueTz: 'Asia/Hong_Kong', date, start: 9 * 60 });
    expect(line()).toHaveTextContent(
      `You entered 09:00 (America/New_York, ${label}). Attendees will see ${shown} (Asia/Hong_Kong, GMT+8).`,
    );
  });

  const HELPER = 'Enter times in your own timezone. Attendees see the venue’s local time.';

  it('shows the abstract helper only while the exact line is absent (B6)', () => {
    show({ tz: 'Asia/Hong_Kong', venueTz: 'Europe/London', date: '2026-12-01', start: null });
    expect(screen.getByText(HELPER)).toBeInTheDocument();
    cleanup();
    show({ tz: 'Asia/Hong_Kong', venueTz: 'Europe/London', date: '2026-12-01', start: 9 * 60 });
    expect(screen.queryByText(HELPER)).toBeNull();
    expect(screen.getByTestId('venue-time-line')).toBeInTheDocument();
    cleanup();
    show({ tz: 'Asia/Hong_Kong', venueTz: 'Asia/Hong_Kong', date: '2026-12-01', start: 9 * 60 });
    expect(screen.getByText(HELPER)).toBeInTheDocument();
  });

  it('is absent when the zones agree', () => {
    show({ tz: 'Asia/Hong_Kong', venueTz: 'Asia/Hong_Kong', date: '2026-12-01', start: 9 * 60 });
    expect(screen.queryByTestId('venue-time-line')).toBeNull();
  });

  it('is absent when the zone names differ but the clock is the same', () => {
    show({ tz: 'Asia/Hong_Kong', venueTz: 'Asia/Shanghai', date: '2026-12-01', start: 9 * 60 });
    expect(screen.queryByTestId('venue-time-line')).toBeNull();
  });

  it('is absent with no venue, or with no start time yet', () => {
    show({ tz: 'Asia/Hong_Kong', venueTz: null, date: '2026-12-01', start: 9 * 60 });
    expect(screen.queryByTestId('venue-time-line')).toBeNull();
    cleanup();
    show({ tz: 'Asia/Hong_Kong', venueTz: 'Europe/London', date: '2026-12-01', start: null });
    expect(screen.queryByTestId('venue-time-line')).toBeNull();
    cleanup();
    show({ tz: 'Asia/Hong_Kong', venueTz: 'Europe/London', date: '', start: 9 * 60 });
    expect(screen.queryByTestId('venue-time-line')).toBeNull();
  });

  it('follows the fields: a new start time changes the line', () => {
    vi.stubEnv('TZ', 'Asia/Hong_Kong');
    const props = { onChange: () => {}, venueTz: 'Europe/London' };
    const { rerender } = render(<DateTimeSection {...props} value={{ date: '2026-12-01', startMinutes: 9 * 60, endMinutes: 10 * 60 }} />);
    expect(line()).toHaveTextContent('will see 01:00');
    rerender(<DateTimeSection {...props} value={{ date: '2026-12-01', startMinutes: 15 * 60, endMinutes: 16 * 60 }} />);
    expect(line()).toHaveTextContent('You entered 15:00');
    expect(line()).toHaveTextContent('will see 07:00');
  });
});

// Organiser walk finding 1: the end time's name used to end "pick a start time first if disabled", even when enabled.
describe('DateTimeSection end time name', () => {
  it('has no instruction in its name and gives the reason as a description while disabled', () => {
    show({ tz: 'Asia/Hong_Kong', venueTz: null, date: '2026-12-01', start: null });
    const end = screen.getByRole('button', { name: 'Event end time (required)' });
    expect(end).toBeDisabled();
    expect(end).toHaveAccessibleDescription('Pick a start time first.');
  });

  it('names the chosen end time once a start time is chosen', () => {
    show({ tz: 'Asia/Hong_Kong', venueTz: null, date: '2026-12-01', start: 9 * 60 });
    expect(screen.getByRole('button', { name: 'Event end time (required), 10:00 AM' })).toBeEnabled();
  });
});

// Organiser walk finding 7: the picker's first pickable day is the earlier of the browser's today and the venue's.
describe('DateTimeSection earliest day', () => {
  afterEach(() => vi.useRealTimers());
  const at = (iso: string) => { vi.useFakeTimers({ toFake: ['Date'] }); vi.setSystemTime(new Date(iso)); };

  it('is today at a venue in the same zone', () => {
    at('2026-12-09T04:00:00Z');
    show({ tz: 'Asia/Hong_Kong', venueTz: 'Asia/Hong_Kong', date: '2026-12-10', start: null });
    expect(screen.getByRole('button', { name: 'Tuesday 8 December 2026' })).toBeDisabled();
    expect(screen.getByRole('button', { name: 'Wednesday 9 December 2026' })).toBeEnabled();
  });

  it('is the venue\'s day when the venue is still a day behind', () => {
    at('2026-12-09T04:00:00Z');
    show({ tz: 'Asia/Hong_Kong', venueTz: 'America/Los_Angeles', date: '2026-12-10', start: null });
    expect(screen.getByRole('button', { name: 'Tuesday 8 December 2026' })).toBeEnabled();
    expect(screen.getByRole('button', { name: 'Monday 7 December 2026' })).toBeDisabled();
  });
});
