// @vitest-environment jsdom
import { afterEach, describe, expect, it, vi } from 'vitest';
import { cleanup, fireEvent, render, screen } from '@testing-library/react';
import { Button } from './button';

afterEach(cleanup);

describe('Button pending', () => {
  // A10 (Ivan's pick A, 2026-12-06): a busy button keeps its words, adds a spinner, stays focusable and says so.
  it('keeps the same words and shows a spinner while pending', () => {
    const { container } = render(<Button pending>Save draft</Button>);
    expect(screen.getByRole('button', { name: 'Save draft' })).toBeInTheDocument();
    expect(container.querySelector('svg.animate-spin')).not.toBeNull();
  });

  it('is announced as busy and disabled, but stays focusable', () => {
    render(<Button pending>Save draft</Button>);
    const btn = screen.getByRole('button', { name: 'Save draft' }) as HTMLButtonElement;
    expect(btn).toHaveAttribute('aria-busy', 'true');
    expect(btn).toHaveAttribute('aria-disabled', 'true');
    expect(btn.disabled).toBe(false);
    btn.focus();
    expect(btn).toHaveFocus();
  });

  it('ignores clicks while pending, and passes them through when idle', () => {
    const onClick = vi.fn();
    const { rerender } = render(<Button pending onClick={onClick}>Save</Button>);
    fireEvent.click(screen.getByRole('button', { name: 'Save' }));
    expect(onClick).not.toHaveBeenCalled();
    rerender(<Button onClick={onClick}>Save</Button>);
    fireEvent.click(screen.getByRole('button', { name: 'Save' }));
    expect(onClick).toHaveBeenCalledTimes(1);
  });

  it('shows no spinner and no busy state when idle', () => {
    const { container } = render(<Button>Save</Button>);
    expect(container.querySelector('svg')).toBeNull();
    expect(screen.getByRole('button')).not.toHaveAttribute('aria-busy');
  });
});
