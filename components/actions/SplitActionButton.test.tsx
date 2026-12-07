/** @vitest-environment jsdom */
import { afterEach, describe, expect, it, vi } from 'vitest';
import { cleanup, fireEvent, render, screen } from '@testing-library/react';
import { SplitActionButton } from './SplitActionButton';

afterEach(cleanup);

const actions = [{ id: 'duplicate', label: 'Duplicate' }];

describe('SplitActionButton', () => {
  it('calls onAction("primary") from the primary segment', () => {
    const onAction = vi.fn();
    render(<SplitActionButton primaryLabel="Publish" actions={actions} onAction={onAction} />);
    fireEvent.click(screen.getByRole('button', { name: 'Publish' }));
    expect(onAction).toHaveBeenCalledWith('primary');
  });

  it('opens the menu from the caret and calls onAction with the chosen id', () => {
    const onAction = vi.fn();
    render(<SplitActionButton primaryLabel="Publish" actions={actions} onAction={onAction} />);
    fireEvent.click(screen.getByRole('button', { name: 'More actions' }));
    fireEvent.click(screen.getByRole('menuitem', { name: 'Duplicate' }));
    expect(onAction).toHaveBeenCalledWith('duplicate');
  });

  // A9 (Ivan's pick A, 2026-12-07): the desktop popup closed only by re-clicking the trigger. Both fail on it.
  it('Escape closes the menu and returns focus to the trigger', async () => {
    render(<SplitActionButton primaryLabel="Publish" actions={actions} onAction={vi.fn()} />);
    const trigger = screen.getByRole('button', { name: 'More actions' });
    fireEvent.click(trigger);
    fireEvent.keyDown(screen.getByRole('menu'), { key: 'Escape' });
    await vi.waitFor(() => expect(screen.queryByRole('menu')).toBeNull());
    expect(trigger).toHaveFocus();
  });

  it('a press outside closes the menu', async () => {
    render(<><SplitActionButton primaryLabel="Publish" actions={actions} onAction={vi.fn()} /><button type="button">outside</button></>);
    fireEvent.click(screen.getByRole('button', { name: 'More actions' }));
    expect(screen.getByRole('menu')).toBeInTheDocument();
    fireEvent.mouseDown(screen.getByRole('button', { name: 'outside', hidden: true }));
    fireEvent.pointerDown(screen.getByRole('button', { name: 'outside', hidden: true }));
    await vi.waitFor(() => expect(screen.queryByRole('menu')).toBeNull());
  });
});
