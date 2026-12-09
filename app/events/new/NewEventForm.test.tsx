/** @vitest-environment jsdom */
import { vi } from 'vitest';

// NewEventForm imports `./actions` (createEvent) which pulls in 'server-only'
// — forbidden in jsdom builds. Mock the module to a no-op shape so the
// component imports cleanly. Tests drive the form via the parent's `submit`
// prop, not the action directly.
vi.mock('./actions', () => ({
  createEvent: vi.fn(async () => ({ error: 'unreachable from tests' })),
}));

// next/navigation: edit-mode uses router.refresh() on success, router.push()
// for Cancel navigation in both modes.
const refreshMock = vi.fn();
const pushMock = vi.fn();
const { searchVenues } = vi.hoisted(() => ({ searchVenues: vi.fn() }));
vi.mock('next/navigation', () => ({
  useRouter: () => ({ refresh: refreshMock, push: pushMock }),
}));
vi.mock('@/lib/nominatim', async (importOriginal) => ({
  ...(await importOriginal<typeof import('@/lib/nominatim')>()),
  searchVenues,
}));

import { afterEach, beforeEach, describe, expect, it } from 'vitest';
import { act, cleanup, fireEvent, render, renderHook, screen, waitFor, within } from '@testing-library/react';
import { resetDraftStatus, useDraftDirty, useDraftSaved } from '@/lib/draftDirty';
import NewEventForm, { type InitialBlock } from './NewEventForm';
import type { Venue } from '@/lib/venue';
import { dayLabel } from '@/components/event-form/DatePicker';

// Vitest config has `globals: false` — RTL cleanup is not auto.
afterEach(cleanup);

// Fixture chosen so the local-tz round-trip is stable: build the ISO the same
// way the form does (new Date(`${date}T${hh:mm}:00`).toISOString()) so the
// derived minutes echo back exactly regardless of the host timezone.
function buildIso(date: string, hhmm: string): string {
  return new Date(`${date}T${hhmm}:00`).toISOString();
}

const EVENT_DATE = '2026-06-15';

const initialVenue: Venue = {
  venue_name: 'Rosewood Sand Hill',
  venue_address: '2825 Sand Hill Rd',
  city: 'Menlo Park',
  region: 'California',
  country: 'United States',
  latitude: 37.4123,
  longitude: -122.2007,
};

const initialEvent = {
  title: 'Internal Workshop',
  topic: 'Engineering',
  description: 'A test event description.',
  max_attendees: 80,
  start_time: buildIso(EVENT_DATE, '09:00'),
  end_time:   buildIso(EVENT_DATE, '16:00'),
  ...initialVenue,
};

// InitialBlock uses raw ISO start/end + nullable notes — the form derives the
// browser-local HH:MM client-side so encode/decode share the same tz.
const initialBlocks: InitialBlock[] = [
  {
    id: 'b1',
    start_time: buildIso(EVENT_DATE, '09:00'),
    end_time:   buildIso(EVENT_DATE, '10:00'),
    kind: 'workshop',
    title: 'Opening session',
    host: 'Jane Doe',
    topics: [
      {
        title: 'Why test-first?',
        speaker_name: 'Jane Doe',
        speaker_credential: 'Sr. Engineer',
        speaker_affiliation: 'Acme Co',
      },
    ],
    notes: null,
  },
];

beforeEach(() => {
  refreshMock.mockClear();
  pushMock.mockClear();
  searchVenues.mockReset().mockResolvedValue([initialVenue]);
});

describe('NewEventForm — edit mode prefill', () => {
  it('renders the event title in the basics section (now linear, always visible)', () => {
    render(
      <NewEventForm
        mode="edit"
        eventId="11111111-2222-4333-8444-555555555555"
        initialEvent={initialEvent}
        initialBlocks={initialBlocks}
        submit={vi.fn(async () => ({ ok: true as const }))}
      />,
    );
    // Linear form: every section is always rendered, so the title input is
    // present without needing to expand anything.
    const titleInput = screen.getByDisplayValue('Internal Workshop');
    expect(titleInput).toBeInTheDocument();
    // Prefilled venue shows in the picked-venue card (no longer a summary
    // line — the venue card is always visible in the linear layout).
    expect(screen.getByText(/Menlo Park/)).toBeInTheDocument();
  });

  it('shows a single "Save changes" button in edit mode (no Draft/Publish split)', () => {
    render(
      <NewEventForm
        mode="edit"
        eventId="11111111-2222-4333-8444-555555555555"
        initialEvent={initialEvent}
        initialBlocks={initialBlocks}
        submit={vi.fn(async () => ({ ok: true as const }))}
      />,
    );
    // Single save button in edit mode — lifecycle is managed elsewhere
    // (publishEvent action remains on the page header).
    expect(screen.getByRole('button', { name: /save changes/i })).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /publish event/i })).toBeNull();
    expect(screen.queryByRole('button', { name: /save draft/i })).toBeNull();
  });

  it('calls submit with the unchanged round-tripped payload (no status key) when clicked without edits', async () => {
    type SubmitPayload = Parameters<NonNullable<React.ComponentProps<typeof NewEventForm>['submit']>>[0];
    const submit = vi.fn<(p: SubmitPayload) => Promise<{ ok: true }>>(async () => ({ ok: true }));
    render(
      <NewEventForm
        mode="edit"
        eventId="11111111-2222-4333-8444-555555555555"
        initialEvent={initialEvent}
        initialBlocks={initialBlocks}
        submit={submit}
      />,
    );

    fireEvent.click(screen.getByRole('button', { name: /save changes/i }));

    await waitFor(() => expect(submit).toHaveBeenCalledTimes(1));
    const payload = submit.mock.calls[0]![0];
    // Event-side round-trip: the form should re-emit the same ISO strings it
    // received (start/end/venue), since neither the date, the start/end
    // minutes, nor the venue/basics changed.
    expect(payload.event).toMatchObject({
      title: 'Internal Workshop',
      topic: 'Engineering',
      description: 'A test event description.',
      // Capacity is bound to a text Input (string), then passed through to
      // the action; the Zod schema coerces server-side. Matches the
      // create-flow behavior — no widening in D.3a.
      max_attendees: '80',
      start_time: initialEvent.start_time,
      end_time: initialEvent.end_time,
      venue_name: 'Rosewood Sand Hill',
      city: 'Menlo Park',
      country: 'United States',
      latitude: 37.4123,
      longitude: -122.2007,
    });
    // The form must NOT send `status` in edit mode (the update RPC keeps the
    // current value when status is absent; sending it would be a lifecycle
    // change the form doesn't manage).
    expect(payload).not.toHaveProperty('status');
    // Block-side round-trip: the single initial block re-emits the same ISO
    // times. Because both encode and decode run client-side (jsdom = UTC), a
    // server-side decode regression (Vercel's UTC clock applied to browser-
    // local encode) would shift these timestamps and fail this assertion.
    expect(payload.blocks).toHaveLength(1);
    expect(payload.blocks[0]).toMatchObject({
      kind: 'workshop',
      title: 'Opening session',
      host: 'Jane Doe',
      start_time: initialBlocks[0]!.start_time,
      end_time:   initialBlocks[0]!.end_time,
      display_order: 0,
    });
  });

  it('round-trips block notes through a no-edit Save (rule 12 — silent data loss guard)', async () => {
    // Regression: the edit-page SELECT used to omit `notes` and the prefill
    // defaulted every block to notes: ''. A no-edit Save then wrote '' over
    // every organiser-authored note via the form's full-replace payload.
    // The fix prefills BlockDraft.notes from the row; this test pins it.
    type SubmitPayload = Parameters<NonNullable<React.ComponentProps<typeof NewEventForm>['submit']>>[0];
    const submit = vi.fn<(p: SubmitPayload) => Promise<{ ok: true }>>(async () => ({ ok: true }));
    const blocksWithNotes: InitialBlock[] = [
      {
        ...initialBlocks[0]!,
        notes: 'Bring projector adapter',
      },
    ];
    render(
      <NewEventForm
        mode="edit"
        eventId="11111111-2222-4333-8444-555555555555"
        initialEvent={initialEvent}
        initialBlocks={blocksWithNotes}
        submit={submit}
      />,
    );

    fireEvent.click(screen.getByRole('button', { name: /save changes/i }));

    await waitFor(() => expect(submit).toHaveBeenCalledTimes(1));
    const payload = submit.mock.calls[0]![0];
    expect(payload.blocks).toHaveLength(1);
    expect(payload.blocks[0]).toMatchObject({
      notes: 'Bring projector adapter',
    });
  });

  it('calls router.refresh() after a successful submit (edit mode stays in place)', async () => {
    const submit = vi.fn(async () => ({ ok: true as const }));
    render(
      <NewEventForm
        mode="edit"
        eventId="11111111-2222-4333-8444-555555555555"
        initialEvent={initialEvent}
        initialBlocks={initialBlocks}
        submit={submit}
      />,
    );

    fireEvent.click(screen.getByRole('button', { name: /save changes/i }));

    await waitFor(() => expect(refreshMock).toHaveBeenCalledTimes(1));
  });

  it('shows a "Saved as draft" confirmation banner after a successful save', async () => {
    // Regression: without this, the user clicks Save and sees nothing — the
    // page refreshes to the same values with no signal the action landed.
    const submit = vi.fn(async () => ({ ok: true as const }));
    render(
      <NewEventForm
        mode="edit"
        eventId="11111111-2222-4333-8444-555555555555"
        initialEvent={initialEvent}
        initialBlocks={initialBlocks}
        submit={submit}
      />,
    );

    // Before save: no banner.
    expect(screen.queryByTestId('save-confirmation')).toBeNull();

    fireEvent.click(screen.getByRole('button', { name: /save changes/i }));

    await waitFor(() => expect(submit).toHaveBeenCalledTimes(1));
    const banner = await screen.findByTestId('save-confirmation');
    expect(banner).toHaveAttribute('role', 'status');
    expect(banner).toHaveAttribute('aria-live', 'polite');
    expect(banner.textContent).toMatch(/saved\.?/i);
  });

  it('does NOT show the save confirmation when the submit fails', async () => {
    const submit = vi.fn(async () => ({ error: 'rpc blew up' }));
    render(
      <NewEventForm
        mode="edit"
        eventId="11111111-2222-4333-8444-555555555555"
        initialEvent={initialEvent}
        initialBlocks={initialBlocks}
        submit={submit}
      />,
    );

    fireEvent.click(screen.getByRole('button', { name: /save changes/i }));

    await waitFor(() => expect(screen.getByText(/rpc blew up/)).toBeInTheDocument());
    expect(screen.queryByTestId('save-confirmation')).toBeNull();
  });

  it('clears the save confirmation on the next submit attempt', async () => {
    const submit = vi.fn(async () => ({ ok: true as const }));
    render(
      <NewEventForm
        mode="edit"
        eventId="11111111-2222-4333-8444-555555555555"
        initialEvent={initialEvent}
        initialBlocks={initialBlocks}
        submit={submit}
      />,
    );

    fireEvent.click(screen.getByRole('button', { name: /save changes/i }));
    await screen.findByTestId('save-confirmation');

    // Second click: confirmation should vanish at the start of the next
    // onSubmit (so the user sees the click registered).
    //
    // This is the fix for the long-tracked flake in this file. The previous
    // version used `await findByRole(...)` and a comment claiming it waited
    // for the button to re-enable — it does not. findByRole resolves as soon
    // as a MATCHING ELEMENT EXISTS, and the button exists the whole time; it
    // is merely `disabled={pending}` while the first useTransition settles.
    // So under load the second click landed on a disabled button, onSubmit
    // never ran, the confirmation never cleared, and the synchronous assert
    // below failed. Waiting on the ENABLED state is the real precondition,
    // and the clear is async, so it needs waitFor too.
    const button = screen.getByRole('button', { name: /save changes/i });
    // The pending state is aria-disabled, not the native `disabled` attribute: the Save
    // buttons use focusableWhenDisabled so keyboard focus survives a save (P2a, 2026-10-09).
    // toBeEnabled() only reads the native attribute, so it passed at once and the second
    // click landed on a button that was still pending. And the label cannot be the signal
    // either: it flips back to "Save changes" as soon as `intent` clears, before the
    // transition settles. Wait for aria-disabled to clear.
    await waitFor(() => expect(button).not.toHaveAttribute('aria-disabled', 'true'));
    fireEvent.click(button);
    await waitFor(() => expect(screen.queryByTestId('save-confirmation')).toBeNull());
  });

  it('surfaces the submit error and does not refresh on failure', async () => {
    const submit = vi.fn(async () => ({ error: 'rpc blew up' }));
    render(
      <NewEventForm
        mode="edit"
        eventId="11111111-2222-4333-8444-555555555555"
        initialEvent={initialEvent}
        initialBlocks={initialBlocks}
        submit={submit}
      />,
    );

    fireEvent.click(screen.getByRole('button', { name: /save changes/i }));

    await waitFor(() => expect(submit).toHaveBeenCalledTimes(1));
    await waitFor(() => expect(screen.getByText(/rpc blew up/)).toBeInTheDocument());
    expect(refreshMock).not.toHaveBeenCalled();
  });
});

describe('NewEventForm — create mode (regression: existing behavior preserved)', () => {
  it('renders the create-mode dual buttons + empty basics', () => {
    render(
      <NewEventForm
        mode="create"
        submit={vi.fn(async () => ({ ok: true as const }))}
        cpdBodies={[]}
        cpdBodiesUnavailable={false}
      />,
    );
    // The breadcrumb + page H1 ("New event"/"Create event") moved up to the
    // page-level header in app/events/new/page.tsx; this form no longer
    // renders them. Assert what the form DOES still own: the action buttons.
    expect(screen.getByRole('button', { name: /save draft/i })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /publish event/i })).toBeInTheDocument();
  });

  // Organiser walk finding 8 (Ivan's pick, 2026-12-09): "Open date" read as a command; its sibling says "Select time".
  it('the registration date fields say "Select date" until a date is picked', () => {
    render(<NewEventForm mode="create" submit={vi.fn(async () => ({ ok: true as const }))} cpdBodies={[]} cpdBodiesUnavailable={false} />);
    expect(screen.getByRole('button', { name: 'Registration opens — date' })).toHaveTextContent('Select date');
    expect(screen.getByRole('button', { name: 'Registration closes — date' })).toHaveTextContent('Select date');
  });
});

/* ====================================================================
 * D.3b — EE form restyle (linear, numbered sections + new action row)
 * ==================================================================== */

describe('NewEventForm — D.3b linear layout', () => {
  it('renders the five v4 sections in order with numbered headings', () => {
    render(
      <NewEventForm
        mode="edit"
        eventId="11111111-2222-4333-8444-555555555555"
        initialEvent={initialEvent}
        initialBlocks={initialBlocks}
        submit={vi.fn(async () => ({ ok: true as const }))}
      />,
    );
    const headings = screen.getAllByRole('heading', { level: 2 }).map(h => h.textContent ?? '');
    // Editor v4 (locked 2026-06-20): 1 Hero image · 2 Basics · 3 Date & venue
    // · 4 Agenda · 5 Registration period. 6 Check-in added 2026-08-03 — the
    // self-serve flag existed in the DB from the start but no surface wrote it.
    const numbered = headings.filter(t => /^\s*\d\s*·/.test(t));
    expect(numbered).toHaveLength(6);
    expect(numbered[0]).toMatch(/1\s*·\s*Hero\s*image/);
    expect(numbered[1]).toMatch(/2\s*·\s*Basics/);
    expect(numbered[2]).toMatch(/3\s*·\s*Date\s*&\s*venue/);
    expect(numbered[3]).toMatch(/4\s*·\s*Agenda/);
    expect(numbered[4]).toMatch(/5\s*·\s*Registration\s*period/);
    expect(numbered[5]).toMatch(/6\s*·\s*Check-in/);
  });

  it('marks the Agenda section as optional in the heading', () => {
    render(
      <NewEventForm
        mode="edit"
        eventId="11111111-2222-4333-8444-555555555555"
        initialEvent={initialEvent}
        initialBlocks={initialBlocks}
        submit={vi.fn(async () => ({ ok: true as const }))}
      />,
    );
    const agendaHeading = screen.getAllByRole('heading', { level: 2 })
      .find(h => /agenda/i.test(h.textContent ?? ''));
    expect(agendaHeading?.textContent ?? '').toMatch(/optional/i);
  });

  it('shows Max attendees inside the Date & venue section (v4 right column)', () => {
    render(
      <NewEventForm
        mode="edit"
        eventId="11111111-2222-4333-8444-555555555555"
        initialEvent={initialEvent}
        initialBlocks={initialBlocks}
        submit={vi.fn(async () => ({ ok: true as const }))}
      />,
    );
    // v4: capacity moved into Date & venue's right column. Find that section
    // by heading and assert the prefilled "80" input lives inside it.
    const dvHeading = screen.getAllByRole('heading', { level: 2 })
      .find(h => /date\s*&\s*venue/i.test(h.textContent ?? ''));
    expect(dvHeading).toBeDefined();
    const section = dvHeading!.closest('section');
    expect(section).not.toBeNull();
    const capacityInput = within(section!).getByDisplayValue('80');
    expect(capacityInput).toBeInTheDocument();

    // Conversely, the Basics section heading should NOT contain a numeric
    // input with the capacity value any more.
    const basicsHeading = screen.getAllByRole('heading', { level: 2 })
      .find(h => /basics/i.test(h.textContent ?? ''));
    const basicsSection = basicsHeading!.closest('section');
    expect(within(basicsSection!).queryByDisplayValue('80')).toBeNull();
  });

  it('renders the timezone hint once a venue is picked (edit mode prefilled venue)', () => {
    render(
      <NewEventForm
        mode="edit"
        eventId="11111111-2222-4333-8444-555555555555"
        initialEvent={initialEvent}
        initialBlocks={initialBlocks}
        submit={vi.fn(async () => ({ ok: true as const }))}
      />,
    );
    // Menlo Park lat/lng resolves to America/Los_Angeles via tz-lookup; the
    // hint copy includes the resolved zone string verbatim.
    const hint = screen.getByTestId('venue-tz-hint');
    expect(hint.textContent ?? '').toMatch(/Los_Angeles/);
    // B6 copy: "Timezone follows the venue: {tz}." plus " (outside Hong Kong)" when the zone is not Asia/Hong_Kong.
    expect(hint.textContent ?? '').toMatch(/timezone follows the venue/i);
  });

  // RV-FINAL F50: one mis-click picked a place in Xizang and the only sign was a small grey line. A venue outside
  // Hong Kong now gets one bold line naming the zone and saying the venue is outside Hong Kong (B6 merged the old notice into the hint).
  it('picking a venue outside Hong Kong gets one bold line naming its zone', async () => {
    searchVenues.mockResolvedValue([
      { venue_name: 'Konghong Xian', venue_address: 'Xizang, China', city: '', region: 'Xizang', country: 'China', latitude: 33.5, longitude: 79.7 },
    ]);
    render(<NewEventForm mode="create" submit={vi.fn(async () => ({ ok: true as const }))} cpdBodies={[]} cpdBodiesUnavailable={false} />);
    expect(screen.queryByTestId('venue-tz-hint')).toBeNull();
    fireEvent.change(screen.getByPlaceholderText(/search a venue/i), { target: { value: 'Hong Kong' } });
    fireEvent.click(within(await screen.findByRole('option', { name: /Konghong Xian/ })).getByRole('button'));
    const hint = screen.getByTestId('venue-tz-hint');
    const zone = hint.textContent!.match(/: (\S+) \(outside Hong Kong\)\.$/)![1]!;
    expect(zone).not.toBe('Asia/Hong_Kong');
    expect(hint.textContent).toBe(`Timezone follows the venue: ${zone} (outside Hong Kong).`);
    expect(hint).toHaveClass('font-semibold');
    expect(screen.queryByTestId('venue-tz-notice')).toBeNull();
  });

  it('a Hong Kong venue gets the plain timezone line, not bold, no outside-Hong-Kong words', () => {
    render(
      <NewEventForm
        mode="edit"
        eventId="11111111-2222-4333-8444-555555555555"
        initialEvent={{ ...initialEvent, latitude: 22.2819, longitude: 114.1583 }}
        initialBlocks={initialBlocks}
        submit={vi.fn(async () => ({ ok: true as const }))}
      />,
    );
    const hint = screen.getByTestId('venue-tz-hint');
    expect(hint.textContent).toBe('Timezone follows the venue: Asia/Hong_Kong.');
    expect(hint).not.toHaveClass('font-semibold');
  });

  it('does NOT render the timezone hint before a venue is picked (create mode)', () => {
    render(
      <NewEventForm
        mode="create"
        submit={vi.fn(async () => ({ ok: true as const }))}
        cpdBodies={[]}
        cpdBodiesUnavailable={false}
      />,
    );
    expect(screen.queryByTestId('venue-tz-hint')).toBeNull();
  });

  it('renders the "Event type" terminology in the agenda section (not "Kind")', () => {
    render(
      <NewEventForm
        mode="edit"
        eventId="11111111-2222-4333-8444-555555555555"
        initialEvent={initialEvent}
        initialBlocks={initialBlocks}
        submit={vi.fn(async () => ({ ok: true as const }))}
      />,
    );
    // The agenda's components header reads "Event type" (locked terminology
    // per patterns doc §7 — DB column stays `kind`).
    expect(screen.getByText(/^Event type$/)).toBeInTheDocument();
  });

  it('does not render a "Format" field in the Basics section (removed from the UI)', () => {
    render(
      <NewEventForm
        mode="create"
        submit={vi.fn(async () => ({ ok: true as const }))}
        cpdBodies={[]}
        cpdBodiesUnavailable={false}
      />,
    );
    expect(screen.queryByLabelText(/^Format/)).toBeNull();
    expect(screen.queryByText(/No format/)).toBeNull();
  });

  it('round-trips an existing event\'s format through a no-edit Save even with no Format control in the UI', async () => {
    // Format's <select> was removed from Section 2, but the schema still
    // accepts the field and existing events may already have one set. A
    // no-edit Save must not silently drop it (rule 12 — silent data loss).
    type SubmitPayload = Parameters<NonNullable<React.ComponentProps<typeof NewEventForm>['submit']>>[0];
    const submit = vi.fn<(p: SubmitPayload) => Promise<{ ok: true }>>(async () => ({ ok: true }));
    render(
      <NewEventForm
        mode="edit"
        eventId="11111111-2222-4333-8444-555555555555"
        initialEvent={{ ...initialEvent, format: 'symposium' }}
        initialBlocks={initialBlocks}
        submit={submit}
      />,
    );

    fireEvent.click(screen.getByRole('button', { name: /save changes/i }));

    await waitFor(() => expect(submit).toHaveBeenCalledTimes(1));
    const payload = submit.mock.calls[0]![0];
    expect(payload.event).toMatchObject({ format: 'symposium' });
  });
});

describe('NewEventForm — agenda block type taxonomy (2026-09-13 instruction)', () => {
  it('renders the new primary chips, keeps Workshop/Break, drops Webinar/Transition entirely', () => {
    render(
      <NewEventForm
        mode="edit"
        eventId="11111111-2222-4333-8444-555555555555"
        initialEvent={initialEvent}
        initialBlocks={initialBlocks}
        submit={vi.fn(async () => ({ ok: true as const }))}
      />,
    );
    expect(screen.getByRole('button', { name: '+ Case Presentation' })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: '+ Workshop' })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: '+ Break' })).toBeInTheDocument();
    // Removed primary types are gone entirely — not relocated to "+ More".
    expect(screen.queryByRole('button', { name: '+ Webinar' })).toBeNull();
    expect(screen.queryByRole('button', { name: '+ Transition' })).toBeNull();
  });

  it('keeps secondary types behind "+ More" until opened, then adds a block of the picked kind', () => {
    render(
      <NewEventForm
        mode="create"
        submit={vi.fn(async () => ({ ok: true as const }))}
        cpdBodies={[]}
        cpdBodiesUnavailable={false}
      />,
    );
    expect(screen.queryByText('Awards')).toBeNull();
    fireEvent.click(screen.getByRole('button', { name: '+ More' }));
    fireEvent.click(screen.getByRole('menuitem', { name: 'Awards' }));
    // Menu closes on pick, so the only "Awards" left is the new block's kind badge.
    expect(screen.getByText('Awards')).toBeInTheDocument();
  });

  it('a legacy "transition" block still routes to the filler editor, not the rich editor', () => {
    const legacyBlocks: InitialBlock[] = [{
      id: 'b-legacy',
      start_time: buildIso(EVENT_DATE, '10:00'),
      end_time:   buildIso(EVENT_DATE, '10:15'),
      kind: 'transition',
      title: 'Walk to room B',
      host: null,
      topics: [],
      notes: null,
    }];
    render(
      <NewEventForm
        mode="edit"
        eventId="11111111-2222-4333-8444-555555555555"
        initialEvent={initialEvent}
        initialBlocks={legacyBlocks}
        submit={vi.fn(async () => ({ ok: true as const }))}
      />,
    );
    // FillerEditor's "What" field, not BlockEditor's "Title" + "Topics".
    expect(screen.getByText(/^What/)).toBeInTheDocument();
    expect(screen.queryByText('Topics')).toBeNull();
  });

  it('the sponsored toggle reveals a sponsor name field, and both survive submit', async () => {
    type SubmitPayload = Parameters<NonNullable<React.ComponentProps<typeof NewEventForm>['submit']>>[0];
    const submit = vi.fn<(p: SubmitPayload) => Promise<{ ok: true }>>(async () => ({ ok: true }));
    render(
      <NewEventForm
        mode="edit"
        eventId="11111111-2222-4333-8444-555555555555"
        initialEvent={initialEvent}
        initialBlocks={initialBlocks}
        submit={submit}
      />,
    );
    expect(screen.queryByLabelText(/Sponsor name/)).toBeNull();
    fireEvent.click(screen.getByRole('checkbox', { name: /Sponsored/ }));
    fireEvent.change(screen.getByLabelText(/Sponsor name/), { target: { value: 'Acme Pharma' } });

    fireEvent.click(screen.getByRole('button', { name: /save changes/i }));

    await waitFor(() => expect(submit).toHaveBeenCalledTimes(1));
    const payload = submit.mock.calls[0]![0];
    expect(payload.blocks[0]).toMatchObject({ sponsored: true, sponsor_name: 'Acme Pharma' });
  });
});

describe('NewEventForm — D.3b action row (Cancel · Save & Preview · Save)', () => {
  it('Cancel in edit mode navigates to the details page', () => {
    render(
      <NewEventForm
        mode="edit"
        eventId="11111111-2222-4333-8444-555555555555"
        initialEvent={initialEvent}
        initialBlocks={initialBlocks}
        submit={vi.fn(async () => ({ ok: true as const }))}
      />,
    );
    fireEvent.click(screen.getByRole('button', { name: /cancel/i }));
    expect(pushMock).toHaveBeenCalledTimes(1);
    expect(pushMock).toHaveBeenCalledWith('/events/11111111-2222-4333-8444-555555555555/details');
  });

  it('Cancel in create mode navigates to the dashboard', () => {
    render(
      <NewEventForm
        mode="create"
        submit={vi.fn(async () => ({ ok: true as const }))}
        cpdBodies={[]}
        cpdBodiesUnavailable={false}
      />,
    );
    fireEvent.click(screen.getByRole('button', { name: /cancel/i }));
    expect(pushMock).toHaveBeenCalledTimes(1);
    expect(pushMock).toHaveBeenCalledWith('/dashboard');
  });

  it('shows Save & Preview only in edit mode (create-mode redirect makes the workaround not worth it)', () => {
    const { unmount } = render(
      <NewEventForm
        mode="edit"
        eventId="11111111-2222-4333-8444-555555555555"
        initialEvent={initialEvent}
        initialBlocks={initialBlocks}
        submit={vi.fn(async () => ({ ok: true as const }))}
      />,
    );
    expect(screen.getByRole('button', { name: /save & preview/i })).toBeInTheDocument();
    unmount();

    render(
      <NewEventForm
        mode="create"
        submit={vi.fn(async () => ({ ok: true as const }))}
        cpdBodies={[]}
        cpdBodiesUnavailable={false}
      />,
    );
    expect(screen.queryByRole('button', { name: /save & preview/i })).toBeNull();
  });

  it('Save & Preview in edit mode submits AND opens the public URL in a new tab after the save resolves', async () => {
    const submit = vi.fn(async () => ({ ok: true as const }));
    const openSpy = vi.spyOn(window, 'open').mockImplementation(() => null);

    render(
      <NewEventForm
        mode="edit"
        eventId="11111111-2222-4333-8444-555555555555"
        initialEvent={initialEvent}
        initialBlocks={initialBlocks}
        submit={submit}
      />,
    );

    fireEvent.click(screen.getByRole('button', { name: /save & preview/i }));

    await waitFor(() => expect(submit).toHaveBeenCalledTimes(1));
    await waitFor(() => expect(openSpy).toHaveBeenCalledTimes(1));
    expect(openSpy).toHaveBeenCalledWith(
      '/events/11111111-2222-4333-8444-555555555555',
      '_blank',
      'noopener,noreferrer',
    );
    openSpy.mockRestore();
  });

  it('Save & Preview does NOT open the preview tab when the save fails (no orphan tab)', async () => {
    const submit = vi.fn(async () => ({ error: 'rpc blew up' }));
    const openSpy = vi.spyOn(window, 'open').mockImplementation(() => null);

    render(
      <NewEventForm
        mode="edit"
        eventId="11111111-2222-4333-8444-555555555555"
        initialEvent={initialEvent}
        initialBlocks={initialBlocks}
        submit={submit}
      />,
    );

    fireEvent.click(screen.getByRole('button', { name: /save & preview/i }));

    await waitFor(() => expect(submit).toHaveBeenCalledTimes(1));
    await waitFor(() => expect(screen.getByText(/rpc blew up/)).toBeInTheDocument());
    expect(openSpy).not.toHaveBeenCalled();
    openSpy.mockRestore();
  });
});

describe('NewEventForm — check-in mode (self-serve)', () => {
  type SubmitPayload = Parameters<NonNullable<React.ComponentProps<typeof NewEventForm>['submit']>>[0];

  it('defaults a new event to staff-only check-in', async () => {
    const submit = vi.fn<(p: SubmitPayload) => Promise<{ ok: true }>>(async () => ({ ok: true }));
    render(<NewEventForm mode="create" submit={submit} cpdBodies={[]} cpdBodiesUnavailable={false} />);

    const toggle = screen.getByRole('checkbox', { name: /check themselves in/i });
    expect(toggle).not.toBeChecked();
  });

  it('sends self_serve: true once the organizer turns the toggle on', async () => {
    const submit = vi.fn<(p: SubmitPayload) => Promise<{ ok: true }>>(async () => ({ ok: true }));
    render(
      <NewEventForm
        mode="edit"
        eventId="11111111-2222-4333-8444-555555555555"
        initialEvent={initialEvent}
        initialBlocks={initialBlocks}
        submit={submit}
      />,
    );

    fireEvent.click(screen.getByRole('checkbox', { name: /check themselves in/i }));
    fireEvent.click(screen.getByRole('button', { name: /save changes/i }));

    await waitFor(() => expect(submit).toHaveBeenCalledTimes(1));
    // `staff` is sent constant-true, not toggled: nothing in the product reads
    // it, so offering it as a control would be fabricated chrome.
    expect(submit.mock.calls[0]![0].event.checkin_modes)
      .toEqual({ staff: true, self_serve: true });
  });

  it('round-trips an already-enabled event through a no-edit Save', async () => {
    // Same silent-data-loss class as the block-notes regression above: the
    // RPCs are full-replace, so a prefill that forgot this field would turn
    // self-serve OFF on every organiser who saved an unrelated typo fix.
    const submit = vi.fn<(p: SubmitPayload) => Promise<{ ok: true }>>(async () => ({ ok: true }));
    render(
      <NewEventForm
        mode="edit"
        eventId="11111111-2222-4333-8444-555555555555"
        initialEvent={{ ...initialEvent, checkin_modes: { staff: true, self_serve: true } }}
        initialBlocks={initialBlocks}
        submit={submit}
      />,
    );

    expect(screen.getByRole('checkbox', { name: /check themselves in/i })).toBeChecked();
    fireEvent.click(screen.getByRole('button', { name: /save changes/i }));

    await waitFor(() => expect(submit).toHaveBeenCalledTimes(1));
    expect(submit.mock.calls[0]![0].event.checkin_modes)
      .toEqual({ staff: true, self_serve: true });
  });

  it('tells the organizer what self-serve actually does, not just that it is on', () => {
    render(<NewEventForm mode="create" submit={vi.fn(async () => ({ ok: true as const }))} cpdBodies={[]} cpdBodiesUnavailable={false} />);
    // Consequence-bearing copy: the pass page gains a button, staff scanning
    // is unaffected, and on an accredited event this posts credit unattended.
    // Matched on the full sentence, not a bare /credit/i — the CPD
    // accreditation section added below also contains "accredited", and a
    // loose matcher would pass on the wrong element.
    expect(screen.getByText(/reception/i)).toBeInTheDocument();
    expect(
      screen.getByText(/posts attendance credit with no staff member present/i),
    ).toBeInTheDocument();
  });
});

// P2a (findings B2, B5): a role that cannot publish was offered the button and
// ended on the crash page; a saved-but-not-accredited event left the organiser
// on a failed form with no way back to the event they had just saved.
describe('NewEventForm — create mode, publishing role and the saved-event link', () => {
  const createProps = {
    mode: 'create' as const,
    cpdBodies: [],
    cpdBodiesUnavailable: false,
  };

  it('offers Publish event by default', () => {
    render(<NewEventForm {...createProps} submit={vi.fn(async () => ({ ok: true as const }))} />);
    expect(screen.getByRole('button', { name: /publish event/i })).toBeInTheDocument();
    expect(screen.queryByText(/your role cannot publish events/i)).not.toBeInTheDocument();
  });

  it('hides Publish event for a role that cannot publish, says why, and keeps Save draft', () => {
    render(<NewEventForm {...createProps} canPublish={false} submit={vi.fn(async () => ({ ok: true as const }))} />);
    expect(screen.queryByRole('button', { name: /publish event/i })).not.toBeInTheDocument();
    expect(screen.getByRole('button', { name: /save draft/i })).toBeInTheDocument();
    expect(screen.getByText(/your role cannot publish events\. save a draft and ask an organizer admin to publish it\./i)).toBeInTheDocument();
  });

  // One primary action per card (D16). With Publish hidden, Save draft is the only
  // way forward and must look like it; beside Publish it stays the quiet one. The
  // default variant carries bg-primary, the outline variant does not.
  it('makes Save draft the primary action only when Publish is hidden', () => {
    const { unmount } = render(<NewEventForm {...createProps} canPublish={false} submit={vi.fn(async () => ({ ok: true as const }))} />);
    expect(screen.getByRole('button', { name: /save draft/i }).className).toMatch(/(^|\s)bg-primary(\s|$)/);
    unmount();
    render(<NewEventForm {...createProps} submit={vi.fn(async () => ({ ok: true as const }))} />);
    expect(screen.getByRole('button', { name: /save draft/i }).className).not.toMatch(/(^|\s)bg-primary(\s|$)/);
    expect(screen.getByRole('button', { name: /publish event/i }).className).toMatch(/(^|\s)bg-primary(\s|$)/);
  });

  // User-lens 2026-10-02: the action row was 32px tall on a phone. 44px is the touch
  // target everywhere else on the surface (D16).
  it('keeps every action-row button at a 44px touch target', () => {
    render(<NewEventForm {...createProps} submit={vi.fn(async () => ({ ok: true as const }))} />);
    for (const name of [/^cancel$/i, /save draft/i, /publish event/i]) {
      expect(screen.getByRole('button', { name }).className, String(name)).toMatch(/(^|\s)h-11(\s|$)/);
    }
  });

  it('explains when this role cannot set accreditation and hides the unusable picker', () => {
    render(
      <NewEventForm
        {...createProps}
        canSetAccreditation={false}
        cpdBodies={[{ id: 'body-1', full_name: 'Example Council', short_name: 'EC' }]}
        submit={vi.fn(async () => ({ ok: true as const }))}
      />,
    );
    expect(screen.getByText(/your role cannot set accreditation\. you can still create the event without it/i)).toBeInTheDocument();
    expect(screen.queryByLabelText(/accrediting body/i)).not.toBeInTheDocument();
  });

  it('never shows the role note in edit mode (edit has no publish control to hide)', () => {
    render(
      <NewEventForm
        mode="edit"
        eventId="11111111-2222-4333-8444-555555555555"
        initialEvent={initialEvent}
        initialBlocks={initialBlocks}
        submit={vi.fn(async () => ({ ok: true as const }))}
      />,
    );
    expect(screen.queryByText(/your role cannot publish events/i)).not.toBeInTheDocument();
  });

  // Create mode is the only real path: createEvent returns {error, eventId} on a partial
  // success, updateEvent never returns an eventId (dev-lens, 2026-10-11).
  it('links to the saved event when the create reports an error AND an event id', async () => {
    Element.prototype.scrollIntoView = vi.fn();
    const submit = vi.fn(async () => ({
      error: 'The event was published, but the accreditation could not be saved. Open it and set the accreditation there.',
      eventId: 'abc-123',
    }));
    render(<NewEventForm {...createBase} submit={submit} />);
    await fillValidEvent();
    fireEvent.click(screen.getByRole('button', { name: /publish event/i }));
    fireEvent.click(within(screen.getByRole('dialog')).getByRole('button', { name: 'Publish event' }));

    const link = await screen.findByRole('link', { name: /open the saved event/i });
    expect(link).toHaveAttribute('href', '/events/abc-123/edit');
  });

  it('shows no link for an error that did not save anything', async () => {
    render(
      <NewEventForm
        mode="edit"
        eventId="11111111-2222-4333-8444-555555555555"
        initialEvent={initialEvent}
        initialBlocks={initialBlocks}
        submit={vi.fn(async () => ({ error: 'rpc blew up' }))}
      />,
    );
    fireEvent.click(screen.getByRole('button', { name: /save changes/i }));
    await screen.findByText(/rpc blew up/);
    expect(screen.queryByRole('link', { name: /open the saved event/i })).not.toBeInTheDocument();
  });
});

// ---- Round 2 (2026-10-09): what the second review found on the create form ----------

async function fillValidEvent() {
  fireEvent.change(screen.getByPlaceholderText('e.g. Annual cardiology update'), { target: { value: 'Test event' } });
  fireEvent.change(screen.getByPlaceholderText(/search a venue/i), { target: { value: 'Rosewood' } });
  const venue = await screen.findByRole('option', { name: /Rosewood Sand Hill/ });
  fireEvent.click(within(venue).getByRole('button'));
  fireEvent.click(screen.getByRole('button', { name: dayLabel(new Date()) }));
  fireEvent.click(screen.getByRole('button', { name: 'Event start time (required)' }));
  fireEvent.click(screen.getByRole('option', { name: '09:00 AM' }));
  fireEvent.click(screen.getByRole('button', { name: /Event end time \(required\)/ }));
  fireEvent.click(screen.getByRole('option', { name: '10:00 AM' }));
}

const createBase = { mode: 'create' as const, cpdBodies: [], cpdBodiesUnavailable: false };
const okSubmit = () => vi.fn(async () => ({ ok: true as const }));
const sectionHeading = (el: HTMLElement) => el.closest('section')?.querySelector('h2')?.textContent ?? '';

describe('NewEventForm: a validation message appears in the section it names', () => {
  beforeEach(() => {
    // jsdom does not implement scrollIntoView.
    Element.prototype.scrollIntoView = vi.fn();
  });

  // User-lens 2026-10-09: the message rendered under the buttons, ~1,500px from the field
  // the page had just scrolled to, so Save draft looked like it did nothing.
  it('puts the name message under the Basics heading, focuses it, and shows it once', () => {
    const submit = okSubmit();
    render(<NewEventForm {...createBase} submit={submit} />);
    fireEvent.click(screen.getByRole('button', { name: /save draft/i }));
    const alert = screen.getByRole('alert');
    // Everything missing at once (walk #10): one Save click per field read as a form that never finishes.
    expect(alert).toHaveTextContent('Still needed to continue: event name, venue, date, start time, end time.');
    expect(sectionHeading(alert)).toMatch(/Basics/);
    expect(document.activeElement).toBe(alert);
    expect(screen.getAllByRole('alert')).toHaveLength(1);
    expect(submit).not.toHaveBeenCalled();
  });

  it('puts the venue message under Date & venue, and clears it on the next attempt that gets further', async () => {
    render(<NewEventForm {...createBase} submit={okSubmit()} />);
    fireEvent.change(screen.getByPlaceholderText('e.g. Annual cardiology update'), { target: { value: 'Only a name' } });
    fireEvent.click(screen.getByRole('button', { name: /save draft/i }));
    const alert = screen.getByRole('alert');
    expect(alert).toHaveTextContent('Still needed to continue: venue, date, start time, end time.');
    expect(sectionHeading(alert)).toMatch(/Date & venue/);

    fireEvent.change(screen.getByPlaceholderText(/search a venue/i), { target: { value: 'Rosewood' } });
    const venue = await screen.findByRole('option', { name: /Rosewood Sand Hill/ });
    fireEvent.click(within(venue).getByRole('button'));
    fireEvent.click(screen.getByRole('button', { name: /save draft/i }));
    expect(screen.getByRole('alert')).toHaveTextContent('Still needed to continue: date, start time, end time.');
    expect(screen.getAllByRole('alert')).toHaveLength(1);
  });
});

// User-lens 2026-10-09 / dev-lens round 2: a chosen accrediting body with empty hours was
// sent as "no accreditation" and the event was created (or published) unaccredited, with
// no message. Both-or-neither is the server's rule; the form now stops and says so.
describe('NewEventForm: a chosen accrediting body needs its hours', () => {
  const cpdProps = { ...createBase, cpdBodies: [{ id: 'body-1', full_name: 'Example Council', short_name: 'EC' }] };

  beforeEach(() => {
    Element.prototype.scrollIntoView = vi.fn();
  });

  it('stops before submitting, names the field in section 7, and sends the pair once it is valid', async () => {
    const submit = okSubmit();
    render(<NewEventForm {...cpdProps} submit={submit} />);
    await fillValidEvent();
    fireEvent.change(screen.getByLabelText(/accrediting body/i), { target: { value: 'body-1' } });

    fireEvent.click(screen.getByRole('button', { name: /save draft/i }));
    const empty = screen.getByRole('alert');
    expect(empty).toHaveTextContent(/enter the cpd hours \(more than 0, up to 24\) for the accrediting body, or set it back to “not accredited”/i);
    expect(sectionHeading(empty)).toMatch(/CPD accreditation/);
    expect(submit).not.toHaveBeenCalled();

    fireEvent.change(screen.getByLabelText(/cpd hours/i), { target: { value: '25' } });
    fireEvent.click(screen.getByRole('button', { name: /save draft/i }));
    expect(screen.getByRole('alert')).toHaveTextContent(/enter the cpd hours/i);
    expect(submit).not.toHaveBeenCalled();

    fireEvent.change(screen.getByLabelText(/cpd hours/i), { target: { value: '0' } });
    fireEvent.click(screen.getByRole('button', { name: /save draft/i }));
    expect(screen.getByRole('alert')).toHaveTextContent(/enter the cpd hours/i);
    expect(submit).not.toHaveBeenCalled();

    fireEvent.change(screen.getByLabelText(/cpd hours/i), { target: { value: '3' } });
    fireEvent.click(screen.getByRole('button', { name: /save draft/i }));
    await waitFor(() => expect(submit).toHaveBeenCalledTimes(1));
    expect(submit).toHaveBeenCalledWith(expect.objectContaining({ cpd: { bodyId: 'body-1', hours: 3 } }));
  });

  it('is not triggered when no body is chosen', async () => {
    const submit = okSubmit();
    render(<NewEventForm {...cpdProps} submit={submit} />);
    await fillValidEvent();
    fireEvent.click(screen.getByRole('button', { name: /save draft/i }));
    await waitFor(() => expect(submit).toHaveBeenCalledTimes(1));
    expect(submit).toHaveBeenCalledWith(expect.objectContaining({ cpd: { bodyId: null, hours: null } }));
  });
});

describe('NewEventForm: the create buttons and notes, round 2', () => {
  // Where Publish is the blue button, say what it costs BEFORE the click.
  it('keeps the one-way warning out of the form body; the confirm dialog carries it', () => {
    const { unmount } = render(<NewEventForm {...createBase} submit={okSubmit()} />);
    expect(screen.queryByText(/details cannot be edited after publishing/i)).not.toBeInTheDocument();
    unmount();
    render(<NewEventForm {...createBase} canPublish={false} submit={okSubmit()} />);
    expect(screen.queryByText(/details cannot be edited after publishing/i)).not.toBeInTheDocument();
  });

  // A disabled button drops keyboard focus to <body> the moment the click lands.
  it('keeps keyboard focus on the button while it saves (aria-disabled, not disabled)', async () => {
    Element.prototype.scrollIntoView = vi.fn();
    let finish!: (v: { ok: true }) => void;
    const submit = vi.fn(() => new Promise<{ ok: true }>((resolve) => { finish = resolve; }));
    render(<NewEventForm {...createBase} submit={submit} />);
    await fillValidEvent();
    const save = screen.getByRole('button', { name: /save draft/i });
    save.focus();
    fireEvent.click(save);
    const pendingButton = await screen.findByRole('button', { name: /saving/i });
    expect(pendingButton).toHaveAttribute('aria-disabled', 'true');
    expect(pendingButton).not.toHaveAttribute('disabled');
    expect(document.activeElement).toBe(pendingButton);
    fireEvent.click(pendingButton);
    expect(submit).toHaveBeenCalledTimes(1);
    finish({ ok: true });
  });
});

// UX-01 pick a1: Publish asks first. Save draft does not.
describe('NewEventForm: create mode, Publish confirms before it publishes', () => {
  // fillValidEvent picks today at 09:00, so which check-in sentence shows depends on the hour the suite runs.
  // Pin the clock (Date only, waitFor keeps its real timers) to 06:00 local: check-in at 08:00 is still ahead.
  beforeEach(() => {
    Element.prototype.scrollIntoView = vi.fn();
    vi.useFakeTimers({ toFake: ['Date'], now: new Date(2026, 9, 23, 6, 0, 0) });
  });
  afterEach(() => { vi.useRealTimers(); });

  it('opens a confirm instead of publishing, and publishes only when confirmed', async () => {
    const submit = vi.fn(async (_payload: unknown) => ({ ok: true as const }));
    render(<NewEventForm {...createBase} submit={submit} />);
    await fillValidEvent();
    fireEvent.click(screen.getByRole('button', { name: /publish event/i }));

    const dialog = screen.getByRole('dialog', { name: 'Publish this event?' });
    expect(dialog).toHaveTextContent('Test event');
    expect(dialog).toHaveTextContent('Registration opens now.');
    expect(dialog).toHaveTextContent('Details cannot be edited after publishing yet, so check them first.');
    expect(dialog).toHaveTextContent(/Check-in opens at .*60 minutes before the start/);
    expect(submit).not.toHaveBeenCalled();

    fireEvent.click(within(dialog).getByRole('button', { name: 'Publish event' }));
    await waitFor(() => expect(submit).toHaveBeenCalledTimes(1));
    expect(submit.mock.calls[0][0]).toMatchObject({ status: 'published' });
    expect(screen.queryByRole('dialog')).toBeNull();
  });

  it('Keep editing closes the confirm and sends nothing', async () => {
    const submit = okSubmit();
    render(<NewEventForm {...createBase} submit={submit} />);
    await fillValidEvent();
    fireEvent.click(screen.getByRole('button', { name: /publish event/i }));
    fireEvent.click(within(screen.getByRole('dialog')).getByRole('button', { name: 'Keep editing' }));
    expect(screen.queryByRole('dialog')).toBeNull();
    expect(submit).not.toHaveBeenCalled();
  });

  it('does not open the confirm while the form is invalid: it says what is missing instead', () => {
    const submit = okSubmit();
    render(<NewEventForm {...createBase} submit={submit} />);
    fireEvent.click(screen.getByRole('button', { name: /publish event/i }));
    expect(screen.queryByRole('dialog')).toBeNull();
    expect(screen.getByText(/still needed to continue: event name, venue/i)).toBeInTheDocument();
    expect(submit).not.toHaveBeenCalled();
  });

  it('Save draft saves straight away, with no confirm', async () => {
    const submit = vi.fn(async (_payload: unknown) => ({ ok: true as const }));
    render(<NewEventForm {...createBase} submit={submit} />);
    await fillValidEvent();
    fireEvent.click(screen.getByRole('button', { name: /save draft/i }));
    await waitFor(() => expect(submit).toHaveBeenCalledTimes(1));
    expect(submit.mock.calls[0][0]).toMatchObject({ status: 'draft' });
    expect(screen.queryByRole('dialog')).toBeNull();
  });
});

// UX-03: the edit form tells the Publish card and the saved banner whether it holds unsaved changes.
describe('NewEventForm: edit mode reports its state to the draft status store', () => {
  const EVENT_ID = '11111111-2222-4333-8444-555555555555';
  const editProps = { mode: 'edit' as const, eventId: EVENT_ID, initialEvent, initialBlocks };
  beforeEach(() => resetDraftStatus(EVENT_ID));

  it('is clean on arrival, dirty after a change, and saved after a successful Save changes', async () => {
    const dirty = renderHook(() => useDraftDirty(EVENT_ID));
    const saved = renderHook(() => useDraftSaved(EVENT_ID));
    render(<NewEventForm {...editProps} submit={okSubmit()} />);
    expect(dirty.result.current).toBe(false);

    fireEvent.change(screen.getByDisplayValue('Internal Workshop'), { target: { value: 'Internal Workshop 2' } });
    await waitFor(() => expect(dirty.result.current).toBe(true));
    expect(saved.result.current).toBe(false);

    fireEvent.click(screen.getByRole('button', { name: /save changes/i }));
    await waitFor(() => expect(saved.result.current).toBe(true));
    expect(dirty.result.current).toBe(false);
  });

  it('stays dirty when the save fails', async () => {
    const dirty = renderHook(() => useDraftDirty(EVENT_ID));
    render(<NewEventForm {...editProps} submit={vi.fn(async () => ({ error: 'rpc blew up' }))} />);
    fireEvent.change(screen.getByDisplayValue('Internal Workshop'), { target: { value: 'Changed' } });
    await waitFor(() => expect(dirty.result.current).toBe(true));
    fireEvent.click(screen.getByRole('button', { name: /save changes/i }));
    await screen.findByText(/rpc blew up/);
    expect(dirty.result.current).toBe(true);
  });

  it('stays dirty when more is typed while the save is in flight', async () => {
    const dirty = renderHook(() => useDraftDirty(EVENT_ID));
    const saved = renderHook(() => useDraftSaved(EVENT_ID));
    let finish!: (v: { ok: true }) => void;
    const submit = vi.fn(() => new Promise<{ ok: true }>((resolve) => { finish = resolve; }));
    render(<NewEventForm {...editProps} submit={submit} />);
    fireEvent.change(screen.getByDisplayValue('Internal Workshop'), { target: { value: 'First' } });
    fireEvent.click(screen.getByRole('button', { name: /save changes/i }));
    await waitFor(() => expect(submit).toHaveBeenCalledTimes(1));
    fireEvent.change(screen.getByDisplayValue('First'), { target: { value: 'First and more' } });
    await act(async () => finish({ ok: true }));
    // What was sent is saved; what was typed after is not.
    expect(saved.result.current).toBe(false);
    expect(dirty.result.current).toBe(true);
  });

  it('goes clean again when the change is typed back out', async () => {
    const dirty = renderHook(() => useDraftDirty(EVENT_ID));
    render(<NewEventForm {...editProps} submit={okSubmit()} />);
    const title = screen.getByDisplayValue('Internal Workshop');
    fireEvent.change(title, { target: { value: 'X' } });
    await waitFor(() => expect(dirty.result.current).toBe(true));
    fireEvent.change(title, { target: { value: 'Internal Workshop' } });
    await waitFor(() => expect(dirty.result.current).toBe(false));
  });

  it('retires the "Saved." line under the buttons as soon as the form changes again', async () => {
    render(<NewEventForm {...editProps} submit={okSubmit()} />);
    fireEvent.change(screen.getByDisplayValue('Internal Workshop'), { target: { value: 'One' } });
    fireEvent.click(screen.getByRole('button', { name: /save changes/i }));
    expect(await screen.findByTestId('save-confirmation')).toBeInTheDocument();
    fireEvent.change(screen.getByDisplayValue('One'), { target: { value: 'One more' } });
    await waitFor(() => expect(screen.queryByTestId('save-confirmation')).toBeNull());
  });
});

// DB-04: update_event_with_blocks updates a block by its id, so the form must send the ids it knows. A block added
// in this session only learns its id from the first save; without it, the second save inserted a copy.
describe('NewEventForm: agenda block ids across saves (edit mode)', () => {
  type SubmitPayload = Parameters<NonNullable<React.ComponentProps<typeof NewEventForm>['submit']>>[0];
  type SaveResult = { ok: true; blockIds?: string[] } | { error: string };
  const secondBlock: InitialBlock = {
    ...initialBlocks[0]!,
    id: 'b2',
    title: 'Closing session',
    start_time: buildIso(EVENT_DATE, '11:00'),
    end_time: buildIso(EVENT_DATE, '12:00'),
  };

  function renderEdit(blocks: InitialBlock[], submit: (p: SubmitPayload) => Promise<SaveResult>) {
    render(
      <NewEventForm
        mode="edit"
        eventId="11111111-2222-4333-8444-555555555555"
        initialEvent={initialEvent}
        initialBlocks={blocks}
        submit={submit}
      />,
    );
  }
  function addBreak(what: string) {
    fireEvent.click(screen.getByRole('button', { name: '+ Break' }));
    fireEvent.click(screen.getAllByRole('button', { name: /Block start time/ }).at(-1)!);
    fireEvent.click(screen.getByRole('option', { name: '10:00 AM' }));
    fireEvent.click(screen.getAllByRole('button', { name: /Block end time/ }).at(-1)!);
    fireEvent.click(screen.getByRole('option', { name: '10:30 AM' }));
    fireEvent.change(screen.getByPlaceholderText('Lunch / coffee'), { target: { value: what } });
  }
  async function save(calls: number, submit: ReturnType<typeof vi.fn>) {
    // The button is aria-disabled while the previous save is still pending, and a click then does nothing: under load
    // the second save used to click too early. Wait for it to be live, then for the call.
    const saveButton = () => screen.getByRole('button', { name: /save changes/i });
    await waitFor(() => expect(saveButton()).not.toHaveAttribute('aria-disabled', 'true'), { timeout: 5000 });
    fireEvent.click(saveButton());
    await waitFor(() => expect(submit).toHaveBeenCalledTimes(calls), { timeout: 5000 });
  }
  const ids = (p: SubmitPayload) => p.blocks.map((b) => b.id);

  it('sends each existing block id, and the id the first save returned for a block added without one', async () => {
    const submit = vi.fn<(p: SubmitPayload) => Promise<SaveResult>>(async () => ({ ok: true, blockIds: ['b1', 'new-uuid'] }));
    renderEdit(initialBlocks, submit);
    addBreak('Coffee');

    await save(1, submit);
    expect(ids(submit.mock.calls[0]![0])).toEqual(['b1', undefined]);

    await waitFor(() => expect(refreshMock).toHaveBeenCalledTimes(1));
    await save(2, submit);
    expect(ids(submit.mock.calls[1]![0])).toEqual(['b1', 'new-uuid']);
    expect(submit.mock.calls[1]![0].blocks.map((b) => b.title)).toEqual(['Opening session', 'Coffee']);
  });

  // Ivan 2026-11-02: no reorder control; the agenda is saved in start-time order. The ids the action returns come back
  // in that (payload) order, so they must be mapped through the SORTED localIds or a block inherits another's id.
  it('saves blocks in start-time order, not entry order, and a second save still maps each id to its block', async () => {
    const submit = vi.fn<(p: SubmitPayload) => Promise<SaveResult>>(async () => ({ ok: true, blockIds: ['b1', 'new-uuid', 'b2'] }));
    renderEdit([initialBlocks[0]!, secondBlock], submit); // 09:00 and 11:00, in entry order [b1, b2]
    addBreak('Coffee'); // entered last, starts 10:00: belongs between them

    await save(1, submit);
    const first = submit.mock.calls[0]![0].blocks;
    expect(first.map((b) => b.title)).toEqual(['Opening session', 'Coffee', 'Closing session']);
    expect(first.map((b) => b.display_order)).toEqual([0, 1, 2]);
    expect(ids(submit.mock.calls[0]![0])).toEqual(['b1', undefined, 'b2']);

    await waitFor(() => expect(refreshMock).toHaveBeenCalledTimes(1));
    await save(2, submit);
    expect(ids(submit.mock.calls[1]![0])).toEqual(['b1', 'new-uuid', 'b2']);
    expect(submit.mock.calls[1]![0].blocks.map((b) => b.title)).toEqual(['Opening session', 'Coffee', 'Closing session']);
  });

  it('shows the blocks in the order they will be saved, and says the order is by start time', () => {
    const submit = vi.fn<(p: SubmitPayload) => Promise<SaveResult>>(async () => ({ ok: true, blockIds: [] }));
    renderEdit([initialBlocks[0]!], submit);
    addBreak('Late coffee'); // 10:00
    fireEvent.click(screen.getByRole('button', { name: '+ Break' }));
    // Named first: once it has a start time (09:30) it belongs above 'Late coffee'.
    fireEvent.change(screen.getAllByPlaceholderText('Lunch / coffee').at(-1)!, { target: { value: 'Early tea' } });
    fireEvent.click(screen.getAllByRole('button', { name: /Block start time/ }).at(-1)!);
    fireEvent.click(screen.getByRole('option', { name: '09:30 AM' }));

    const shown = () => screen.getAllByPlaceholderText('Lunch / coffee').map((el) => (el as HTMLInputElement).value);
    // The card being edited keeps its place until the pointer or focus leaves it, then it takes its sorted place.
    expect(shown()).toEqual(['Late coffee', 'Early tea']);
    fireEvent.click(document.body); // release is on the click, not the press (review R2 m3)
    expect(shown()).toEqual(['Early tea', 'Late coffee']);
    expect(screen.getByText('Blocks are ordered by start time.')).toBeInTheDocument();
  });

  it('keeps each id with its block when a block is removed, not with the position it held', async () => {
    const submit = vi.fn<(p: SubmitPayload) => Promise<SaveResult>>(async () => ({ ok: true, blockIds: ['b2'] }));
    renderEdit([initialBlocks[0]!, secondBlock], submit);
    fireEvent.click(screen.getAllByRole('button', { name: 'Remove' })[0]!);

    await save(1, submit);
    const sent = submit.mock.calls[0]![0].blocks;
    expect(sent).toHaveLength(1);
    expect(sent[0]).toMatchObject({ id: 'b2', title: 'Closing session', display_order: 0 });
  });
});

// Walk findings #23-25 (agenda banner said one thing for four causes, and sometimes highlighted nothing), #28
// (Cancel discarded unsaved changes silently) and the Venue required marker.
describe('NewEventForm: a refused agenda save names the block and the reason', () => {
  beforeEach(() => {
    Element.prototype.scrollIntoView = vi.fn();
  });
  const EDIT_ID = '11111111-2222-4333-8444-555555555555';
  const block = (over: Partial<InitialBlock>): InitialBlock => ({
    id: 'bx', start_time: buildIso(EVENT_DATE, '09:00'), end_time: buildIso(EVENT_DATE, '10:00'),
    kind: 'workshop', title: 'Opening', host: null, notes: null,
    topics: [{ title: 'T', speaker_name: 'S' }],
    ...over,
  });
  async function save(blocks: InitialBlock[]) {
    const submit = vi.fn(async () => ({ ok: true as const }));
    const view = render(<NewEventForm mode="edit" eventId={EDIT_ID} initialEvent={initialEvent} initialBlocks={blocks} submit={submit} />);
    fireEvent.click(screen.getByRole('button', { name: /save changes/i }));
    // Forcing the errors visible also shows each block's own banner, so the section message is read by id.
    return { alert: document.getElementById('form-field-error')!, submit, view };
  }

  it('end before start: says so, by title and times, and paints the block red though it was never touched', async () => {
    const { alert, submit, view } = await save([block({ title: 'Late talk', start_time: buildIso(EVENT_DATE, '11:00'), end_time: buildIso(EVENT_DATE, '10:30') })]);
    expect(alert).toHaveTextContent('“Late talk” (11:00 AM to 10:30 AM): the end time must be after the start time.');
    expect(view.container.querySelector('[data-block-id="bx"]')?.className).toContain('border-error');
    expect(submit).not.toHaveBeenCalled();
  });

  it('outside the window: says so and names the event window', async () => {
    const { alert } = await save([block({ title: 'Early bird', start_time: buildIso(EVENT_DATE, '08:00'), end_time: buildIso(EVENT_DATE, '09:30') })]);
    expect(alert).toHaveTextContent('“Early bird” (08:00 AM to 09:30 AM) must sit inside the event’s time window, 09:00 AM to 04:00 PM.');
  });

  it('missing title: names the block by its times', async () => {
    const { alert } = await save([block({ title: '' })]);
    expect(alert).toHaveTextContent('The 09:00 AM to 10:00 AM Workshop block needs a title.');
  });

  it('topic without a speaker: says which topic', async () => {
    const { alert } = await save([block({ topics: [{ title: 'Fine', speaker_name: 'S' }, { title: 'Half', speaker_name: '' }] })]);
    expect(alert).toHaveTextContent('“Opening” (09:00 AM to 10:00 AM) needs a title and a speaker for topic 2.');
  });

  it('names the first block in start order and never uses a position number', async () => {
    const { alert } = await save([
      block({ id: 'b2', title: 'Second', start_time: buildIso(EVENT_DATE, '13:00'), end_time: buildIso(EVENT_DATE, '12:00') }),
      block({ id: 'b1', title: 'First', start_time: buildIso(EVENT_DATE, '11:00'), end_time: buildIso(EVENT_DATE, '10:00') }),
    ]);
    expect(alert).toHaveTextContent(/“First”/);
    expect(alert.textContent).not.toMatch(/block \d/i);
  });
});

describe('NewEventForm: Cancel asks before it discards unsaved changes', () => {
  const EDIT_ID = '11111111-2222-4333-8444-555555555555';
  const editForm = () => render(
    <NewEventForm mode="edit" eventId={EDIT_ID} initialEvent={initialEvent} initialBlocks={initialBlocks} submit={vi.fn(async () => ({ ok: true as const }))} />,
  );

  it('edit: a changed form opens the dialog; Keep editing stays, Discard changes leaves', () => {
    editForm();
    fireEvent.change(screen.getByDisplayValue('Internal Workshop'), { target: { value: 'Renamed' } });
    fireEvent.click(screen.getByRole('button', { name: /^cancel$/i }));
    expect(pushMock).not.toHaveBeenCalled();
    expect(screen.getByRole('dialog', { name: 'Discard your changes?' })).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: 'Keep editing' }));
    expect(screen.queryByRole('dialog')).toBeNull();
    expect(pushMock).not.toHaveBeenCalled();
    expect(screen.getByDisplayValue('Renamed')).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: /^cancel$/i }));
    fireEvent.click(screen.getByRole('button', { name: 'Discard changes' }));
    expect(pushMock).toHaveBeenCalledWith(`/events/${EDIT_ID}/details`);
  });

  it('edit: Escape on the dialog keeps the changes', () => {
    editForm();
    fireEvent.change(screen.getByDisplayValue('Internal Workshop'), { target: { value: 'Renamed' } });
    fireEvent.click(screen.getByRole('button', { name: /^cancel$/i }));
    fireEvent.keyDown(document, { key: 'Escape' });
    expect(screen.queryByRole('dialog')).toBeNull();
    expect(pushMock).not.toHaveBeenCalled();
  });

  it('edit: changing a value back to what it was leaves without asking', () => {
    editForm();
    const title = screen.getByDisplayValue('Internal Workshop');
    fireEvent.change(title, { target: { value: 'Renamed' } });
    fireEvent.change(title, { target: { value: 'Internal Workshop' } });
    fireEvent.click(screen.getByRole('button', { name: /^cancel$/i }));
    expect(screen.queryByRole('dialog')).toBeNull();
    expect(pushMock).toHaveBeenCalledWith(`/events/${EDIT_ID}/details`);
  });

  it('create: a typed name opens the dialog; Discard changes goes to the dashboard', () => {
    render(<NewEventForm {...createBase} submit={okSubmit()} />);
    fireEvent.change(screen.getByPlaceholderText('e.g. Annual cardiology update'), { target: { value: 'Half done' } });
    fireEvent.click(screen.getByRole('button', { name: /^cancel$/i }));
    expect(pushMock).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole('button', { name: 'Discard changes' }));
    expect(pushMock).toHaveBeenCalledWith('/dashboard');
  });
});

describe('NewEventForm: Venue is marked required like its sibling fields', () => {
  it('shows the required asterisk on the Venue label', () => {
    render(<NewEventForm {...createBase} submit={okSubmit()} />);
    expect(screen.getByText('Venue').querySelector('[aria-label="required"]')).not.toBeNull();
  });
});

// Ivan 2026-11-27, pick 1C: on a phone the progress block is a slim bar that says what still blocks a save.
describe('NewEventForm: progress bar and ticks', () => {
  const strip = () => screen.getByRole('list', { name: 'Form progress' });
  const phoneBar = () => screen.getByRole('group', { name: 'Form progress' });
  const ticks = () => strip().querySelectorAll('svg.lucide-check').length;
  const edit = (extra: Partial<typeof initialEvent> & Record<string, unknown> = {}, blocks: InitialBlock[] = []) =>
    render(
      <NewEventForm
        mode="edit"
        eventId="11111111-2222-4333-8444-555555555555"
        initialEvent={{ ...initialEvent, ...extra }}
        initialBlocks={blocks}
        submit={vi.fn(async () => ({ ok: true as const }))}
      />,
    );

  it('ticks no section on an empty form, optional ones included', () => {
    render(<NewEventForm mode="create" cpdBodies={[]} cpdBodiesUnavailable={false} submit={vi.fn()} />);
    expect(ticks()).toBe(0);
    expect(within(phoneBar()).getByText('0 of 2 required')).toBeInTheDocument();
    expect(within(phoneBar()).getByRole('button', { name: 'Go to Basics' })).toBeInTheDocument();
  });

  it('names the next required section and scrolls to it', () => {
    const scrolled: string[] = [];
    const original = Element.prototype.scrollIntoView;
    Element.prototype.scrollIntoView = function (this: Element) {
      scrolled.push(this.querySelector('h2')?.textContent ?? '');
    };
    try {
      render(<NewEventForm mode="create" cpdBodies={[]} cpdBodiesUnavailable={false} submit={vi.fn()} />);
      fireEvent.change(screen.getByPlaceholderText('e.g. Annual cardiology update'), { target: { value: 'Update' } });
      expect(within(phoneBar()).getByText('1 of 2 required')).toBeInTheDocument();
      fireEvent.click(within(phoneBar()).getByRole('button', { name: 'Go to Date & venue' }));
      expect(scrolled).toHaveLength(1);
      expect(scrolled[0]).toContain('Date & venue');
    } finally {
      Element.prototype.scrollIntoView = original;
    }
  });

  it('drops the Go button when both required sections are done', () => {
    edit();
    expect(within(phoneBar()).getByText('2 of 2 required')).toBeInTheDocument();
    expect(within(phoneBar()).queryByRole('button')).toBeNull();
    expect(ticks()).toBe(2);
  });

  it('ticks an optional section once it is filled', () => {
    edit(
      { hero_image_url: 'https://example.test/hero.png', registration_close_at: buildIso(EVENT_DATE, '08:00'), checkin_modes: { staff: true, self_serve: true } },
      initialBlocks,
    );
    expect(ticks()).toBe(6);
  });
});

// Walk r5 (pick 5A): "partner.example" came back as "hosted_by.0.url" with two messages, and no field was marked.
describe('NewEventForm: a partner link that is not a web address', () => {
  it('says which link in plain words, marks the field, and sends nothing until it is fixed', async () => {
    const submit = vi.fn(async () => ({ ok: true as const }));
    render(
      <NewEventForm
        mode="edit"
        eventId="11111111-2222-4333-8444-555555555555"
        initialEvent={{
          ...initialEvent,
          hosted_by: [{ name: 'Good Host', url: 'https://good.example' }, { name: 'Bad Host', url: 'partner.example' }],
          organized_by: [{ name: 'Bad Organizer', url: 'ftp://files.example' }],
        }}
        initialBlocks={initialBlocks}
        submit={submit}
      />,
    );
    const bad = screen.getByRole('textbox', { name: 'Hosted by 2 URL' });
    expect(bad).not.toHaveAttribute('aria-invalid');

    fireEvent.click(screen.getByRole('button', { name: /save changes/i }));

    expect(screen.getByRole('alert')).toHaveTextContent(
      'Hosted by 2 link: enter a full web address that starts with https:// or http://.',
    );
    expect(bad).toHaveAttribute('aria-invalid', 'true');
    expect(bad).toHaveAccessibleDescription('Enter a full web address that starts with https:// or http://.');
    expect(screen.getByRole('textbox', { name: 'Organised by 1 URL' })).toHaveAttribute('aria-invalid', 'true');
    expect(screen.getByRole('textbox', { name: 'Hosted by 1 URL' })).not.toHaveAttribute('aria-invalid');
    expect(submit).not.toHaveBeenCalled();

    fireEvent.change(bad, { target: { value: 'https://bad.example' } });
    expect(bad).not.toHaveAttribute('aria-invalid');
    fireEvent.click(screen.getByRole('button', { name: /save changes/i }));
    expect(screen.getByRole('alert')).toHaveTextContent(/^.*Organised by 1 link:/);
    fireEvent.change(screen.getByRole('textbox', { name: 'Organised by 1 URL' }), { target: { value: '' } });
    fireEvent.click(screen.getByRole('button', { name: /save changes/i }));
    await waitFor(() => expect(submit).toHaveBeenCalledOnce());
  });
});

// Review pick 2A, 2026-11-30: a long link was told it needs https, the page stayed by Save, a nameless link was dropped.
describe('NewEventForm: partner link refusals', () => {
  const withHost = (host: { name: string; url: string }, submit = vi.fn(async () => ({ ok: true as const }))) => {
    render(
      <NewEventForm
        mode="edit"
        eventId="11111111-2222-4333-8444-555555555555"
        initialEvent={{ ...initialEvent, hosted_by: [host] }}
        initialBlocks={initialBlocks}
        submit={submit}
      />,
    );
    return { submit, url: screen.getByRole('textbox', { name: 'Hosted by 1 URL' }) };
  };
  const save = () => fireEvent.click(screen.getByRole('button', { name: /save changes/i }));

  it('moves to the bad field, and the message clears when the field is edited', async () => {
    const { url } = withHost({ name: 'Bad Host', url: 'partner.example' });
    save();
    await waitFor(() => expect(url).toHaveFocus());
    fireEvent.change(url, { target: { value: 'partner.exampl' } });
    expect(screen.queryByRole('alert')).toBeNull();
    expect(url).not.toHaveAttribute('aria-invalid');
  });

  it('says a long link is too long, not that it needs https', () => {
    const { url, submit } = withHost({ name: 'Long Host', url: 'https://partner.example/' + 'a'.repeat(500) });
    save();
    expect(screen.getByRole('alert')).toHaveTextContent('Hosted by 1 link: use a web address of 500 characters or fewer.');
    expect(url).toHaveAccessibleDescription('Use a web address of 500 characters or fewer.');
    expect(submit).not.toHaveBeenCalled();
  });

  it('refuses a link with no partner name instead of dropping it', async () => {
    const { url, submit } = withHost({ name: '', url: 'https://partner.example' });
    save();
    expect(screen.getByRole('alert')).toHaveTextContent('Hosted by 1 link: add a name for this link, or clear the link.');
    expect(url).toHaveAccessibleDescription('Add a name for this link, or clear the link.');
    expect(submit).not.toHaveBeenCalled();
    fireEvent.change(url, { target: { value: '' } });
    save();
    await waitFor(() => expect(submit).toHaveBeenCalledOnce());
  });
});
