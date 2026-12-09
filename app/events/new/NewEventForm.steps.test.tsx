/** @vitest-environment jsdom */
import { vi } from 'vitest';

vi.mock('./actions', () => ({
  createEvent: vi.fn(async () => ({ error: 'unreachable from tests' })),
}));
const pushMock = vi.fn();
const { searchVenues } = vi.hoisted(() => ({ searchVenues: vi.fn() }));
vi.mock('next/navigation', () => ({
  useRouter: () => ({ refresh: vi.fn(), push: pushMock }),
}));
vi.mock('@/lib/nominatim', async (importOriginal) => ({
  ...(await importOriginal<typeof import('@/lib/nominatim')>()),
  searchVenues,
}));

import { afterEach, beforeEach, describe, expect, it } from 'vitest';
import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import NewEventForm, { type InitialBlock } from './NewEventForm';
import type { Venue } from '@/lib/venue';
import { dayLabel } from '@/components/event-form/DatePicker';

afterEach(cleanup);
// Walking the steps renders the whole form many times; under a full parallel run the 5 s default is too tight.
vi.setConfig({ testTimeout: 20_000 });

const venue: Venue = {
  venue_name: 'Rosewood Sand Hill',
  venue_address: '2825 Sand Hill Rd',
  city: 'Menlo Park',
  region: 'California',
  country: 'United States',
  latitude: 37.4123,
  longitude: -122.2007,
};

beforeEach(() => {
  pushMock.mockClear();
  searchVenues.mockReset().mockResolvedValue([venue]);
  Element.prototype.scrollIntoView = vi.fn();
});

const createBase = { mode: 'create' as const, cpdBodies: [], cpdBodiesUnavailable: false };
const okSubmit = () => vi.fn(async () => ({ ok: true as const }));

async function fillEssentials() {
  fireEvent.change(screen.getByPlaceholderText('e.g. Annual cardiology update'), { target: { value: 'Test event' } });
  fireEvent.change(screen.getByPlaceholderText(/search a venue/i), { target: { value: 'Rosewood' } });
  const option = await screen.findByRole('option', { name: /Rosewood Sand Hill/ });
  fireEvent.click(within(option).getByRole('button'));
  fireEvent.click(screen.getByRole('button', { name: dayLabel(new Date()) }));
  fireEvent.click(screen.getByRole('button', { name: 'Event start time (required)' }));
  fireEvent.click(screen.getByRole('option', { name: '09:00 AM' }));
  fireEvent.click(screen.getByRole('button', { name: /Event end time \(required\)/ }));
  fireEvent.click(screen.getByRole('option', { name: '10:00 AM' }));
}

const heading = (name: RegExp) => screen.queryByRole('heading', { name });
const button = (name: RegExp) => screen.queryByRole('button', { name });
const isPrimary = (b: HTMLElement | null) => /(^|\s)bg-primary(\s|$)/.test(b?.className ?? '');

describe('NewEventForm: create mode runs in three steps', () => {
  it('Continue keeps the "Open the saved event" link after a partly saved draft', async () => {
    const submit = vi.fn(async () => ({ error: 'The draft was saved, but the accreditation could not be.', eventId: 'abc-123' }));
    render(<NewEventForm {...createBase} submit={submit} />);
    await fillEssentials();
    fireEvent.click(screen.getByRole('button', { name: /save draft/i }));
    const link = await screen.findByRole('link', { name: /open the saved event/i });
    // Continue is disabled until the save settles.
    await waitFor(() => expect(screen.getByRole('button', { name: /^continue$/i })).not.toHaveAttribute('aria-disabled', 'true'));
    fireEvent.click(screen.getByRole('button', { name: /^continue$/i }));
    expect(heading(/Agenda/)).toBeInTheDocument();
    expect(screen.getByRole('link', { name: /open the saved event/i })).toBe(link);
  });

  it('opens on step 1 with the essentials, and Continue as the one primary button', () => {
    render(<NewEventForm {...createBase} submit={okSubmit()} />);
    const steps = screen.getByRole('list', { name: 'Event creation steps' });
    expect(within(steps).getByText('Event')).toBeInTheDocument();
    expect(within(steps).getByText('Programme')).toBeInTheDocument();
    expect(within(steps).getByText('Attendance & credit')).toBeInTheDocument();
    expect(heading(/^Essentials/)).toBeInTheDocument();
    expect(heading(/About the event/)).toBeInTheDocument();
    expect(heading(/Agenda/)).toBeNull();
    expect(heading(/Check-in/)).toBeNull();
    expect(isPrimary(button(/^continue$/i))).toBe(true);
    expect(isPrimary(button(/save draft/i))).toBe(false);
    expect(button(/publish event/i)).toBeNull();
  });

  it('keeps hero image, description, category, hosts and capacity on step 1', () => {
    render(<NewEventForm {...createBase} submit={okSubmit()} />);
    expect(button(/upload hero image/i)).toBeInTheDocument();
    expect(screen.getByPlaceholderText(/one paragraph about the event/i)).toBeVisible();
    expect(screen.getByRole('combobox', { name: /category/i })).toBeInTheDocument();
    expect(button(/add hosted by/i)).toBeInTheDocument();
    expect(screen.getByPlaceholderText('e.g. 50')).toBeInTheDocument();
  });

  it('Continue on an empty step 1 says what is missing, under Essentials, and stays put', () => {
    render(<NewEventForm {...createBase} submit={okSubmit()} />);
    fireEvent.click(button(/^continue$/i)!);
    const alert = screen.getByRole('alert');
    expect(alert).toHaveTextContent('Still needed to continue: event name, venue, date, start time, end time.');
    expect(alert.closest('section')?.querySelector('h2')?.textContent).toMatch(/Essentials/);
    expect(document.activeElement).toBe(alert);
    expect(heading(/Agenda/)).toBeNull();
  });

  it('Continue moves to step 2 (agenda only) once the essentials are filled, and Back returns', async () => {
    render(<NewEventForm {...createBase} submit={okSubmit()} />);
    await fillEssentials();
    fireEvent.click(button(/^continue$/i)!);
    expect(heading(/Agenda/)).toBeInTheDocument();
    expect(heading(/^Essentials/)).toBeNull();
    expect(heading(/Registration period/)).toBeNull();
    expect(isPrimary(button(/^continue$/i))).toBe(true);
    expect(button(/^cancel$/i)).toBeNull();
    fireEvent.click(button(/^back$/i)!);
    expect(heading(/^Essentials/)).toBeInTheDocument();
    expect(screen.getByDisplayValue('Test event')).toBeInTheDocument();
  });

  it('moves focus to the new step so a keyboard or screen-reader user lands on it', async () => {
    render(<NewEventForm {...createBase} submit={okSubmit()} />);
    await fillEssentials();
    fireEvent.click(button(/^continue$/i)!);
    expect(document.activeElement).toBe(screen.getByRole('group', { name: /programme/i }));
  });

  it('step 3 holds registration, check-in and CPD, and Publish event is the primary button', async () => {
    render(<NewEventForm {...createBase} submit={okSubmit()} />);
    await fillEssentials();
    fireEvent.click(button(/^continue$/i)!);
    fireEvent.click(button(/^continue$/i)!);
    expect(heading(/Registration period/)).toBeInTheDocument();
    expect(heading(/Check-in/)).toBeInTheDocument();
    expect(heading(/CPD accreditation/)).toBeInTheDocument();
    expect(button(/^continue$/i)).toBeNull();
    expect(isPrimary(button(/publish event/i))).toBe(true);
    expect(isPrimary(button(/save draft/i))).toBe(false);
  });

  it('with Publish hidden for the role, step 3 makes Save draft the primary button', async () => {
    render(<NewEventForm {...createBase} canPublish={false} submit={okSubmit()} />);
    await fillEssentials();
    fireEvent.click(button(/^continue$/i)!);
    fireEvent.click(button(/^continue$/i)!);
    expect(button(/publish event/i)).toBeNull();
    expect(isPrimary(button(/save draft/i))).toBe(true);
    expect(screen.getByText(/your role cannot publish events/i)).toBeInTheDocument();
  });

  it('keeps what was typed on step 1 while on later steps, and sends it from step 3', async () => {
    const submit = okSubmit();
    render(<NewEventForm {...createBase} submit={submit} />);
    await fillEssentials();
    fireEvent.click(button(/^continue$/i)!);
    fireEvent.click(button(/^continue$/i)!);
    fireEvent.click(button(/save draft/i)!);
    await waitFor(() => expect(submit).toHaveBeenCalledTimes(1));
    expect(submit).toHaveBeenCalledWith(expect.objectContaining({
      status: 'draft',
      event: expect.objectContaining({ title: 'Test event', venue_name: 'Rosewood Sand Hill' }),
    }));
  });

  it('Save draft on step 1 saves straight away, without visiting the other steps', async () => {
    const submit = okSubmit();
    render(<NewEventForm {...createBase} submit={submit} />);
    await fillEssentials();
    fireEvent.click(button(/save draft/i)!);
    await waitFor(() => expect(submit).toHaveBeenCalledTimes(1));
  });

  it('a problem on a later step opens that step when Save draft is pressed on step 1', async () => {
    const submit = okSubmit();
    render(
      <NewEventForm
        {...createBase}
        cpdBodies={[{ id: 'body-1', full_name: 'Example Council', short_name: 'EC' }]}
        submit={submit}
      />,
    );
    await fillEssentials();
    fireEvent.change(screen.getByLabelText(/accrediting body/i), { target: { value: 'body-1' } });
    fireEvent.click(button(/save draft/i)!);
    const alert = screen.getByRole('alert');
    expect(alert).toHaveTextContent(/enter the cpd hours/i);
    expect(heading(/CPD accreditation/)).toBeInTheDocument();
    expect(heading(/^Essentials/)).toBeNull();
    expect(heading(/Agenda/)).toBeNull();
    expect(submit).not.toHaveBeenCalled();
  });

  it('Continue does not stop on a problem that belongs to a later step', async () => {
    render(
      <NewEventForm
        {...createBase}
        cpdBodies={[{ id: 'body-1', full_name: 'Example Council', short_name: 'EC' }]}
        submit={okSubmit()}
      />,
    );
    await fillEssentials();
    fireEvent.change(screen.getByLabelText(/accrediting body/i), { target: { value: 'body-1' } });
    fireEvent.click(button(/^continue$/i)!);
    expect(screen.queryByRole('alert')).toBeNull();
    expect(heading(/Agenda/)).toBeInTheDocument();
  });

  it('Publish event on step 3 still opens the confirm first', async () => {
    const submit = okSubmit();
    render(<NewEventForm {...createBase} submit={submit} />);
    await fillEssentials();
    fireEvent.click(button(/^continue$/i)!);
    fireEvent.click(button(/^continue$/i)!);
    fireEvent.click(button(/publish event/i)!);
    expect(await screen.findByRole('dialog')).toBeInTheDocument();
    expect(submit).not.toHaveBeenCalled();
  });

  it('a completed step in the indicator is a button that goes back to it', async () => {
    render(<NewEventForm {...createBase} submit={okSubmit()} />);
    await fillEssentials();
    fireEvent.click(button(/^continue$/i)!);
    fireEvent.click(screen.getByRole('button', { name: /step 1/i }));
    expect(heading(/^Essentials/)).toBeInTheDocument();
  });

  it('Cancel is on step 1 only', async () => {
    render(<NewEventForm {...createBase} submit={okSubmit()} />);
    expect(button(/^cancel$/i)).toBeInTheDocument();
    await fillEssentials();
    fireEvent.click(button(/^continue$/i)!);
    expect(button(/^cancel$/i)).toBeNull();
  });
});

const initialEvent = {
  title: 'Internal Workshop',
  start_time: new Date('2026-06-15T09:00:00').toISOString(),
  end_time: new Date('2026-06-15T16:00:00').toISOString(),
  ...venue,
};
const blocks: InitialBlock[] = [];

describe('NewEventForm: edit mode shows the same three groups as free-jump sections', () => {
  const edit = () => render(
    <NewEventForm mode="edit" eventId="11111111-2222-4333-8444-555555555555" initialEvent={initialEvent} initialBlocks={blocks} submit={okSubmit()} />,
  );

  it('has three section buttons, no wizard indicator and no Continue', () => {
    edit();
    const nav = screen.getByRole('navigation', { name: 'Event sections' });
    expect(within(nav).getAllByRole('button').map((b) => b.textContent)).toEqual(['Event', 'Programme', 'Attendance & credit']);
    expect(screen.queryByRole('list', { name: 'Event creation steps' })).toBeNull();
    expect(button(/^continue$/i)).toBeNull();
  });

  it('jumps straight to any section, and Save changes stays the primary button on each', () => {
    edit();
    fireEvent.click(screen.getByRole('button', { name: 'Programme' }));
    expect(heading(/Agenda/)).toBeInTheDocument();
    expect(heading(/^Essentials/)).toBeNull();
    expect(isPrimary(button(/save changes/i))).toBe(true);
    fireEvent.click(screen.getByRole('button', { name: 'Attendance & credit' }));
    expect(heading(/Check-in/)).toBeInTheDocument();
    expect(heading(/CPD accreditation/)).toBeNull();
    expect(isPrimary(button(/save changes/i))).toBe(true);
  });

  it('Save changes on another section opens the Event section and marks a bad partner link', () => {
    render(
      <NewEventForm
        mode="edit"
        eventId="11111111-2222-4333-8444-555555555555"
        initialEvent={{ ...initialEvent, hosted_by: [{ name: 'Bad Host', url: 'partner.example' }] }}
        initialBlocks={blocks}
        submit={okSubmit()}
      />,
    );
    fireEvent.click(screen.getByRole('button', { name: 'Attendance & credit' }));
    fireEvent.click(screen.getByRole('button', { name: /save changes/i }));
    expect(heading(/^Essentials/)).toBeInTheDocument();
    expect(screen.getByRole('textbox', { name: 'Hosted by 1 URL' })).toHaveAttribute('aria-invalid', 'true');
  });

  it('marks the open section for assistive technology', () => {
    edit();
    expect(screen.getByRole('button', { name: 'Event' })).toHaveAttribute('aria-current', 'true');
    fireEvent.click(screen.getByRole('button', { name: 'Programme' }));
    expect(screen.getByRole('button', { name: 'Programme' })).toHaveAttribute('aria-current', 'true');
    expect(screen.getByRole('button', { name: 'Event' })).not.toHaveAttribute('aria-current');
  });
});
