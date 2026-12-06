/** @vitest-environment jsdom */
import { vi } from 'vitest';

vi.mock('./actions', () => ({
  createInviteLink: vi.fn(async () => ({ url: 'http://localhost/invite/test-token' })),
}));

import { afterEach, describe, expect, it } from 'vitest';
import { act, cleanup, fireEvent, render, screen } from '@testing-library/react';
import { TeamClient } from './TeamClient';

afterEach(() => {
  cleanup();
  vi.useRealTimers();
});

function setClipboard(writeText: (s: string) => Promise<void>) {
  Object.defineProperty(navigator, 'clipboard', { value: { writeText }, configurable: true });
}

async function generateLink() {
  render(<TeamClient members={[]} invites={[]} isAdmin />);
  fireEvent.click(screen.getByRole('button', { name: 'Generate invite link' }));
  return screen.findByRole('button', { name: 'Copy invite link' });
}

// A11 (Ivan's pick B, 2026-12-06): the Copy button confirms in its label for 2.5 s and a refused clipboard says so.
describe('TeamClient invite link Copy button', () => {
  it('copies the link, shows "Copied", announces it, then returns to "Copy"', async () => {
    const writeText = vi.fn(async () => {});
    setClipboard(writeText);
    const button = await generateLink();
    vi.useFakeTimers();
    await act(async () => { fireEvent.click(button); });
    expect(writeText).toHaveBeenCalledWith('http://localhost/invite/test-token');
    expect(button.textContent).toBe('Copied');
    expect(screen.getByRole('status').textContent).toBe('Link copied');
    expect(screen.queryByRole('alert')).toBeNull();
    await act(async () => { vi.advanceTimersByTime(2500); });
    expect(button.textContent).toBe('Copy');
    expect(screen.getByRole('status').textContent).toBe('');
  });

  it('says so when the clipboard refuses', async () => {
    setClipboard(async () => { throw new Error('denied'); });
    const button = await generateLink();
    await act(async () => { fireEvent.click(button); });
    expect(screen.getByRole('alert').textContent).toBe('Could not copy the link. Select it above and copy it.');
    expect(button.textContent).toBe('Copy');
  });
});
