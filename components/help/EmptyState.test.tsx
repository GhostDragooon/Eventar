/** @vitest-environment jsdom */
import { afterEach, describe, expect, it } from 'vitest';
import { cleanup, render, screen } from '@testing-library/react';
import { EmptyState } from './EmptyState';

afterEach(cleanup);

describe('EmptyState', () => {
  it('renders title, description, and an optional action', () => {
    render(<EmptyState title="No events yet" description="Create your first event." action={<button type="button">Create event</button>} />);
    expect(screen.getByRole('heading', { name: 'No events yet' })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Create event' })).toBeInTheDocument();
  });

  // Sweep B8 (2026-12-03): the public code-error pages have no other heading, so the card is their h1.
  it('is an h2 by default and an h1 when the page has no other heading', () => {
    const { rerender } = render(<EmptyState title="No events yet" description="Create your first event." />);
    expect(screen.getByRole('heading', { level: 2, name: 'No events yet' })).toBeInTheDocument();
    rerender(<EmptyState headingLevel="h1" title="No check-in code" description="Open your registration link." />);
    expect(screen.getByRole('heading', { level: 1, name: 'No check-in code' })).toBeInTheDocument();
    expect(screen.queryByRole('heading', { level: 2 })).toBeNull();
  });
});
