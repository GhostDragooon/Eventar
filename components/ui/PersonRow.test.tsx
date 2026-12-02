/** @vitest-environment jsdom */
import { afterEach, describe, expect, it, vi } from 'vitest';
import { cleanup, fireEvent, render, screen } from '@testing-library/react';
import { PersonRow } from './PersonRow';

afterEach(cleanup);

// Ivan, 2026-11-29, pick 4A: a cut name or email on a phone is shown in full when the row is tapped.
describe('PersonRow', () => {
  const setup = (until: 'sm' | 'lg' = 'lg') =>
    render(
      <table>
        <tbody>
          <PersonRow name="Alex Wong" email="alex@example.invalid" until={until}>
            <td>1</td>
          </PersonRow>
        </tbody>
      </table>,
    );

  it('shows the email cut until the row is tapped, then in full, then cut again', () => {
    setup();
    const email = screen.getByText('alex@example.invalid');
    const button = screen.getByRole('button', { name: 'Show Alex Wong in full' });
    expect(email.classList.contains('truncate')).toBe(true);
    expect(button.getAttribute('aria-expanded')).toBe('false');
    fireEvent.click(email);
    expect(email.classList.contains('truncate')).toBe(false);
    expect(email.className).toContain('[overflow-wrap:anywhere]');
    expect(button.getAttribute('aria-expanded')).toBe('true');
    fireEvent.click(email);
    expect(email.classList.contains('truncate')).toBe(true);
  });

  it('has one keyboard button, hidden from the breakpoint up, that never blocks selecting the text', () => {
    setup();
    const button = screen.getByRole('button', { name: 'Show Alex Wong in full' });
    for (const c of ['lg:hidden', 'pointer-events-none']) expect(button.classList.contains(c)).toBe(true);
    fireEvent.click(button);
    expect(button.getAttribute('aria-expanded')).toBe('true');
  });

  // Ivan, 2026-11-30, pick 4A: an arrow says the row opens, and copying text leaves it as it is.
  it('shows an arrow that turns over when the row opens, not read aloud and hidden from the breakpoint up', () => {
    setup();
    const arrow = document.querySelector('[data-icon="expand_more"]')!;
    expect(arrow.getAttribute('aria-hidden')).toBe('true');
    expect(arrow.classList.contains('lg:hidden')).toBe(true);
    // A copy from name to email must not carry the icon's word (review pick 3A).
    expect(arrow.classList.contains('select-none')).toBe(true);
    fireEvent.click(screen.getByRole('button'));
    expect(document.querySelector('[data-icon="expand_less"]')).not.toBeNull();
  });

  it('ignores a click that ends a text selection in the row, but not a selection elsewhere', () => {
    setup();
    const email = screen.getByText('alex@example.invalid');
    const button = screen.getByRole('button');
    const selection = vi.spyOn(window, 'getSelection');
    selection.mockReturnValue({ isCollapsed: false, anchorNode: email.firstChild } as unknown as Selection);
    fireEvent.click(email, { detail: 1 });
    expect(button.getAttribute('aria-expanded')).toBe('false');
    // Nor the name, nor the line that holds the arrow, where a drag ending on the arrow lands.
    for (const at of [screen.getByText('Alex Wong'), screen.getByText('Alex Wong').parentElement!]) {
      fireEvent.click(at, { detail: 1 });
      expect(button.getAttribute('aria-expanded')).toBe('false');
    }
    selection.mockReturnValue({ isCollapsed: false, anchorNode: document.body } as unknown as Selection);
    fireEvent.click(email, { detail: 1 });
    expect(button.getAttribute('aria-expanded')).toBe('true');
    // A plain click leaves a collapsed caret inside the row: that is not a selection.
    selection.mockReturnValue({ isCollapsed: true, anchorNode: email.firstChild } as unknown as Selection);
    fireEvent.click(email, { detail: 1 });
    expect(button.getAttribute('aria-expanded')).toBe('false');
    selection.mockRestore();
  });

  // Ivan, 2026-11-30, pick 1A on the follow-ups: a selection never stops the arrow itself.
  it('opens and closes from a mouse click on the arrow while text in the row is selected', () => {
    setup();
    const email = screen.getByText('alex@example.invalid');
    const button = screen.getByRole('button');
    const selection = vi.spyOn(window, 'getSelection').mockReturnValue({ isCollapsed: false, anchorNode: email.firstChild } as unknown as Selection);
    fireEvent.click(document.querySelector('[data-icon="expand_more"]')!, { detail: 1 });
    expect(button.getAttribute('aria-expanded')).toBe('true');
    fireEvent.click(document.querySelector('[data-icon="expand_less"]')!, { detail: 1 });
    expect(button.getAttribute('aria-expanded')).toBe('false');
    selection.mockRestore();
  });

  // Review pick 4A: Enter or Space on the row button opens it even while its text is selected.
  it('opens from the keyboard while text in the row is selected', () => {
    setup();
    const email = screen.getByText('alex@example.invalid');
    const button = screen.getByRole('button');
    const selection = vi.spyOn(window, 'getSelection').mockReturnValue({ isCollapsed: false, anchorNode: email.firstChild } as unknown as Selection);
    fireEvent.click(button, { detail: 0 });
    expect(button.getAttribute('aria-expanded')).toBe('true');
    selection.mockRestore();
  });

  // Team folds at the narrow breakpoint, Participants at the wide one.
  it.each(['sm', 'lg'] as const)('folds the email and hides the button from %s up', (until) => {
    setup(until);
    const email = screen.getByText('alex@example.invalid');
    expect(email.classList.contains(`${until}:hidden`)).toBe(true);
    expect(screen.getByRole('button').classList.contains(`${until}:hidden`)).toBe(true);
    expect(screen.getByText('Alex Wong').classList.contains(`max-${until}:truncate`)).toBe(true);
    expect(document.querySelector('[data-icon="expand_more"]')!.classList.contains(`${until}:hidden`)).toBe(true);
  });
});
