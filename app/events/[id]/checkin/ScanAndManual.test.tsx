/**
 * @vitest-environment jsdom
 */
import { afterEach, describe, expect, it, vi } from 'vitest';
import { cleanup, fireEvent, render, screen } from '@testing-library/react';
import { ScanAndManual } from './ScanAndManual';

// vitest has no globals:true, so RTL does not clean up on its own.
afterEach(cleanup);

const noop = vi.fn(async () => ({ error: 'unused' }));

describe('ScanAndManual (DB-02: the desk never invites a check-in the server will refuse)', () => {
  it('both entry buttons work and no note shows when check-in is open', () => {
    render(<ScanAndManual onScanClick={() => {}} onManualSubmit={noop} closedMessage={null} />);
    expect(screen.getByRole('button', { name: /scan badge/i })).toBeEnabled();
    expect(screen.getByRole('button', { name: /enter code/i })).toBeEnabled();
    // Always mounted so assistive tech announces the change; open, it is screen-reader-only.
    expect(screen.getByRole('status')).toHaveTextContent('Check-in is open.');
    expect(screen.getByRole('status')).toHaveClass('sr-only');
  });

  it('disables both buttons and says why when check-in is closed', () => {
    const reason = 'Check-in has not opened yet. It opens 60 minutes before the event starts.';
    render(<ScanAndManual onScanClick={() => {}} onManualSubmit={noop} closedMessage={reason} />);
    expect(screen.getByRole('button', { name: /scan badge/i })).toBeDisabled();
    expect(screen.getByRole('button', { name: /enter code/i })).toBeDisabled();
    expect(screen.getByRole('status')).toHaveTextContent(reason);
    expect(screen.getByRole('status')).not.toHaveClass('sr-only');
    // The reason is wired to the controls for assistive tech, not only drawn near them.
    expect(screen.getByRole('button', { name: /scan badge/i })).toHaveAttribute('aria-describedby', 'checkin-closed-note');
  });

  it('defaults to open when no reason is passed (existing callers)', () => {
    render(<ScanAndManual onScanClick={() => {}} onManualSubmit={noop} />);
    expect(screen.getByRole('button', { name: /scan badge/i })).toBeEnabled();
  });
});

// Ivan 2026-11-27 (option 2): Walk-in is the third door action. Same size, same row on the web, stacked on a phone.
describe('ScanAndManual: Walk-in is the third door action', () => {
  it('sits in one grid with the other two, three across from sm up', () => {
    const onClick = vi.fn();
    render(<ScanAndManual onScanClick={() => {}} onManualSubmit={noop} walkIn={{ onClick, disabled: false }} />);
    const walkIn = screen.getByRole('button', { name: 'Walk-in' });
    const grid = walkIn.parentElement!;
    expect(grid).toContainElement(screen.getByRole('button', { name: 'Scan badge' }));
    expect(grid).toContainElement(screen.getByRole('button', { name: 'Enter code' }));
    expect(grid).toHaveClass('grid-cols-1', 'sm:grid-cols-3');
    expect(walkIn.className).toBe(screen.getByRole('button', { name: 'Enter code' }).className);
    fireEvent.click(walkIn);
    expect(onClick).toHaveBeenCalledOnce();
  });

  it('follows the role only, not the time window (the walk-in dialog handles the window)', () => {
    render(
      <ScanAndManual onScanClick={() => {}} onManualSubmit={noop} closedMessage="Closed." walkIn={{ onClick: () => {}, disabled: false }} />,
    );
    expect(screen.getByRole('button', { name: 'Walk-in' })).toBeEnabled();
    expect(screen.getByRole('button', { name: 'Walk-in' })).not.toHaveAttribute('aria-describedby');
    cleanup();
    render(
      <ScanAndManual onScanClick={() => {}} onManualSubmit={noop} closedMessage="No role." walkIn={{ onClick: () => {}, disabled: true }} />,
    );
    expect(screen.getByRole('button', { name: 'Walk-in' })).toBeDisabled();
    expect(screen.getByRole('button', { name: 'Walk-in' })).toHaveAttribute('aria-describedby', 'checkin-closed-note');
  });

  it('keeps two across when there is no walk-in', () => {
    render(<ScanAndManual onScanClick={() => {}} onManualSubmit={noop} />);
    expect(screen.getByRole('button', { name: 'Scan badge' }).parentElement).toHaveClass('sm:grid-cols-2');
    expect(screen.queryByRole('button', { name: 'Walk-in' })).toBeNull();
  });
});

// Ivan 2026-11-26: new codes are 6 characters, so only the 6th character sends. A 4-character code from an older
// registration is still accepted, but needs the button (before this, every typed 6-character code was sent at 4).
describe('ScanAndManual: typing a code', () => {
  function open() {
    const send = vi.fn(async (_code: string) => ({ error: 'No registration found.' }));
    render(<ScanAndManual onScanClick={() => {}} onManualSubmit={send} />);
    fireEvent.click(screen.getByRole('button', { name: /enter code/i }));
    const input = screen.getByLabelText('Registration code');
    const type = (text: string) => {
      for (let i = 1; i <= text.length; i++) fireEvent.change(input, { target: { value: text.slice(0, i) } });
    };
    return { send, input, type, button: () => screen.getByRole('button', { name: 'Check in' }) };
  }

  it('sends nothing at 4 or 5 characters, then sends once at the 6th', () => {
    const { send, type } = open();
    type('adawn');
    expect(send).not.toHaveBeenCalled();
    type('adawng');
    expect(send).toHaveBeenCalledTimes(1);
    expect(send).toHaveBeenCalledWith('ADAWNG');
  });

  it('sends an older 4-character code only from the Check in button', () => {
    const { send, type, button } = open();
    type('ada');
    expect(button()).toBeDisabled();
    type('adaw');
    expect(screen.getByText('4 of 6 typed. Older 4-character code: press Check in.')).toBeTruthy();
    expect(send).not.toHaveBeenCalled();
    fireEvent.click(button());
    expect(send).toHaveBeenCalledWith('ADAW');
  });

  it('keeps Check in off at 5 characters', () => {
    const { type, button } = open();
    type('adawn');
    expect(button()).toBeDisabled();
  });

  it('counts the characters after an older WK- prefix', () => {
    const { send, type } = open();
    type('wk-adawn');
    expect(send).not.toHaveBeenCalled();
    type('wk-adawng');
    expect(send).toHaveBeenCalledTimes(1);
    expect(send).toHaveBeenCalledWith('WK-ADAWNG');
  });
});
