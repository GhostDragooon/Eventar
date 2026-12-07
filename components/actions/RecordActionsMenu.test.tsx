/** @vitest-environment jsdom */
import { afterEach, describe, expect, it, vi } from 'vitest';
import { cleanup, fireEvent, render, screen } from '@testing-library/react';
import { RecordActionsMenu } from './RecordActionsMenu';

afterEach(cleanup);

const actions = [
  { id: 'edit', label: 'Edit', description: 'Change details', icon: 'edit' },
  { id: 'remove', label: 'Remove', description: 'Cannot be undone', icon: 'delete', destructive: true },
];

describe('RecordActionsMenu', () => {
  it('opens the menu and calls onAction, then closes', () => {
    const onAction = vi.fn();
    render(<RecordActionsMenu actions={actions} onAction={onAction} />);
    expect(screen.queryByRole('menu')).not.toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: 'Record actions' }));
    expect(screen.getByRole('menu')).toBeInTheDocument();

    fireEvent.click(screen.getByRole('menuitem', { name: /remove/i }));
    expect(onAction).toHaveBeenCalledWith('remove');
    expect(screen.queryByRole('menu')).not.toBeInTheDocument();
  });

  // A9 (Ivan's pick A, 2026-12-07): the desktop popup closed only by re-clicking the trigger. Both fail on it.
  it('Escape closes the menu and returns focus to the trigger', async () => {
    render(<RecordActionsMenu actions={actions} onAction={vi.fn()} />);
    const trigger = screen.getByRole('button', { name: 'Record actions' });
    fireEvent.click(trigger);
    fireEvent.keyDown(screen.getByRole('menu'), { key: 'Escape' });
    await vi.waitFor(() => expect(screen.queryByRole('menu')).toBeNull());
    expect(trigger).toHaveFocus();
  });

  it('a press outside closes the menu', async () => {
    render(<><RecordActionsMenu actions={actions} onAction={vi.fn()} /><button type="button">outside</button></>);
    fireEvent.click(screen.getByRole('button', { name: 'Record actions' }));
    expect(screen.getByRole('menu')).toBeInTheDocument();
    fireEvent.mouseDown(screen.getByRole('button', { name: 'outside', hidden: true }));
    fireEvent.pointerDown(screen.getByRole('button', { name: 'outside', hidden: true }));
    await vi.waitFor(() => expect(screen.queryByRole('menu')).toBeNull());
  });
});
