/**
 * @vitest-environment jsdom
 */
import { vi } from 'vitest';

const updateRegistrationContact = vi.hoisted(() => vi.fn());
const setRegistrationRole = vi.hoisted(() => vi.fn());
const removeRegistrationRole = vi.hoisted(() => vi.fn());
vi.mock('./actions', () => ({ updateRegistrationContact }));
vi.mock('../details/multiBodyActions', () => ({ setRegistrationRole, removeRegistrationRole }));

import { afterEach, beforeEach, describe, expect, it } from 'vitest';
import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import RegistrationsClient, { type RegistrationRow } from './RegistrationsClient';

const EVENT = '11111111-1111-4111-8111-111111111111';
const row = (over: Partial<RegistrationRow> & { id: string; full_name: string; email: string }): RegistrationRow => ({
  registration_code: 'ABC123',
  status: 'registered',
  registeredLabel: '1 Nov 2026, 09:00',
  checkInLabel: null,
  linked: false,
  ...over,
});
const ROWS = [
  row({ id: 'r1', full_name: 'Alex Wong', email: 'alex@example.invalid' }),
  row({ id: 'r2', full_name: 'Sam Ho', email: 'sam@example.invalid', status: 'attended', checkInLabel: '1 Nov 2026, 10:00' }),
  row({ id: 'r3', full_name: 'Lin Chan', email: 'lin@example.invalid', linked: true }),
];

function renderPage(over: Partial<React.ComponentProps<typeof RegistrationsClient>> = {}) {
  return render(
    <RegistrationsClient eventId={EVENT} rows={ROWS} initialRoles={{}} rolesUnavailable={false} canEdit canEditRoles {...over} />,
  );
}

beforeEach(() => {
  updateRegistrationContact.mockReset();
  setRegistrationRole.mockReset();
  removeRegistrationRole.mockReset();
  // jsdom has no scrollIntoView.
  Element.prototype.scrollIntoView = () => {};
});
afterEach(cleanup);

describe('Registrations list', () => {
  it('lists everyone with email, registered time and attended state, and offers no check-in action', () => {
    renderPage();
    expect(screen.getByText('alex@example.invalid')).toBeTruthy();
    expect(screen.getAllByText(/Registered 1 Nov 2026, 09:00/).length).toBe(3);
    expect(screen.getByText(/Attended 1 Nov 2026, 10:00/)).toBeTruthy();
    expect(screen.queryByText(/Check in/i)).toBeNull();
  });

  it('filters by status and by search, with counts on the filters', () => {
    renderPage();
    expect(screen.getByRole('button', { name: 'Attended (1)' })).toBeTruthy();
    fireEvent.click(screen.getByRole('button', { name: 'Attended (1)' }));
    expect(screen.queryByText('Alex Wong')).toBeNull();
    expect(screen.getByText('Sam Ho')).toBeTruthy();
    fireEvent.click(screen.getByRole('button', { name: 'All (3)' }));
    fireEvent.change(screen.getByLabelText('Search name or email'), { target: { value: 'LIN@' } });
    expect(screen.getByText('Lin Chan')).toBeTruthy();
    expect(screen.queryByText('Alex Wong')).toBeNull();
    fireEvent.change(screen.getByLabelText('Search name or email'), { target: { value: 'zzz' } });
    expect(screen.getByText('No registrations match “zzz”.')).toBeTruthy();
  });

  it('an empty filter or search says which one emptied the list (acceptance walk, dev m: bare "No matches.")', () => {
    renderPage();
    fireEvent.click(screen.getByRole('button', { name: 'Cancelled (0)' }));
    expect(screen.getByText('No registrations are cancelled.')).toBeTruthy();
    fireEvent.change(screen.getByLabelText('Search name or email'), { target: { value: 'Alex' } });
    expect(screen.getByText('No registrations are cancelled and match “Alex”.')).toBeTruthy();
    expect(screen.queryByText('No matches.')).toBeNull();
  });
});

describe('Edit dialog', () => {
  it('saves the corrected name and email, then shows them on the row', async () => {
    updateRegistrationContact.mockResolvedValue({ ok: true });
    renderPage();
    fireEvent.click(screen.getByRole('button', { name: 'Edit Alex Wong' }));
    const dialog = screen.getByRole('dialog');
    // Batch 3 row 3: the default note was deleted from the dialog.
    expect(within(dialog).queryByText(/check-in code stays the same/i)).toBeNull();
    fireEvent.change(within(dialog).getByLabelText('Email'), { target: { value: 'Alex.Wong@Example.invalid' } });
    fireEvent.click(within(dialog).getByRole('button', { name: 'Save changes' }));
    await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull());
    expect(updateRegistrationContact).toHaveBeenCalledWith({
      registrationId: 'r1',
      fullName: 'Alex Wong',
      email: 'Alex.Wong@Example.invalid',
    });
    expect(screen.getByText('alex.wong@example.invalid')).toBeTruthy();
  });

  it('locks the email of an account-linked registration and says why; the name stays editable', () => {
    renderPage();
    fireEvent.click(screen.getByRole('button', { name: 'Edit Lin Chan' }));
    const dialog = screen.getByRole('dialog');
    expect(within(dialog).queryByLabelText('Email')).toBeNull();
    expect(within(dialog).getByText('lin@example.invalid')).toBeTruthy();
    expect((within(dialog).getByLabelText('Full name') as HTMLInputElement).disabled).toBe(false);
    expect(within(dialog).getByText(/belongs to an Eventar account/)).toBeTruthy();
  });

  it('locks the email of an attended registration and says why; the name stays editable', () => {
    renderPage();
    fireEvent.click(screen.getByRole('button', { name: 'Edit Sam Ho' }));
    const dialog = screen.getByRole('dialog');
    // Pick 3B: a locked address is plain text that wraps, so all of it can be read.
    expect(within(dialog).queryByLabelText('Email')).toBeNull();
    expect(within(dialog).getByText('sam@example.invalid').className).toContain('[overflow-wrap:anywhere]');
    expect((within(dialog).getByLabelText('Full name') as HTMLInputElement).disabled).toBe(false);
    expect(within(dialog).getByText(/Email cannot change after check-in\./)).toBeTruthy();
    expect(within(dialog).queryByText(/belongs to an Eventar account/)).toBeNull();
  });

  it('leaves the email of a registered (not yet attended) row editable', () => {
    renderPage();
    fireEvent.click(screen.getByRole('button', { name: 'Edit Alex Wong' }));
    expect((within(screen.getByRole('dialog')).getByLabelText('Email') as HTMLInputElement).disabled).toBe(false);
  });

  it('shows the refusal in the dialog and keeps the old value on the row', async () => {
    updateRegistrationContact.mockResolvedValue({ error: 'Another registration for this event already uses that email.' });
    renderPage();
    fireEvent.click(screen.getByRole('button', { name: 'Edit Alex Wong' }));
    fireEvent.click(within(screen.getByRole('dialog')).getByRole('button', { name: 'Save changes' }));
    expect((await screen.findByRole('alert')).textContent).toMatch(/already uses that email/);
    expect(screen.getByRole('dialog')).toBeTruthy();
    expect(screen.getByText('alex@example.invalid')).toBeTruthy();
  });

  it('does not claim nothing was saved when the reply is lost', async () => {
    updateRegistrationContact.mockRejectedValue(new Error('network'));
    renderPage();
    fireEvent.click(screen.getByRole('button', { name: 'Edit Alex Wong' }));
    fireEvent.click(within(screen.getByRole('dialog')).getByRole('button', { name: 'Save changes' }));
    const alert = await screen.findByRole('alert');
    expect(alert.textContent).toMatch(/Reload this page/);
    expect(alert.textContent).not.toMatch(/not saved/i);
  });
});

describe('Roles', () => {
  it('sets a role through the action and marks the chip pressed', async () => {
    setRegistrationRole.mockResolvedValue({ ok: true, data: undefined });
    renderPage();
    const chip = screen.getByRole('button', { name: 'chair — Alex Wong' });
    fireEvent.click(chip);
    await waitFor(() => expect(chip.getAttribute('aria-pressed')).toBe('true'));
    expect(setRegistrationRole).toHaveBeenCalledWith({ registrationId: 'r1', eventId: EVENT, roleCode: 'chair' });
  });

  // User-lens M-1: a disabled button drops keyboard focus to <body>, and nothing announced the result.
  it('keeps focus on the chip while the call is in flight and announces the result', async () => {
    let done!: (v: { ok: true; data: undefined }) => void;
    setRegistrationRole.mockReturnValue(new Promise((r) => { done = r; }));
    renderPage();
    const chip = screen.getByRole('button', { name: 'chair — Alex Wong' });
    chip.focus();
    fireEvent.click(chip);
    expect(chip.getAttribute('aria-disabled')).toBe('true');
    expect(document.activeElement).toBe(chip);
    fireEvent.click(chip);
    expect(setRegistrationRole).toHaveBeenCalledTimes(1);
    done({ ok: true, data: undefined });
    await waitFor(() => expect(screen.getByRole('status').textContent).toBe('Alex Wong is now chair.'));
  });

  it('shows the error and leaves the chip off when the action refuses', async () => {
    setRegistrationRole.mockResolvedValue({ error: 'Not authorised.' });
    renderPage();
    const chip = screen.getByRole('button', { name: 'presenter — Alex Wong' });
    fireEvent.click(chip);
    expect((await screen.findByRole('alert')).textContent).toBe('Could not change Alex Wong’s role. Not authorised.');
    expect(chip.getAttribute('aria-pressed')).toBe('false');
  });

  it('locks the chips once the person has attended', () => {
    renderPage();
    const chip = screen.getByRole('button', { name: 'chair — Sam Ho (locked: already attended)' }) as HTMLButtonElement;
    expect(chip.disabled).toBe(true);
    // The reason is in the accessible name, not only in a title on a disabled button (review UX-04 m3).
    expect(screen.getByRole('button', { name: 'chair — Alex Wong' })).toHaveProperty('disabled', false);
  });
});

describe('Cancelled registrations', () => {
  it('lock their chips: a cancelled registration earns nothing, so a role would be meaningless', () => {
    renderPage({ rows: [row({ id: 'r9', full_name: 'Kim Lee', email: 'kim@example.invalid', status: 'cancelled' })] });
    expect((screen.getByRole('button', { name: 'presenter — Kim Lee (locked: cancelled)' }) as HTMLButtonElement).disabled).toBe(true);
  });
});

describe('Edit rights without role rights (not the creator of the event)', () => {
  it('keeps Edit but shows roles as text, with no toggles that would always fail', () => {
    renderPage({ canEditRoles: false, initialRoles: { r1: ['chair'] } });
    expect(screen.getByRole('button', { name: 'Edit Alex Wong' })).toBeTruthy();
    expect(screen.queryByRole('button', { name: /chair —/ })).toBeNull();
    expect(screen.getByText('chair')).toBeTruthy();
  });
});

describe('Read-only role', () => {
  it('sees the list and the roles as text, with no Edit button and no toggles', () => {
    renderPage({ canEdit: false, canEditRoles: false, initialRoles: { r1: ['chair'] } });
    expect(screen.getByText('Alex Wong')).toBeTruthy();
    expect(screen.getByText('chair')).toBeTruthy();
    expect(screen.queryByRole('button', { name: /^Edit / })).toBeNull();
    expect(screen.queryByRole('button', { name: /chair —/ })).toBeNull();
  });
});

// Ivan, 2026-11-29, records A: every row is one height; what no longer fits lives in the Edit window.
describe('Records A: the Edit window carries what the row drops', () => {
  const open = (name: string) => {
    fireEvent.click(screen.getByRole('button', { name }));
    return within(screen.getByRole('dialog'));
  };

  it('keeps the lock reason out of the row', () => {
    renderPage();
    expect(screen.queryByText(/Roles locked/)).toBeNull();
  });

  it('shows the dates, the roles and the lock reason', () => {
    renderPage();
    const dialog = open('Edit Sam Ho');
    expect(dialog.getByText('Registered 1 Nov 2026, 09:00 · Attended 1 Nov 2026, 10:00')).toBeTruthy();
    expect(dialog.getByText('Roles locked: credit already posted')).toBeTruthy();
    expect((dialog.getByRole('button', { name: 'chair — Sam Ho (locked: already attended)' }) as HTMLButtonElement).disabled).toBe(true);
  });

  it('sets a role from the window and says it saves at once', async () => {
    setRegistrationRole.mockResolvedValue({ ok: true, data: undefined });
    renderPage();
    const dialog = open('Edit Alex Wong');
    expect(dialog.getByText('A role change saves at once.')).toBeTruthy();
    const chip = dialog.getByRole('button', { name: 'chair — Alex Wong' });
    fireEvent.click(chip);
    await waitFor(() => expect(chip.getAttribute('aria-pressed')).toBe('true'));
    expect(setRegistrationRole).toHaveBeenCalledWith({ registrationId: 'r1', eventId: EVENT, roleCode: 'chair' });
  });

  it('shows a refused role change inside the window', async () => {
    setRegistrationRole.mockResolvedValue({ error: 'Not authorised.' });
    renderPage();
    const dialog = open('Edit Alex Wong');
    fireEvent.click(dialog.getByRole('button', { name: 'presenter — Alex Wong' }));
    expect((await dialog.findByRole('alert')).textContent).toBe('Could not change Alex Wong’s role. Not authorised.');
    expect(screen.getAllByRole('alert').length).toBe(1);
  });

  it('gives a read-only account a View window with the dates and roles, and nothing to save', () => {
    renderPage({ canEdit: false, canEditRoles: false, initialRoles: { r1: ['chair'] } });
    const dialog = open('View Alex Wong');
    expect(dialog.getByText('Registered 1 Nov 2026, 09:00')).toBeTruthy();
    expect(dialog.getByText('chair')).toBeTruthy();
    expect(dialog.queryByRole('button', { name: 'Save changes' })).toBeNull();
    expect((dialog.getByLabelText('Full name') as HTMLInputElement).disabled).toBe(true);
    expect(dialog.queryByLabelText('Email')).toBeNull();
    expect(dialog.getByText('alex@example.invalid')).toBeTruthy();
  });
});

// Ivan, 2026-11-29, review picks 1A, 2A, 5A, 6A and 7.
describe('Edit window review picks', () => {
  const open = (name: string) => {
    fireEvent.click(screen.getByRole('button', { name }));
    return within(screen.getByRole('dialog'));
  };

  it('greys a role chip while its save is running', () => {
    setRegistrationRole.mockReturnValue(new Promise(() => {}));
    renderPage();
    const chip = open('Edit Alex Wong').getByRole('button', { name: 'chair — Alex Wong' });
    fireEvent.click(chip);
    expect(chip.getAttribute('aria-disabled')).toBe('true');
    expect(chip.classList.contains('aria-disabled:text-disabled-ink')).toBe(true);
  });

  it('marks a role that is on with a check icon that is not read aloud', () => {
    renderPage({ initialRoles: { r1: ['chair'] } });
    const dialog = open('Edit Alex Wong');
    const on = dialog.getByRole('button', { name: 'chair — Alex Wong' });
    expect(on.querySelector('[aria-hidden="true"]')?.getAttribute('data-icon')).toBe('check');
    expect(dialog.getByRole('button', { name: 'presenter — Alex Wong' }).querySelector('[aria-hidden="true"]')).toBeNull();
  });

  it('hides the Roles group when roles could not be loaded', () => {
    renderPage({ rolesUnavailable: true });
    // Review pick 7A, 2026-11-30: the rows showed every role as off, and a press wrote.
    expect(screen.queryByRole('button', { name: /^(chair|presenter) — /i })).toBeNull();
    const dialog = open('Edit Alex Wong');
    expect(dialog.queryByRole('group', { name: 'Roles' })).toBeNull();
    expect(dialog.queryByText('A role change saves at once.')).toBeNull();
  });

  // Ivan, 2026-11-30, pick 1B: shown at once with the person's name, and kept after the window closes.
  it('keeps a role error on the page after the window closes', async () => {
    setRegistrationRole.mockResolvedValue({ error: 'Not authorised.' });
    renderPage();
    const dialog = open('Edit Alex Wong');
    fireEvent.click(dialog.getByRole('button', { name: 'chair — Alex Wong' }));
    await dialog.findByRole('alert');
    fireEvent.click(dialog.getByRole('button', { name: 'Cancel' }));
    expect(screen.getByRole('alert').textContent).toBe('Could not change Alex Wong’s role. Not authorised.');
  });

  it('keeps a role error on the page after the window saves', async () => {
    setRegistrationRole.mockResolvedValue({ error: 'Not authorised.' });
    updateRegistrationContact.mockResolvedValue({ ok: true });
    renderPage();
    const dialog = open('Edit Alex Wong');
    fireEvent.click(dialog.getByRole('button', { name: 'chair — Alex Wong' }));
    await dialog.findByRole('alert');
    fireEvent.click(dialog.getByRole('button', { name: 'Save changes' }));
    await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull());
    expect(screen.getByRole('alert').textContent).toBe('Could not change Alex Wong’s role. Not authorised.');
  });

  it('names the person when a late role error lands in another person’s window', async () => {
    let finish: (v: { error: string }) => void = () => {};
    setRegistrationRole.mockReturnValue(new Promise((resolve) => { finish = resolve; }));
    renderPage();
    const first = open('Edit Alex Wong');
    fireEvent.click(first.getByRole('button', { name: 'chair — Alex Wong' }));
    fireEvent.click(first.getByRole('button', { name: 'Cancel' }));
    const other = open('Edit Lin Chan');
    finish({ error: 'Not authorised.' });
    expect((await other.findByRole('alert')).textContent).toBe('Could not change Alex Wong’s role. Not authorised.');
    fireEvent.click(other.getByRole('button', { name: 'Cancel' }));
    expect(screen.getByRole('alert').textContent).toBe('Could not change Alex Wong’s role. Not authorised.');
  });

  it('names the person once when the reply is lost', async () => {
    setRegistrationRole.mockRejectedValue(new Error('network'));
    renderPage();
    fireEvent.click(screen.getByRole('button', { name: 'chair — Alex Wong' }));
    expect((await screen.findByRole('alert')).textContent).toBe('Could not change Alex Wong’s role. Please try again.');
  });

  // Ivan, 2026-11-30, pick 3B: saving shows a spinner, so it no longer looks like a locked chip.
  it('shows a spinner only on the role that is saving, in the tick’s place, still under reduced motion', async () => {
    let finish: (v: { ok: true; data: undefined }) => void = () => {};
    removeRegistrationRole.mockReturnValue(new Promise((resolve) => { finish = resolve; }));
    renderPage({ initialRoles: { r1: ['chair'] } });
    const dialog = open('Edit Alex Wong');
    const chair = dialog.getByRole('button', { name: 'chair — Alex Wong' });
    fireEvent.click(chair);
    const icons = chair.querySelectorAll('[aria-hidden="true"]');
    expect([...icons].map((i) => i.getAttribute('data-icon'))).toEqual(['progress_activity']);
    for (const c of ['animate-spin', 'motion-reduce:animate-none']) expect(icons[0].classList.contains(c)).toBe(true);
    expect(dialog.getByRole('button', { name: 'presenter — Alex Wong' }).querySelector('[aria-hidden="true"]')).toBeNull();
    finish({ ok: true, data: undefined });
    await waitFor(() => expect(chair.querySelector('[aria-hidden="true"]')).toBeNull());
  });

  it('still shows a role error that arrives after the window closed', async () => {
    let finish: (v: { error: string }) => void = () => {};
    setRegistrationRole.mockReturnValue(new Promise((resolve) => { finish = resolve; }));
    renderPage();
    const dialog = open('Edit Alex Wong');
    fireEvent.click(dialog.getByRole('button', { name: 'chair — Alex Wong' }));
    fireEvent.click(dialog.getByRole('button', { name: 'Cancel' }));
    finish({ error: 'Not authorised.' });
    expect((await screen.findByRole('alert')).textContent).toBe('Could not change Alex Wong’s role. Not authorised.');
  });

  it('speaks a role notice from one place only, and not again after closing', async () => {
    setRegistrationRole.mockResolvedValue({ ok: true, data: undefined });
    renderPage();
    const dialog = open('Edit Alex Wong');
    fireEvent.click(dialog.getByRole('button', { name: 'chair — Alex Wong' }));
    await dialog.findByText('Alex Wong is now chair.');
    expect(screen.getAllByText('Alex Wong is now chair.').length).toBe(1);
    fireEvent.click(dialog.getByRole('button', { name: 'Cancel' }));
    expect(screen.queryByText('Alex Wong is now chair.')).toBeNull();
  });
});

// Ivan, 2026-11-30, review picks 1A and 2A.
describe('Role errors', () => {
  const alex = 'Could not change Alex Wong’s role. Not authorised.';
  const lin = 'Could not change Lin Chan’s role. Not authorised.';
  const chip = (name: string) => screen.getByRole('button', { name });
  const texts = () => screen.queryAllByRole('alert').map((a) => a.textContent);

  it('keeps one message per failed role, until that role is tried again', async () => {
    setRegistrationRole.mockResolvedValue({ error: 'Not authorised.' });
    renderPage();
    fireEvent.click(chip('chair — Alex Wong'));
    await waitFor(() => expect(texts()).toEqual([alex]));
    fireEvent.click(chip('chair — Lin Chan'));
    await waitFor(() => expect(texts()).toEqual([alex, lin]));
    // Another role, and opening and closing a window, keep both.
    setRegistrationRole.mockResolvedValue({ ok: true, data: undefined });
    fireEvent.click(chip('presenter — Alex Wong'));
    await waitFor(() => expect(chip('presenter — Alex Wong').getAttribute('aria-pressed')).toBe('true'));
    expect(texts()).toEqual([alex, lin]);
    fireEvent.click(screen.getByRole('button', { name: 'Edit Lin Chan' }));
    expect(texts()).toEqual([lin]);
    fireEvent.click(within(screen.getByRole('dialog')).getByRole('button', { name: 'Cancel' }));
    expect(texts()).toEqual([alex, lin]);
    // Trying a role again clears its own message at once, and only that one.
    fireEvent.click(chip('chair — Alex Wong'));
    expect(texts()).toEqual([lin]);
    await waitFor(() => expect(chip('chair — Alex Wong').getAttribute('aria-pressed')).toBe('true'));
    expect(texts()).toEqual([lin]);
  });

  // Ivan, 2026-11-30, pick 2A on the follow-ups: the window is about one person, but late news still reaches it.
  it('shows this person’s messages and new ones in the window, not other people’s old ones', async () => {
    setRegistrationRole.mockResolvedValue({ error: 'Not authorised.' });
    renderPage();
    fireEvent.click(chip('chair — Alex Wong'));
    await waitFor(() => expect(texts()).toEqual([alex]));
    // Still on its way when Sam’s window opens.
    let land: (v: { error: string }) => void = () => {};
    setRegistrationRole.mockReturnValue(new Promise((r) => (land = r)));
    fireEvent.click(chip('chair — Lin Chan'));
    fireEvent.click(screen.getByRole('button', { name: 'Edit Sam Ho' }));
    expect(texts()).toEqual([]);
    land({ error: 'Not authorised.' });
    await waitFor(() => expect(texts()).toEqual([lin]));
    fireEvent.click(within(screen.getByRole('dialog')).getByRole('button', { name: 'Cancel' }));
    expect(texts()).toEqual([alex, lin]);
    fireEvent.click(screen.getByRole('button', { name: 'Edit Alex Wong' }));
    expect(texts()).toEqual([alex]);
  });

  describe('a failure that lands late', () => {
    let at = { top: 0, bottom: 40 };
    const scrolled = vi.fn();
    beforeEach(() => {
      scrolled.mockReset();
      Element.prototype.scrollIntoView = function (this: Element, o?: boolean | ScrollIntoViewOptions) { scrolled(this.textContent, o); };
      vi.spyOn(Element.prototype, 'getBoundingClientRect').mockImplementation(() => at as DOMRect);
    });
    afterEach(() => {
      vi.restoreAllMocks();
      delete (Element.prototype as { scrollIntoView?: unknown }).scrollIntoView;
    });
    const fail = async () => {
      setRegistrationRole.mockResolvedValue({ error: 'Not authorised.' });
      fireEvent.click(chip('chair — Alex Wong'));
      await screen.findByRole('alert');
    };

    it.each([
      ['above the screen', { top: -100, bottom: -60 }],
      ['under the bottom menu', { top: window.innerHeight - 50, bottom: window.innerHeight - 10 }],
    ])('is scrolled into view when it is %s, every time it fails', async (_where, rect) => {
      at = rect;
      renderPage();
      await fail();
      expect(scrolled.mock.calls).toEqual([[alex, { block: 'center' }]]);
      await fail();
      await waitFor(() => expect(scrolled).toHaveBeenCalledTimes(2));
    });

    it('leaves the page alone when the message is on screen', async () => {
      at = { top: 100, bottom: 140 };
      renderPage();
      await fail();
      expect(scrolled).not.toHaveBeenCalled();
    });

    it('scrolls to it inside an open window, and moves nothing after that window closes', async () => {
      at = { top: -100, bottom: -60 };
      renderPage();
      fireEvent.click(screen.getByRole('button', { name: 'Edit Alex Wong' }));
      const dialog = within(screen.getByRole('dialog'));
      setRegistrationRole.mockResolvedValue({ error: 'Not authorised.' });
      fireEvent.click(dialog.getByRole('button', { name: 'chair — Alex Wong' }));
      await dialog.findByRole('alert');
      expect(scrolled.mock.calls).toEqual([[alex, { block: 'nearest' }]]);
      fireEvent.click(dialog.getByRole('button', { name: 'Cancel' }));
      expect(screen.getByRole('alert').textContent).toBe(alex);
      expect(scrolled).toHaveBeenCalledTimes(1);
    });
  });
});
