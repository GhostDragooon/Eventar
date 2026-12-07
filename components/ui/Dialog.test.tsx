/** @vitest-environment jsdom */
import { afterEach, describe, expect, it, vi } from 'vitest';
import { cleanup, fireEvent, render, screen } from '@testing-library/react';
import { Dialog } from './Dialog';

afterEach(cleanup);

describe('Dialog', () => {
  it('renders nothing when closed', () => {
    const { container } = render(
      <Dialog open={false} onOpenChange={() => undefined} title="Enter code" />,
    );
    expect(container).toBeEmptyDOMElement();
  });

  it('labels itself by its title', () => {
    render(<Dialog open onOpenChange={() => undefined} title="Enter code" />);
    expect(screen.getByRole('dialog')).toHaveAccessibleName('Enter code');
  });

  it('closes on Escape and on scrim click', () => {
    const onOpenChange = vi.fn();
    render(<Dialog open onOpenChange={onOpenChange} title="Enter code" />);
    fireEvent.keyDown(document, { key: 'Escape' });
    expect(onOpenChange).toHaveBeenCalledWith(false);

    onOpenChange.mockClear();
    // The scrim is deliberately not a named button — click it directly rather than by role.
    const scrim = document.querySelector('[data-scrim]')!;
    fireEvent.pointerDown(scrim);
    fireEvent.click(scrim);
    expect(onOpenChange).toHaveBeenCalledWith(false);
  });

  it('moves focus to the first field rather than the close button when one exists', async () => {
    render(
      <Dialog open onOpenChange={() => undefined} title="Enter code">
        <input aria-label="Code" />
      </Dialog>,
    );
    await vi.waitFor(() => expect(screen.getByLabelText('Code')).toHaveFocus());
  });

  it('falls back to the close button when the dialog has no field', async () => {
    render(<Dialog open onOpenChange={() => undefined} title="Scan badge" />);
    await vi.waitFor(() => expect(screen.getByRole('button', { name: /close scan badge/i })).toHaveFocus());
  });

  // A2: the hand-built dialog left the page behind readable and scrollable. Both fail on it. The Tab trap now
  // comes from base-ui's focus guards, which fireEvent cannot drive; it is measured in Chrome instead.
  it('hides the page behind it from assistive technology while open', async () => {
    render(
      <>
        <main data-testid="page">Check-in</main>
        <Dialog open onOpenChange={() => undefined} title="Enter code" />
      </>,
    );
    await vi.waitFor(() => expect(screen.getByTestId('page').closest('[aria-hidden="true"], [inert]')).not.toBeNull());
  });

  it('locks page scroll while open', async () => {
    render(<Dialog open onOpenChange={() => undefined} title="Enter code" />);
    await vi.waitFor(() => expect(document.documentElement.style.overflowY).toBe('hidden'));
  });

  it('describes itself with describedById when a caller passes one', () => {
    render(
      <Dialog open onOpenChange={() => undefined} title="Publish" describedById="publish-list">
        <ul id="publish-list"><li>Registration opens</li></ul>
      </Dialog>,
    );
    expect(screen.getByRole('dialog')).toHaveAttribute('aria-describedby', 'publish-list');
  });

  it('restores focus to the opener when it closes', async () => {
    const harness = (open: boolean) => (
      <>
        <button type="button" data-testid="opener">
          Open
        </button>
        <Dialog open={open} onOpenChange={() => undefined} title="Enter code" />
      </>
    );

    // Real sequence: the opener holds focus BEFORE the dialog opens — that is
    // what the dialog captures as the element to restore to.
    const { rerender } = render(harness(false));
    const opener = screen.getByTestId('opener');
    opener.focus();
    expect(opener).toHaveFocus();

    rerender(harness(true));
    await vi.waitFor(() => expect(opener).not.toHaveFocus());

    rerender(harness(false));
    await vi.waitFor(() => expect(opener).toHaveFocus());
  });

  // Callers pass inline callbacks, so the prop changes identity on every parent render (a pending flag, an
  // error message). That must not pull focus off the button being pressed (review UX-03 M1).
  it('keeps focus when the parent re-renders with a new callback', async () => {
    const ui = (cb: () => void) => (
      <Dialog open onOpenChange={cb} title="Publish" footer={<button type="button">Confirm</button>} />
    );
    const { rerender } = render(ui(() => undefined));
    await vi.waitFor(() => expect(screen.getByRole('button', { name: /close publish/i })).toHaveFocus());
    const confirm = screen.getByRole('button', { name: 'Confirm' });
    confirm.focus();

    rerender(ui(() => undefined));
    expect(confirm).toHaveFocus();
  });

  it('closes through the latest callback, not the one it had when it opened', () => {
    const first = vi.fn();
    const second = vi.fn();
    const { rerender } = render(<Dialog open onOpenChange={first} title="Enter code" />);
    rerender(<Dialog open onOpenChange={second} title="Enter code" />);
    fireEvent.keyDown(document, { key: 'Escape' });
    expect(second).toHaveBeenCalledWith(false);
    expect(first).not.toHaveBeenCalled();
  });
});
