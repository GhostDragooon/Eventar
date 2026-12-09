/** @vitest-environment jsdom */
import { afterEach, describe, expect, it, vi } from 'vitest';
import { cleanup, fireEvent, render, screen } from '@testing-library/react';
import { DatePicker } from './DatePicker';

// A5 (Ivan's pick A, 2026-12-07): keep the calendar, give its grid one tab stop and arrow keys. Each test fails on
// the old picker, where all 42 days were tab stops and each read as "Wed Dec 02 2026".
afterEach(cleanup);

const dayButtons = () => screen.getAllByRole('button').filter((b) => /\d{4}$/.test(b.getAttribute('aria-label') ?? ''));

describe('DatePicker keyboard and labels', () => {
  it('the inline grid is one tab stop, on the selected day', () => {
    render(<DatePicker value="2026-12-02" onChange={() => {}} inline />);
    const stops = dayButtons().filter((b) => b.tabIndex === 0);
    expect(stops).toHaveLength(1);
    expect(stops[0]).toHaveAccessibleName('Wednesday 2 December 2026');
  });

  it('arrow keys and PageDown move focus between days', async () => {
    render(<DatePicker value="2026-12-02" onChange={() => {}} inline />);
    const start = screen.getByRole('button', { name: 'Wednesday 2 December 2026' });
    start.focus();
    fireEvent.keyDown(start, { key: 'ArrowRight' });
    await vi.waitFor(() => expect(screen.getByRole('button', { name: 'Thursday 3 December 2026' })).toHaveFocus());
    fireEvent.keyDown(document.activeElement!, { key: 'PageDown' });
    await vi.waitFor(() => expect(screen.getByRole('button', { name: 'Sunday 3 January 2027' })).toHaveFocus());
  });

  it('opening the popover focuses the selected day; picking returns focus to the trigger', async () => {
    const onChange = vi.fn();
    render(<DatePicker value="2026-12-02" onChange={onChange} ariaLabel="Event date" />);
    const trigger = screen.getByRole('button', { name: /^Event date/ });
    fireEvent.click(trigger);
    const day = screen.getByRole('button', { name: 'Wednesday 2 December 2026' });
    await vi.waitFor(() => expect(day).toHaveFocus());
    fireEvent.keyDown(day, { key: 'ArrowDown' });
    const next = await vi.waitFor(() => {
      const d = screen.getByRole('button', { name: 'Wednesday 9 December 2026' });
      expect(d).toHaveFocus();
      return d;
    });
    fireEvent.click(next);
    expect(onChange).toHaveBeenCalledWith('2026-12-09');
    expect(trigger).toHaveFocus();
  });

  it('Escape closes the popover and returns focus to the trigger', async () => {
    render(<DatePicker value="2026-12-02" onChange={() => {}} ariaLabel="Event date" />);
    const trigger = screen.getByRole('button', { name: /^Event date/ });
    fireEvent.click(trigger);
    await vi.waitFor(() => expect(screen.getByRole('button', { name: 'Wednesday 2 December 2026' })).toHaveFocus());
    fireEvent.keyDown(document, { key: 'Escape' });
    expect(trigger).toHaveFocus();
  });
  // Review of 52d425c (Ivan's pick, 2026-12-09): the stop day matched on the month only, so the same month one year
  // away had no stop at all (0 of 42, live on /events/new at December 2027).
  it('keeps one tab stop when the view is the same month one year later', () => {
    render(<DatePicker value="2026-12-02" onChange={() => {}} inline />);
    for (let i = 0; i < 12; i++) fireEvent.click(screen.getByRole('button', { name: 'Next month' }));
    const stops = dayButtons().filter((b) => b.tabIndex === 0);
    expect(stops).toHaveLength(1);
    expect(stops[0]).toHaveAccessibleName('Wednesday 1 December 2027');
  });

  it('moves the tab stop to a value set from outside the grid', async () => {
    const { rerender } = render(<DatePicker value="2026-12-02" onChange={() => {}} inline />);
    const start = screen.getByRole('button', { name: 'Wednesday 2 December 2026' });
    start.focus();
    fireEvent.keyDown(start, { key: 'ArrowRight' });
    await vi.waitFor(() => expect(screen.getByRole('button', { name: 'Thursday 3 December 2026' })).toHaveFocus());
    rerender(<DatePicker value="2026-12-20" onChange={() => {}} inline />);
    const stops = dayButtons().filter((b) => b.tabIndex === 0);
    expect(stops).toHaveLength(1);
    expect(stops[0]).toHaveAccessibleName('Sunday 20 December 2026');
  });
});

describe('DatePicker accessible name', () => {
  it('says the chosen date after the label', () => {
    render(<DatePicker value="2026-12-12" onChange={() => {}} ariaLabel="Registration opens — date" />);
    expect(screen.getByRole('button', { name: /^Registration opens — date, .*12 Dec 2026$/ })).toBeInTheDocument();
  });

  it('is the label alone while nothing is chosen', () => {
    render(<DatePicker value="" onChange={() => {}} ariaLabel="Registration opens — date" />);
    expect(screen.getByRole('button', { name: 'Registration opens — date' })).toBeInTheDocument();
  });
});

// Organiser walk finding 7 (Ivan's pick a, 2026-12-09): days before `min` cannot be picked.
describe('DatePicker min', () => {
  const day = (name: string) => screen.getByRole('button', { name });

  it('disables days before min and the way back to earlier months', () => {
    const onChange = vi.fn();
    render(<DatePicker value="2026-12-10" min="2026-12-09" onChange={onChange} inline />);
    expect(day('Tuesday 8 December 2026')).toBeDisabled();
    expect(day('Wednesday 9 December 2026')).toBeEnabled();
    expect(screen.getByRole('button', { name: 'Previous month' })).toBeDisabled();
    expect(screen.getByRole('button', { name: 'Next month' })).toBeEnabled();
    fireEvent.click(day('Tuesday 8 December 2026'));
    expect(onChange).not.toHaveBeenCalled();
  });

  it('arrow keys stop at min', async () => {
    render(<DatePicker value="2026-12-09" min="2026-12-09" onChange={() => {}} inline />);
    const start = day('Wednesday 9 December 2026');
    start.focus();
    fireEvent.keyDown(start, { key: 'ArrowLeft' });
    await new Promise((r) => requestAnimationFrame(() => r(null)));
    expect(day('Wednesday 9 December 2026')).toHaveFocus();
    expect(day('Wednesday 9 December 2026').tabIndex).toBe(0);
  });

  it('keeps one enabled tab stop when the view goes back to the month holding min', () => {
    render(<DatePicker value="2027-01-15" min="2026-12-09" onChange={() => {}} inline />);
    fireEvent.click(screen.getByRole('button', { name: 'Previous month' }));
    const stops = dayButtons().filter((b) => b.tabIndex === 0);
    expect(stops).toHaveLength(1);
    expect(stops[0]).toHaveAccessibleName('Wednesday 9 December 2026');
    expect(stops[0]).toBeEnabled();
  });

  it('leaves every day open without min', () => {
    render(<DatePicker value="2026-12-10" onChange={() => {}} inline />);
    expect(day('Tuesday 8 December 2026')).toBeEnabled();
    expect(screen.getByRole('button', { name: 'Previous month' })).toBeEnabled();
  });
});
