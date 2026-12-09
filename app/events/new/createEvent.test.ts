import { vi } from 'vitest';
vi.mock('server-only', () => ({}));
const { revalidatePath } = vi.hoisted(() => ({ revalidatePath: vi.fn() }));
vi.mock('next/cache', () => ({ revalidatePath }));

// redirect() throws in real Next; the stub does the same so "success" is observable.
const { redirectMock } = vi.hoisted(() => ({
  redirectMock: vi.fn((to: string) => {
    throw new Error(`NEXT_REDIRECT:${to}`);
  }),
}));
vi.mock('next/navigation', () => ({ redirect: redirectMock }));

type Role = 'organiser_admin' | 'organiser_member' | 'body_admin' | 'auditor' | 'eventar_staff';
let mockRole: Role = 'organiser_member';
// canPublishEvents stays REAL: the pre-check is the thing under test.
vi.mock('@/lib/auth', async (importOriginal) => ({
  ...(await importOriginal<typeof import('@/lib/auth')>()),
  requireStaff: vi.fn(async () => ({
    id: 'staff-1',
    email: 'organizer@example.com',
    role: mockRole,
    full_name: 'Org Aniser',
    organisation_id: 'org-1',
  })),
}));

const { rpc } = vi.hoisted(() => ({ rpc: vi.fn() }));
vi.mock('@/lib/supabase/server', () => ({ supabaseServer: async () => ({ rpc }) }));

import { afterEach, beforeEach, describe, expect, it } from 'vitest';
import { createEvent } from './actions';
import { CREATE_REFUSED } from '@/lib/lifecycle/eventLifecycle';

const event = {
  title: 'Internal Workshop',
  description: 'A test event',
  start_time: '2026-06-15T09:00:00.000Z',
  end_time: '2026-06-15T16:00:00.000Z',
  venue_name: 'Rosewood Sand Hill',
  venue_address: '2825 Sand Hill Rd',
  city: 'Menlo Park',
  region: 'California',
  country: 'United States',
  latitude: 37.4123,
  longitude: -122.2007,
};

const publishRefusal = /cannot publish events\. Nothing was saved\. Save a draft, then ask an organizer admin to publish it/i;

// The event is on 15 June 2026 at a Menlo Park venue. Only Date is faked, so promises still settle.
const at = (iso: string) => { vi.useFakeTimers({ toFake: ['Date'] }); vi.setSystemTime(new Date(iso)); };
afterEach(() => vi.useRealTimers());

beforeEach(() => {
  at('2026-06-01T00:00:00Z');
  mockRole = 'organiser_member';
  rpc.mockReset().mockResolvedValue({ data: 'event-123', error: null });
  redirectMock.mockClear();
  revalidatePath.mockClear();
});

// P2a (finding B3/B5): a role that may not publish used to be offered the button
// and end on the crash page; under review mode EVERY role was told "this account
// is not allowed". The refusal is now plain, explained, and made before the database.
describe('createEvent — publishing', () => {
  // Q51 (Ivan, 2026-11-07): body_admin and auditor are read-only, so they create nothing, draft or published.
  it.each(['body_admin', 'auditor'] as const)('%s asking to publish is refused as a read-only role and nothing is sent', async (role) => {
    mockRole = role;
    const res = await createEvent({ event, blocks: [], status: 'published' });
    expect(res).toEqual({ error: CREATE_REFUSED });
    expect(rpc).not.toHaveBeenCalled();
  });

  it.each(['organiser_admin', 'organiser_member', 'eventar_staff'] as const)('%s publishing reaches the RPC with status published and the caller as creator', async (role) => {
    mockRole = role;
    // Published lands on the details page in its Published, next steps state (UX-01 pick a1).
    await expect(createEvent({ event, blocks: [], status: 'published' })).rejects.toThrow('NEXT_REDIRECT:/events/event-123/details?published=1');
    expect(rpc).toHaveBeenCalledWith(
      'create_event_with_blocks',
      expect.objectContaining({ event_input: expect.objectContaining({ status: 'published', created_by: 'staff-1' }) }),
    );
  });

  // A saved draft lands on its edit page, which says "Draft saved" (UX-01 pick c1).
  it('saving a draft redirects to the draft page with the saved flag', async () => {
    await expect(createEvent({ event, blocks: [], status: 'draft' })).rejects.toThrow('NEXT_REDIRECT:/events/event-123/edit?saved=1');
  });

  it.each(['body_admin', 'auditor'] as const)('%s cannot save a draft either (Q51)', async (role) => {
    mockRole = role;
    expect(await createEvent({ event, blocks: [], status: 'draft' })).toEqual({ error: CREATE_REFUSED });
    expect(rpc).not.toHaveBeenCalled();
  });

  // The database stays the authority: if the role changed after the page loaded,
  // its refusal still arrives, in the same words, and never blames "this account".
  it('maps the database refusal (42501 on a publish) to the same plain reason', async () => {
    rpc.mockResolvedValue({ data: null, error: { code: '42501', message: 'require_active_staff: caller is not active staff' } });
    const res = await createEvent({ event, blocks: [], status: 'published' });
    expect(res).toEqual({ error: expect.stringMatching(publishRefusal) });
    expect(JSON.stringify(res)).not.toMatch(/this account|require_active_staff/i);
  });

  it('a 42501 on a DRAFT is not dressed up as a publish refusal', async () => {
    rpc.mockResolvedValue({ data: null, error: { code: '42501', message: 'something else' } });
    const res = await createEvent({ event, blocks: [], status: 'draft' });
    expect(res).toEqual({ error: 'Could not save the event. Try again.' });
  });
});

// The form links to the saved event when only the accreditation failed.
describe('createEvent — partial success', () => {
  it('returns the event id when the event saved but its accreditation did not', async () => {
    // Only organiser_admin and eventar_staff can set CPD accreditation. Use an
    // authorised role so this test reaches the post-save partial-success path.
    mockRole = 'organiser_admin';
    rpc.mockResolvedValueOnce({ data: 'event-123', error: null }).mockResolvedValueOnce({
      data: null,
      error: { code: '23514', details: null, message: 'cpd_hours out of range' },
    });
    const res = await createEvent({
      event,
      blocks: [],
      status: 'draft',
      cpd: { bodyId: '11111111-2222-4333-8444-555555555555', hours: 2 },
    });
    expect(res).toEqual({ error: expect.stringMatching(/event was saved, but/i), eventId: 'event-123' });
  });
});

const BODY = '11111111-2222-4333-8444-555555555555';
const accreditationRefusal = /cannot set accreditation\. Nothing was saved\. Remove the accreditation to continue, or ask an organizer admin/i;

// Dev-lens 2026-10-02 (MAJOR): set_event_cpd_config accepts only organiser_admin and
// eventar_staff, yet it runs AFTER the event exists. A member who chose an accrediting
// body and pressed Publish got a LIVE event, an error that said "saved" and blamed
// "this account", and re-enabled buttons: a second live event was one click away.
describe('createEvent: accreditation', () => {
  it('rejects malformed accreditation before creating or publishing an event', async () => {
    mockRole = 'organiser_admin';
    const res = await createEvent({
      event,
      blocks: [],
      status: 'published',
      cpd: { bodyId: null, hours: 2 },
    });
    expect(res).toEqual({ error: 'Choose the accrediting body and enter its CPD hours together, or leave both empty.' });
    expect(rpc).not.toHaveBeenCalled();
  });

  // Dev-lens round 2: "cpd hours: Too big: expected number to be <=24" reached the organiser,
  // and 0 printed two contradictory sentences. Plain words, one sentence, nothing written.
  it.each([25, 0, -1])('hours %s with a body is refused in plain words, with no zod text, before anything is written', async (hours) => {
    mockRole = 'organiser_admin';
    const res = await createEvent({ event, blocks: [], status: 'draft', cpd: { bodyId: BODY, hours } });
    expect(res).toEqual({ error: 'CPD hours must be more than 0 and at most 24.' });
    expect(JSON.stringify(res)).not.toMatch(/too big|expected|cpd hours:/i);
    expect(rpc).not.toHaveBeenCalled();
  });

  it.each(['organiser_member', 'body_admin', 'auditor'] as const)('%s choosing an accrediting body is refused before anything is written', async (role) => {
    mockRole = role;
    const res = await createEvent({ event, blocks: [], status: 'draft', cpd: { bodyId: BODY, hours: 2 } });
    // body_admin and auditor are stopped earlier, as read-only roles (Q51).
    expect(res).toEqual({ error: role === 'organiser_member' ? expect.stringMatching(accreditationRefusal) : CREATE_REFUSED });
    expect(rpc).not.toHaveBeenCalled();
  });

  it.each(['organiser_admin', 'eventar_staff'] as const)('%s may set accreditation: the create runs, then set_event_cpd_config with the caller as actor', async (role) => {
    mockRole = role;
    rpc.mockResolvedValueOnce({ data: 'event-123', error: null }).mockResolvedValueOnce({ data: null, error: null });
    await expect(createEvent({ event, blocks: [], status: 'draft', cpd: { bodyId: BODY, hours: 2 } })).rejects.toThrow('NEXT_REDIRECT:/events/event-123/edit?saved=1');
    expect(rpc.mock.calls.map((c) => c[0])).toEqual(['create_event_with_blocks', 'set_event_cpd_config']);
    expect(rpc).toHaveBeenLastCalledWith('set_event_cpd_config', {
      p_event_id: 'event-123',
      p_body_id: BODY,
      p_cpd_hours: 2,
      p_actor_override: 'staff-1',
    });
  });

  it('a member who sets no accreditation is unaffected, including an empty body', async () => {
    mockRole = 'organiser_member';
    await expect(createEvent({ event, blocks: [], status: 'published' })).rejects.toThrow('NEXT_REDIRECT');
    await expect(createEvent({ event, blocks: [], status: 'draft', cpd: { bodyId: null, hours: null } })).rejects.toThrow('NEXT_REDIRECT');
    expect(rpc.mock.calls.map((c) => c[0])).toEqual(['create_event_with_blocks', 'create_event_with_blocks']);
  });
});

// If the accreditation step still fails after the event exists (a body that has not
// authorised the organisation, a stale role), the message must say what is TRUE.
describe('createEvent: partial success says what happened', () => {
  async function partial(status: 'draft' | 'published', cpdErr: Record<string, unknown>) {
    mockRole = 'organiser_admin';
    rpc.mockResolvedValueOnce({ data: 'event-123', error: null }).mockResolvedValueOnce({ data: null, error: cpdErr });
    return createEvent({ event, blocks: [], status, cpd: { bodyId: BODY, hours: 2 } });
  }

  it('says PUBLISHED when the event is live, and SAVED for a draft', async () => {
    const body = { code: '42501', details: 'not_authorised_for_body', message: 'x' };
    expect(await partial('published', body)).toEqual({
      error: 'The event was published, but your organisation is not authorised by that accrediting body. Open it and set the accreditation there.',
      eventId: 'event-123',
    });
    rpc.mockReset();
    expect(await partial('draft', body)).toEqual({
      error: 'The event was saved, but your organisation is not authorised by that accrediting body. Open it and set the accreditation there.',
      eventId: 'event-123',
    });
  });

  it('a role refusal (the role changed after the page loaded) points at an organizer admin, never at "this account"', async () => {
    const res = await partial('published', { code: '42501', details: null, message: 'require_active_staff' });
    expect(res).toEqual({
      error: 'The event was published, but your role cannot set accreditation. Ask an organizer admin to add it from the event page.',
      eventId: 'event-123',
    });
    expect(JSON.stringify(res)).not.toMatch(/this account|require_active_staff/i);
  });

  it.each([
    [{ code: '23514', details: null, message: 'cpd_hours out of range' }, 'CPD hours must be between 0 and 24'],
    [{ code: 'XX000', details: null, message: 'boom' }, 'the accreditation could not be set'],
  ])('%j gives its own reason', async (cpdErr, reason) => {
    const res = await partial('draft', cpdErr);
    expect(res).toEqual({ error: `The event was saved, but ${reason}. Open it and set the accreditation there.`, eventId: 'event-123' });
  });
});


// Dev-lens round 2: the rewrite returned generic copy and logged nothing, so an admin had
// no status or code to correlate. Repo convention is console.error(tag, { code }), and
// hard rule 10 forbids anything that could carry PII.
describe('createEvent: server-side trace', () => {
  it('an unexpected accreditation failure is logged by code; the expected refusals are not', async () => {
    const log = vi.spyOn(console, 'error').mockImplementation(() => {});
    mockRole = 'organiser_admin';
    rpc.mockResolvedValueOnce({ data: 'event-123', error: null }).mockResolvedValueOnce({ data: null, error: { code: 'XX000', details: null, message: 'boom' }, status: 500 });
    await createEvent({ event, blocks: [], status: 'draft', cpd: { bodyId: BODY, hours: 2 } });
    expect(log).toHaveBeenCalledWith('[events/new] accreditation not set', { code: 'XX000' });
    log.mockClear();
    rpc.mockResolvedValueOnce({ data: 'event-123', error: null }).mockResolvedValueOnce({ data: null, error: { code: '42501', details: 'not_authorised_for_body', message: 'x' }, status: 403 });
    await createEvent({ event, blocks: [], status: 'draft', cpd: { bodyId: BODY, hours: 2 } });
    expect(log).not.toHaveBeenCalled();
    log.mockRestore();
  });
});

// Backtest M2 (Ivan's ruling 2026-11-02): the agenda is saved in start-time order. The form sorted; the action did
// not, so any other client saved display_order = whatever order it sent.
describe('createEvent: agenda saved in start-time order', () => {
  const at = (hhmm: string) => `2026-06-15T${hhmm}:00.000Z`;
  const block = (title: string, start: string, end: string) => ({ start_time: at(start), end_time: at(end), kind: 'lecture' as const, title });

  it('sends the blocks to the database ordered by start time, whatever order they arrived in', async () => {
    await expect(createEvent({ event, blocks: [block('Late', '13:00', '14:00'), block('Early', '09:30', '10:30'), block('Mid', '11:00', '12:00')], status: 'draft' })).rejects.toThrow('NEXT_REDIRECT');
    const sent = rpc.mock.calls[0]![1].blocks_input as Array<{ title: string }>;
    expect(sent.map((b) => b.title)).toEqual(['Early', 'Mid', 'Late']);
  });

  // create_event_with_blocks stores the client's display_order (update_event_with_blocks uses the array position), so
  // the action must overwrite it with the sorted index or a stale client's own numbers decide the stored order.
  it('overwrites a client-supplied display_order with the sorted position', async () => {
    const withOrder = (b: ReturnType<typeof block>, display_order: number) => ({ ...b, display_order });
    await expect(createEvent({ event, blocks: [withOrder(block('Late', '13:00', '14:00'), 0), withOrder(block('Early', '09:30', '10:30'), 1)], status: 'draft' })).rejects.toThrow('NEXT_REDIRECT');
    const sent = rpc.mock.calls[0]![1].blocks_input as Array<{ title: string; display_order: number }>;
    expect(sent.map((b) => [b.title, b.display_order])).toEqual([['Early', 0], ['Late', 1]]);
  });

  it('keeps arrival order for equal starts (stable)', async () => {
    await expect(createEvent({ event, blocks: [block('First', '09:00', '10:00'), block('Second', '09:00', '09:30')], status: 'draft' })).rejects.toThrow('NEXT_REDIRECT');
    const sent = rpc.mock.calls[0]![1].blocks_input as Array<{ title: string }>;
    expect(sent.map((b) => b.title)).toEqual(['First', 'Second']);
  });

  it('orders by the instant, not the text: 09:00:00Z and 09:00:00.500Z', async () => {
    const a = { ...block('Half', '09:00', '10:00'), start_time: '2026-06-15T09:00:00.500Z' };
    const b = { ...block('Whole', '09:00', '10:00'), start_time: '2026-06-15T09:00:00Z' };
    await expect(createEvent({ event, blocks: [a, b], status: 'draft' })).rejects.toThrow('NEXT_REDIRECT');
    const sent = rpc.mock.calls[0]![1].blocks_input as Array<{ title: string }>;
    expect(sent.map((x) => x.title)).toEqual(['Whole', 'Half']);
  });

  it('names a refused block by its title, not by its position in the start-sorted list', async () => {
    const res = await createEvent({ event, blocks: [block('Fine', '09:00', '10:00'), block('Late talk', '11:00', '10:30')], status: 'draft' });
    expect(res).toEqual({ error: 'Agenda block “Late talk” (end_time): Block end must be after start' });
    expect(rpc).not.toHaveBeenCalled();
  });

  it.each([undefined, ''])('a block with start_time %j is refused with a sentence and nothing is sent', async (start_time) => {
    const res = await createEvent({ event, blocks: [{ ...block('No start', '09:00', '10:00'), start_time }], status: 'draft' });
    expect(res).toEqual({ error: expect.stringContaining('Every agenda block needs a start time.') });
    expect(rpc).not.toHaveBeenCalled();
  });
});

// Organiser walk finding 7 (Ivan's pick a, 2026-12-09): a past event date was accepted and saved.
describe('createEvent — past dates', () => {
  it('refuses an event dated before today at the venue and sends nothing', async () => {
    at('2026-06-16T20:00:00Z');
    const res = await createEvent({ event, blocks: [] });
    expect(res).toEqual({ error: expect.stringMatching(/in the past/i) });
    expect(rpc).not.toHaveBeenCalled();
  });

  it('accepts today at the venue even when an earlier time has passed', async () => {
    at('2026-06-15T22:00:00Z');
    await expect(createEvent({ event, blocks: [] })).rejects.toThrow('NEXT_REDIRECT');
    expect(rpc).toHaveBeenCalled();
  });

  it('counts the day at the venue, not in Hong Kong: 16 June 10:00 in Hong Kong is still 15 June in Menlo Park', async () => {
    at('2026-06-16T02:00:00Z');
    await expect(createEvent({ event, blocks: [] })).rejects.toThrow('NEXT_REDIRECT');
  });
});
