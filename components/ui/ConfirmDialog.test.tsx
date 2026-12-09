/** @vitest-environment jsdom */
import { afterEach, describe, expect, it, vi } from 'vitest';
import { act, cleanup, fireEvent, render, screen } from '@testing-library/react';
import { ConfirmDialog } from './ConfirmDialog';

afterEach(cleanup);

const baseProps = {
  open: true,
  title: 'Delete 3 events?',
  body: 'They move to the Deleted bucket.',
  confirmLabel: 'Delete 3 events',
  onConfirm: vi.fn(),
  onCancel: vi.fn(),
};

describe('ConfirmDialog', () => {
  it('renders nothing when closed', () => {
    const { queryByRole } = render(<ConfirmDialog {...baseProps} open={false} />);
    expect(queryByRole('dialog')).toBeNull();
  });

  it('renders an accessible modal with title, body, and actions', () => {
    const { getByRole, getByText } = render(<ConfirmDialog {...baseProps} />);
    expect(getByRole('dialog')).toHaveAccessibleName('Delete 3 events?');
    expect(getByText('Delete 3 events?')).toBeInTheDocument();
    expect(getByText('They move to the Deleted bucket.')).toBeInTheDocument();
    expect(getByRole('button', { name: 'Delete 3 events' })).toBeInTheDocument();
    expect(getByRole('button', { name: 'Cancel' })).toBeInTheDocument();
  });

  it('moves focus to the confirm action on open', async () => {
    const { getByRole } = render(<ConfirmDialog {...baseProps} />);
    await vi.waitFor(() => expect(getByRole('button', { name: 'Delete 3 events' })).toHaveFocus());
  });

  // Organiser walk finding 2 (Ivan's pick, 2026-12-09): one Enter on open must not delete or cancel.
  it('starts focus on Cancel in a danger dialog', async () => {
    const { getByRole } = render(<ConfirmDialog {...baseProps} tone="danger" />);
    await vi.waitFor(() => expect(getByRole('button', { name: 'Cancel' })).toHaveFocus());
  });

  it('starts focus on Cancel when the confirm cannot go ahead', async () => {
    const { getByRole } = render(<ConfirmDialog {...baseProps} confirmDisabled />);
    await vi.waitFor(() => expect(getByRole('button', { name: 'Cancel' })).toHaveFocus());
  });

  it('fires onConfirm / onCancel from the buttons', () => {
    const onConfirm = vi.fn();
    const onCancel = vi.fn();
    const { getByRole } = render(
      <ConfirmDialog {...baseProps} onConfirm={onConfirm} onCancel={onCancel} />,
    );
    fireEvent.click(getByRole('button', { name: 'Delete 3 events' }));
    expect(onConfirm).toHaveBeenCalledTimes(1);
    fireEvent.click(getByRole('button', { name: 'Cancel' }));
    expect(onCancel).toHaveBeenCalledTimes(1);
  });

  it('Escape cancels', () => {
    const onCancel = vi.fn();
    render(<ConfirmDialog {...baseProps} onCancel={onCancel} />);
    fireEvent.keyDown(document, { key: 'Escape' });
    expect(onCancel).toHaveBeenCalledTimes(1);
  });

  it('a backdrop click cancels', () => {
    const onCancel = vi.fn();
    render(<ConfirmDialog {...baseProps} onCancel={onCancel} />);
    const scrim = document.querySelector('[data-scrim]')!;
    fireEvent.pointerDown(scrim);
    fireEvent.click(scrim);
    expect(onCancel).toHaveBeenCalledTimes(1);
  });

  it('danger tone paints the confirm button with the error color', () => {
    const { getByRole } = render(<ConfirmDialog {...baseProps} tone="danger" />);
    expect(getByRole('button', { name: 'Delete 3 events' }).className).toContain('bg-error');
  });

  it('disables both actions while pending', () => {
    const { getByRole } = render(<ConfirmDialog {...baseProps} pending />);
    expect(getByRole('button', { name: 'Delete 3 events' })).toHaveAttribute('aria-busy', 'true');
    expect(getByRole('button', { name: 'Cancel' })).toBeDisabled();
  });

  it('describes the dialog with its body for screen readers', () => {
    const { getByRole } = render(<ConfirmDialog {...baseProps} />);
    const bodyId = getByRole('dialog').getAttribute('aria-describedby');
    expect(bodyId && document.getElementById(bodyId)?.textContent).toBe('They move to the Deleted bucket.');
  });

  it('backdropCancels={false} makes a backdrop click do nothing', () => {
    const onCancel = vi.fn();
    render(<ConfirmDialog {...baseProps} onCancel={onCancel} backdropCancels={false} />);
    const scrim = document.querySelector('[data-scrim]')!;
    fireEvent.pointerDown(scrim);
    fireEvent.click(scrim);
    expect(onCancel).not.toHaveBeenCalled();
  });

  it('labels the secondary action with cancelLabel', () => {
    const { getByRole } = render(<ConfirmDialog {...baseProps} cancelLabel="Undo (7)" />);
    expect(getByRole('button', { name: 'Undo (7)' })).toBeInTheDocument();
  });

  it('a re-render with new handlers does not pull focus back to the confirm action', async () => {
    const { getByRole, rerender } = render(<ConfirmDialog {...baseProps} cancelLabel="Undo (7)" />);
    await vi.waitFor(() => expect(getByRole('button', { name: 'Delete 3 events' })).toHaveFocus());
    getByRole('button', { name: 'Undo (7)' }).focus();
    rerender(<ConfirmDialog {...baseProps} cancelLabel="Undo (6)" onCancel={vi.fn()} />);
    expect(document.activeElement).toBe(getByRole('button', { name: 'Undo (6)' }));
  });

  // A1: the old dialog was a plain fixed div. These three fail on it.
  it('returns focus to the control that opened it', async () => {
    const ui = (open: boolean) => (
      <>
        <button type="button">Cancel 1 event…</button>
        <ConfirmDialog {...baseProps} open={open} />
      </>
    );
    const { rerender } = render(ui(false));
    const opener = screen.getByRole('button', { name: 'Cancel 1 event…' });
    opener.focus();
    rerender(ui(true));
    await vi.waitFor(() => expect(screen.getByRole('button', { name: 'Delete 3 events' })).toHaveFocus());
    rerender(ui(false));
    await vi.waitFor(() => expect(opener).toHaveFocus());
  });

  it('hides the page behind it from assistive technology while open', async () => {
    render(
      <>
        <main data-testid="page">Dashboard</main>
        <ConfirmDialog {...baseProps} />
      </>,
    );
    const page = screen.getByTestId('page');
    await vi.waitFor(() => expect(page.closest('[aria-hidden="true"], [inert]')).not.toBeNull());
  });

  it('locks page scroll while open and releases it on close', async () => {
    // base-ui locks <html>; jsdom leaves a stray body style behind, so the release is read on <html> (Chrome checked live).
    const locked = () => document.documentElement.style.overflowY === 'hidden';
    const { rerender } = render(<ConfirmDialog {...baseProps} />);
    await vi.waitFor(() => expect(locked()).toBe(true));
    await act(async () => rerender(<ConfirmDialog {...baseProps} open={false} />));
    await vi.waitFor(() => expect(locked()).toBe(false));
  });
  // Review of 52d425c (Ivan's pick A, 2026-12-09): base-ui keeps the popup mounted for the 200 ms close fade, and
  // callers clear their props on close, so the fading dialog showed a blank title and a blank button (live, Chrome).
  it('keeps the last content while the dialog fades out after the caller clears its props', () => {
    // jsdom has no getAnimations, so base-ui unmounts at once. A close animation that never ends holds the popup
    // mounted, as Chrome does for 200 ms.
    const proto = Element.prototype as { getAnimations?: () => Animation[] };
    const original = proto.getAnimations;
    proto.getAnimations = () => [{ finished: new Promise<Animation>(() => {}) } as unknown as Animation];
    try {
      const { rerender } = render(<ConfirmDialog {...baseProps} tone="danger" cancelLabel="Keep events" />);
      rerender(<ConfirmDialog {...baseProps} open={false} title="" body="" confirmLabel="" tone="primary" />);
      const dialog = screen.queryByRole('dialog', { hidden: true });
      expect(dialog).not.toBeNull();
      expect(dialog).toHaveTextContent('Delete 3 events?');
      expect(dialog).toHaveTextContent('They move to the Deleted bucket.');
      expect(screen.getByRole('button', { name: 'Keep events', hidden: true })).toBeInTheDocument();
      expect(screen.getByRole('button', { name: 'Delete 3 events', hidden: true })).toHaveClass('bg-error');
    } finally {
      if (original) proto.getAnimations = original;
      else delete proto.getAnimations;
    }
  });

  it('shows new content when it opens again', () => {
    const { rerender } = render(<ConfirmDialog {...baseProps} />);
    rerender(<ConfirmDialog {...baseProps} open={false} title="" />);
    rerender(<ConfirmDialog {...baseProps} title="Cancel 2 events?" />);
    expect(screen.getByRole('dialog')).toHaveAccessibleName('Cancel 2 events?');
  });
});
