/** @vitest-environment jsdom */
import { afterEach, describe, expect, it, vi } from 'vitest';
import { act, cleanup, fireEvent, render, screen, within } from '@testing-library/react';
import { AgendaView, type AgendaBlock } from './AgendaView';

afterEach(() => {
  cleanup();
  vi.useRealTimers();
});

const TZ = 'Asia/Hong_Kong';
const at = (d: string, hm: string) => `2026-12-${d}T${hm}:00+08:00`;
let n = 0;
const b = (d: string, s: string, e: string, kind: string, title: string, topics: unknown = []): AgendaBlock => ({
  id: `b${++n}`, kind, title, host: null, topics, start_time: at(d, s), end_time: at(d, e),
});

const BLOCKS: AgendaBlock[] = [
  b('10', '08:30', '09:00', 'break', 'Registration and coffee'),
  b('10', '09:00', '10:00', 'lecture', 'Troponin in kidney disease', [{ title: 'Part 1', speaker_name: 'Dr Cheung', speaker_credential: 'MBBS, PhD' }]),
  b('10', '10:00', '11:00', 'workshop', 'Ultrasound on the ward'),
  b('10', '10:00', '11:00', 'lecture', 'Anticoagulation in older adults'),
  { ...b('10', '11:00', '12:00', 'lecture', 'Lipids in 2026'), host: 'Dr Ho' },
  b('11', '09:00', '09:45', 'oral_abstract', 'Oral abstracts, session 1'),
  b('11', '09:45', '10:30', 'oral_abstract', 'Oral abstracts, session 2'),
];

// Mount, then let the mount effect read the clock.
function mount(blocks = BLOCKS, clock = at('01', '12:00')) {
  vi.useFakeTimers({ toFake: ['Date', 'setInterval', 'clearInterval'] });
  vi.setSystemTime(new Date(clock));
  const r = render(<AgendaView blocks={blocks} timeZone={TZ} />);
  act(() => {});
  return r;
}

describe('AgendaView', () => {
  it('shows one day without tabs, with venue-offset times', () => {
    const { container } = mount(BLOCKS.slice(0, 4));
    expect(screen.getByRole('heading', { level: 2, name: 'Agenda' })).toBeTruthy();
    expect(screen.queryByRole('tablist')).toBeNull();
    expect(screen.getByText('10 December 2026 (Thursday)')).toBeTruthy();
    expect(screen.getByText(/All times in Asia\/Hong_Kong/)).toBeTruthy();
    expect(container.querySelector('time[datetime="2026-12-10T09:00:00+08:00"]')).not.toBeNull();
  });

  it('switches day with the arrow keys', () => {
    mount();
    const tabs = screen.getAllByRole('tab');
    expect(tabs.map((t) => t.textContent)).toEqual(['Thu 10 Dec', 'Fri 11 Dec']);
    expect(tabs[0].getAttribute('aria-selected')).toBe('true');
    fireEvent.keyDown(tabs[0], { key: 'ArrowRight' });
    expect(screen.getAllByRole('tab')[1].getAttribute('aria-selected')).toBe('true');
    expect(screen.getByText('Oral abstracts, session 1')).toBeTruthy();
    expect(screen.queryByText('Troponin in kidney disease')).toBeNull();
  });

  it('filters by type as a radio group, always keeps breaks, and resets to All on a day switch', () => {
    mount();
    const group = screen.getByRole('radiogroup', { name: 'Session type' });
    const checked = () => within(screen.getByRole('radiogroup')).getAllByRole('radio').filter((r) => r.getAttribute('aria-checked') === 'true').map((r) => r.textContent);
    expect(within(group).getAllByRole('radio').map((x) => x.textContent)).toEqual(['All', 'Lecture', 'Workshop']);
    fireEvent.click(within(group).getByRole('radio', { name: 'Workshop' }));
    expect(checked()).toEqual(['Workshop']);
    expect(screen.getByText('Ultrasound on the ward')).toBeTruthy();
    expect(screen.getByText('Registration and coffee')).toBeTruthy();
    expect(screen.queryByText('Troponin in kidney disease')).toBeNull();
    // arrow keys move the choice and the focus
    fireEvent.keyDown(within(group).getByRole('radio', { name: 'Workshop' }), { key: 'ArrowLeft' });
    expect(checked()).toEqual(['Lecture']);
    expect(document.activeElement?.textContent).toBe('Lecture');
    expect(within(group).getAllByRole('radio').map((r) => r.tabIndex)).toEqual([-1, 0, -1]);
    // clicking the day already shown keeps the choice
    fireEvent.click(screen.getAllByRole('tab')[0]);
    expect(checked()).toEqual(['Lecture']);
    // to day 2 and back: the type does not carry over
    fireEvent.click(screen.getAllByRole('tab')[1]);
    expect(screen.getByText('Oral abstracts, session 2')).toBeTruthy();
    fireEvent.click(screen.getAllByRole('tab')[0]);
    expect(checked()).toEqual(['All']);
    expect(screen.getByText('Troponin in kidney disease')).toBeTruthy();
  });

  it('hides the filter on a day with fewer than four sessions', () => {
    mount(BLOCKS.slice(0, 4));
    expect(screen.queryByLabelText('Session type')).toBeNull();
  });

  it('labels the session lead "Host:"', () => {
    mount();
    expect(screen.getByText('Host:').parentElement?.textContent).toBe('Host: Dr Ho');
  });

  it('groups overlapping sessions into one parallel list', () => {
    const { container } = mount();
    const cluster = container.querySelector('[data-parallel="2"]');
    expect(cluster).not.toBeNull();
    expect(within(cluster as HTMLElement).getByText('2 sessions at the same time')).toBeTruthy();
    const list = within(cluster as HTMLElement).getByRole('list', { name: '2 parallel sessions' });
    expect(within(list).getAllByRole('heading', { level: 4 }).map((h) => h.textContent)).toEqual([
      'Ultrasound on the ward',
      'Anticoagulation in older adults',
    ]);
  });

  it('opens the live day and marks what runs now and what comes next', () => {
    mount(BLOCKS, at('11', '09:20'));
    expect(screen.getAllByRole('tab')[1].getAttribute('aria-selected')).toBe('true');
    expect(screen.getByText('Now:').parentElement?.textContent).toBe('Now: Oral abstracts, session 1');
    expect(screen.getByText(/Next, at/).parentElement?.textContent).toBe('Next, at 09:45: Oral abstracts, session 2');
    expect(screen.getAllByText('Now', { exact: true })).toHaveLength(1);
  });

  it('counts a break as Now; Next names the next session', () => {
    mount(BLOCKS, at('10', '08:40'));
    expect(screen.getByText('Now:').parentElement?.textContent).toBe('Now: Registration and coffee');
    expect(screen.getByText(/Next, at/).parentElement?.textContent).toBe('Next, at 09:00: Troponin in kidney disease');
    expect(screen.getAllByText('Now', { exact: true })).toHaveLength(1);
  });

  it('shows no Now/Next outside the event days', () => {
    mount();
    expect(screen.queryByText('Now:')).toBeNull();
    expect(screen.queryByText(/Next, at/)).toBeNull();
  });
});

describe('AgendaView labels', () => {
  it('builds day and zone labels from fixed names, with the offset of that day (London, October change)', () => {
    vi.useFakeTimers({ toFake: ['Date', 'setInterval', 'clearInterval'] });
    vi.setSystemTime(new Date('2026-01-01T00:00:00Z'));
    const lb = (id: string, start: string, end: string): AgendaBlock => ({ id, kind: 'lecture', title: id, host: null, topics: [], start_time: start, end_time: end });
    render(<AgendaView blocks={[lb('Saturday talk', '2026-10-24T09:00:00Z', '2026-10-24T10:00:00Z'), lb('Monday talk', '2026-10-26T09:00:00Z', '2026-10-26T10:00:00Z')]} timeZone="Europe/London" />);
    act(() => {});
    expect(screen.getAllByRole('tab').map((t) => t.textContent)).toEqual(['Sat 24 Oct', 'Mon 26 Oct']);
    expect(screen.getByText('24 October 2026 (Saturday)')).toBeTruthy();
    expect(screen.getByText('All times in Europe/London (GMT+1).')).toBeTruthy();
    fireEvent.click(screen.getAllByRole('tab')[1]);
    expect(screen.getByText('All times in Europe/London (GMT).')).toBeTruthy();
    expect(screen.getByText('10:00', { selector: 'time' }).getAttribute('datetime')).toBe('2026-10-26T10:00:00+00:00');
  });
});
