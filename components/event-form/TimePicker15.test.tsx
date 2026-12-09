/** @vitest-environment jsdom */
import { afterEach, describe, expect, it, vi } from 'vitest';
import { cleanup, fireEvent, render, screen } from '@testing-library/react';
import { TimePicker15 } from './TimePicker15';

// A4 (Ivan's pick A, 2026-12-07): keep the 15-minute list, fix its keyboard. Each test fails on the old picker,
// where Enter opened the list but left focus on the trigger.
afterEach(cleanup);

function setup(value: number | null = 9 * 60) {
  const onChange = vi.fn();
  render(<TimePicker15 value={value} onChange={onChange} ariaLabel="Start time" />);
  const trigger = screen.getByRole('button', { name: /^Start time/ });
  return { onChange, trigger };
}

function openWithKeyboard(trigger: HTMLElement) {
  trigger.focus();
  fireEvent.keyDown(trigger, { key: 'Enter' });
}

describe('TimePicker15 keyboard', () => {
  it('Enter on the trigger moves focus into the list', async () => {
    const { trigger } = setup();
    openWithKeyboard(trigger);
    await vi.waitFor(() => expect(screen.getByRole('listbox')).toHaveFocus());
  });

  it('the active option follows the arrow keys through aria-activedescendant', async () => {
    const { trigger } = setup(9 * 60);
    openWithKeyboard(trigger);
    const list = await vi.waitFor(() => {
      const l = screen.getByRole('listbox');
      expect(l).toHaveFocus();
      return l;
    });
    fireEvent.keyDown(list, { key: 'ArrowDown' });
    const active = document.getElementById(list.getAttribute('aria-activedescendant')!);
    expect(active).toHaveTextContent('09:15 AM');
  });

  it('End jumps to the last slot, Enter commits it and focus returns to the trigger', async () => {
    const { trigger, onChange } = setup();
    openWithKeyboard(trigger);
    const list = await vi.waitFor(() => {
      const l = screen.getByRole('listbox');
      expect(l).toHaveFocus();
      return l;
    });
    fireEvent.keyDown(list, { key: 'End' });
    fireEvent.keyDown(list, { key: 'Enter' });
    expect(onChange).toHaveBeenCalledWith(23 * 60 + 45);
    expect(trigger).toHaveFocus();
  });

  it('Escape closes the list and returns focus to the trigger', async () => {
    const { trigger } = setup();
    openWithKeyboard(trigger);
    await vi.waitFor(() => expect(screen.getByRole('listbox')).toHaveFocus());
    fireEvent.keyDown(document, { key: 'Escape' });
    expect(screen.queryByRole('listbox')).toBeNull();
    expect(trigger).toHaveFocus();
  });
});

// Organiser walk finding 1 (Ivan's pick a, 2026-12-09): aria-label replaced the visible time, so a screen reader
// never heard the chosen value, and the end time kept "pick a start time first" after it became usable.
describe('TimePicker15 accessible name', () => {
  it('says the chosen time after the label', () => {
    setup(9 * 60);
    expect(screen.getByRole('button', { name: 'Start time, 09:00 AM' })).toBeInTheDocument();
  });

  it('is the label alone while nothing is chosen', () => {
    setup(null);
    expect(screen.getByRole('button', { name: 'Start time' })).toBeInTheDocument();
  });

  it('describes why a disabled picker is disabled, and only then', () => {
    const { rerender } = render(<TimePicker15 value={null} onChange={() => {}} ariaLabel="End time" disabled disabledReason="Pick a start time first." />);
    expect(screen.getByRole('button', { name: 'End time' })).toHaveAccessibleDescription('Pick a start time first.');
    rerender(<TimePicker15 value={null} onChange={() => {}} ariaLabel="End time" disabledReason="Pick a start time first." />);
    expect(screen.getByRole('button', { name: 'End time' })).not.toHaveAccessibleDescription();
  });
});
