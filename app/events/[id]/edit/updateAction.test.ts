import { vi } from 'vitest';
vi.mock('server-only', () => ({}));

// requireStaff is gated by hard rule #3; mock it per the speakerActions.test.ts
// pattern so we can assert it runs (and propagates rejection) first.
const requireStaffMock = vi.fn(async () => ({
  id: 's-1',
  email: 'a@b.com',
  role: 'organiser_member' as string,
  organisation_id: 'org-1' as string | null,
}));
// canWriteEvent stays real (Q51).
vi.mock('@/lib/auth', async (orig) => ({
  ...(await orig<typeof import('@/lib/auth')>()),
  requireStaff: () => requireStaffMock(),
}));

const revalidatePathMock = vi.fn();
vi.mock('next/cache', () => ({
  revalidatePath: (path: string) => revalidatePathMock(path),
}));

// ---- mock supabase ----------------------------------------------------------
// updateEvent writes through the update_event_with_blocks RPC, which returns {event_id, block_ids} (block_ids in the
// order the blocks were sent). Every call is recorded for assertions.
let rpcCalls: Array<{ fn: string; params: Record<string, unknown> }> = [];
let mockRpcResult: { data: unknown; error: { message: string } | null } | null = null;

// `mockRpcResult` replaces the whole RPC result; null (the default) answers like the real RPC: the event id and the
// ids in the order sent, a block sent with an id keeps it and a new one gets `new-<index>`.
vi.mock('@/lib/supabase/server', () => ({
  supabaseServer: vi.fn(async () => ({
    rpc: async (fn: string, params: Record<string, unknown>) => {
      rpcCalls.push({ fn, params });
      if (mockRpcResult) return mockRpcResult;
      const sent = (params.blocks_input ?? []) as Array<{ id?: string }>;
      return { data: { event_id: params.event_id_input, block_ids: sent.map((b, i) => b.id ?? `new-${i}`) }, error: null };
    },
  })),
}));

// The in-code gate reads events.organisation_id and status via admin before the RPC
// (service-role contexts skip the RPC's own JWT-based check). Default: a draft in the
// mocked staff's organisation; tests flip mockEvent (null = no such event).
let mockEvent: { organisation_id: string; status: string; deleted_at: string | null; created_by?: string; start_time?: string } | null = { organisation_id: 'org-1', status: 'draft', deleted_at: null, created_by: 's-1', start_time: '2026-06-15T09:00:00.000Z' };
vi.mock('@/lib/supabase/admin', () => ({
  supabaseAdmin: vi.fn(() => ({
    from: (_table: string) => ({
      // Honours the column list, like PostgREST: a select that drops `status` or `organisation_id` returns
      // objects without them, so the gates see `undefined` and the tests below fail instead of passing blind.
      select: (cols: string) => ({
        eq: (_col: string, _val: string) => ({
          maybeSingle: async () => {
            if (mockEvent == null) return { data: null, error: null };
            const wanted = cols.split(',').map((c) => c.trim());
            const projected = Object.fromEntries(Object.entries(mockEvent).filter(([k]) => wanted.includes(k)));
            return { data: projected, error: null };
          },
        }),
      }),
    }),
  })),
}));

import { afterEach, beforeEach, describe, expect, it } from 'vitest';
import { updateEvent } from './updateAction';

const eventId = '11111111-2222-4333-8444-555555555555';

// Menlo Park — tzFromCoords (pure tz-lookup, deliberately NOT mocked) resolves
// these coordinates to America/Los_Angeles, so the test pins the real derived
// value rather than a mock echo.
const validEvent = {
  title: 'Internal Workshop',
  topic: 'Testing',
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
  max_attendees: 120,
};

const validBlock = {
  start_time: '2026-06-15T09:00:00.000Z',
  end_time: '2026-06-15T10:00:00.000Z',
  kind: 'workshop' as const,
  title: 'Intro',
  topics: [
    {
      title: 'Why test-first?',
      speaker_name: 'Jane Doe',
      speaker_credential: 'Sr. Engineer',
      speaker_affiliation: 'Acme Co',
    },
  ],
};

const at = (iso: string) => { vi.useFakeTimers({ toFake: ['Date'] }); vi.setSystemTime(new Date(iso)); };
afterEach(() => vi.useRealTimers());

beforeEach(() => {
  at('2026-06-01T00:00:00Z');
  mockEvent = { organisation_id: 'org-1', status: 'draft', deleted_at: null, created_by: 's-1', start_time: '2026-06-15T09:00:00.000Z' };
  requireStaffMock.mockClear();
  revalidatePathMock.mockClear();
  rpcCalls = [];
  mockRpcResult = null;
});

describe('updateEvent', () => {
  // Ivan's ruling 2026-10-23: the screens already say "Details cannot be edited after publishing yet", but the
  // server accepted an update to a published event from any colleague (and wrote no audit row). Gate it until P9b.
  it.each(['published', 'cancelled', 'completed'])('refuses an event whose status is %s without calling the RPC', async (status) => {
    mockEvent = { organisation_id: 'org-1', status, deleted_at: null, created_by: 's-1', start_time: '2026-06-15T09:00:00.000Z' };
    const result = await updateEvent(eventId, { event: validEvent, blocks: [validBlock] });
    expect(result).toEqual({ error: expect.stringMatching(/no longer a draft/i) });
    expect(rpcCalls).toHaveLength(0);
    expect(revalidatePathMock).not.toHaveBeenCalled();
  });

  it('refuses every role on a published event, the platform operator included', async () => {
    mockEvent = { organisation_id: 'org-1', status: 'published', deleted_at: null, created_by: 's-1', start_time: '2026-06-15T09:00:00.000Z' };
    requireStaffMock.mockResolvedValueOnce({ id: 's-9', email: 'op@x.com', role: 'eventar_staff', organisation_id: 'org-other' });
    const result = await updateEvent(eventId, { event: validEvent, blocks: [validBlock] });
    expect(result).toEqual({ error: expect.stringMatching(/no longer a draft/i) });
    expect(rpcCalls).toHaveLength(0);
  });

  it("refuses another organisation’s event before saying anything about its status", async () => {
    mockEvent = { organisation_id: 'org-2', status: 'published', deleted_at: null, created_by: 's-1', start_time: '2026-06-15T09:00:00.000Z' };
    const result = await updateEvent(eventId, { event: validEvent, blocks: [validBlock] });
    expect(result).toEqual({ error: 'You do not have access to this event.' });
    expect(rpcCalls).toHaveLength(0);
  });

  // The action lets the operator through; the live RPC refuses an eventar_staff caller from another organisation
  // with a clean 42501 (proved in tests/rls/event_agenda_integrity.rls.test.ts). This test pins the action's own
  // gate only: the RPC is mocked.
  it("lets the platform operator past the action’s own gate on another organisation’s draft", async () => {
    mockEvent = { organisation_id: 'org-2', status: 'draft', deleted_at: null, created_by: 's-1', start_time: '2026-06-15T09:00:00.000Z' };
    requireStaffMock.mockResolvedValueOnce({ id: 's-9', email: 'op@x.com', role: 'eventar_staff', organisation_id: 'org-other' });
    const result = await updateEvent(eventId, { event: validEvent, blocks: [validBlock] });
    expect(result).toEqual({ ok: true, blockIds: ['new-0'] });
    expect(rpcCalls).toHaveLength(1);
  });

  it('treats a soft-deleted draft as not found (the backtest saved one)', async () => {
    mockEvent = { organisation_id: 'org-1', status: 'draft', deleted_at: '2026-10-01T00:00:00.000Z', created_by: 's-1', start_time: '2026-06-15T09:00:00.000Z' };
    const result = await updateEvent(eventId, { event: validEvent, blocks: [validBlock] });
    expect(result).toEqual({ error: 'Event not found.' });
    expect(rpcCalls).toHaveLength(0);
  });

  it('says so when the event does not exist', async () => {
    mockEvent = null;
    const result = await updateEvent(eventId, { event: validEvent, blocks: [validBlock] });
    expect(result).toEqual({ error: 'Event not found.' });
    expect(rpcCalls).toHaveLength(0);
  });

  it('returns field errors and does not call the RPC on an invalid event payload', async () => {
    const result = await updateEvent(eventId, {
      event: { ...validEvent, title: '' },
      blocks: [validBlock],
    });
    expect(result).toHaveProperty('error');
    expect((result as { error: string }).error).toMatch(/title/);
    expect(rpcCalls).toHaveLength(0);
    expect(revalidatePathMock).not.toHaveBeenCalled();
  });

  it('returns block-prefixed field errors and does not call the RPC on an invalid block', async () => {
    const badBlock = { ...validBlock, end_time: '2026-06-15T08:00:00.000Z' };
    const result = await updateEvent(eventId, {
      event: validEvent,
      blocks: [badBlock],
    });
    expect(result).toHaveProperty('error');
    expect((result as { error: string }).error).toMatch(/block/i);
    expect(rpcCalls).toHaveLength(0);
  });

  it('rejects a non-uuid event id without calling the RPC', async () => {
    const result = await updateEvent('not-a-uuid', {
      event: validEvent,
      blocks: [validBlock],
    });
    expect(result).toHaveProperty('error');
    expect(rpcCalls).toHaveLength(0);
  });

  it('rejects a block that runs outside the event envelope', async () => {
    const outside = { ...validBlock, end_time: '2026-06-15T17:00:00.000Z' };
    const result = await updateEvent(eventId, {
      event: validEvent,
      blocks: [outside],
    });
    expect(result).toHaveProperty('error');
    expect((result as { error: string }).error).toMatch(/window/i);
    expect(rpcCalls).toHaveLength(0);
  });

  it('rejects a non-array blocks payload instead of silently wiping the agenda', async () => {
    // Full-replace semantics: coercing a malformed blocks payload to [] (the
    // create action's behavior) would delete every agenda block here. Rule 12:
    // reject, never silently destroy.
    const result = await updateEvent(eventId, {
      event: validEvent,
      blocks: undefined,
    });
    expect(result).toHaveProperty('error');
    expect(rpcCalls).toHaveLength(0);
  });

  it('calls the RPC with named params, derived timezone, complete payload, and no status key', async () => {
    const result = await updateEvent(eventId, {
      event: validEvent,
      blocks: [validBlock],
    });
    expect(result).toEqual({ ok: true, blockIds: ['new-0'] });
    expect(rpcCalls).toHaveLength(1);
    expect(rpcCalls[0].fn).toBe('update_event_with_blocks');

    const params = rpcCalls[0].params;
    expect(params.event_id_input).toBe(eventId);

    const eventInput = params.event_input as Record<string, unknown>;
    // Timezone derived server-side from the submitted coordinates — the form
    // sends no timezone control, and a stale client value must never win.
    expect(eventInput.timezone).toBe('America/Los_Angeles');
    // Absent status keeps the DB value (per the RPC contract); the edit form
    // does not manage lifecycle, so the action must never send the key.
    expect(eventInput).not.toHaveProperty('status');
    // Complete payload — absent nullable keys would overwrite to NULL.
    expect(eventInput).toMatchObject({
      title: 'Internal Workshop',
      topic: 'Testing',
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
      max_attendees: 120,
    });

    const blocksInput = params.blocks_input as Array<Record<string, unknown>>;
    expect(Array.isArray(blocksInput)).toBe(true);
    expect(blocksInput).toHaveLength(1);
    // Zod defaults fill the optional keys, so the jsonb payload is complete.
    expect(blocksInput[0]).toMatchObject({
      start_time: '2026-06-15T09:00:00.000Z',
      end_time: '2026-06-15T10:00:00.000Z',
      kind: 'workshop',
      title: 'Intro',
      host: '',
      notes: '',
      display_order: 0,
    });
  });

  it('forwards an enabled self-serve check-in mode to the RPC', async () => {
    const result = await updateEvent(eventId, {
      event: { ...validEvent, checkin_modes: { staff: true, self_serve: true } },
      blocks: [],
    });
    expect(result).toEqual({ ok: true, blockIds: [] });
    const eventInput = rpcCalls[0].params.event_input as Record<string, unknown>;
    expect(eventInput.checkin_modes).toEqual({ staff: true, self_serve: true });
  });

  it('sends the staff-only default when the payload omits checkin_modes', async () => {
    // Zod fills it, so event_input always carries the key. That matters because
    // this RPC is full-replace: a missing key would land as SQL NULL on a NOT
    // NULL column. The RPC coalesces to the current value as a second guard.
    const result = await updateEvent(eventId, { event: validEvent, blocks: [] });
    expect(result).toEqual({ ok: true, blockIds: [] });
    const eventInput = rpcCalls[0].params.event_input as Record<string, unknown>;
    expect(eventInput.checkin_modes).toEqual({ staff: true, self_serve: false });
  });

  it('rejects a malformed checkin_modes without calling the RPC', async () => {
    const result = await updateEvent(eventId, {
      event: { ...validEvent, checkin_modes: { staff: true, self_serve: 'yes' } },
      blocks: [],
    });
    expect(result).toHaveProperty('error');
    expect(rpcCalls).toHaveLength(0);
  });

  it('sends an empty array (never null) when the event has no blocks', async () => {
    const result = await updateEvent(eventId, { event: validEvent, blocks: [] });
    expect(result).toEqual({ ok: true, blockIds: [] });
    expect(rpcCalls).toHaveLength(1);
    expect(rpcCalls[0].params.blocks_input).toEqual([]);
  });

  it('surfaces an RPC error (non-owner raise) as a structured error without revalidating', async () => {
    mockRpcResult = {
      data: null,
      error: { message: `not the owner of event ${eventId}` },
    };
    const result = await updateEvent(eventId, {
      event: validEvent,
      blocks: [validBlock],
    });
    expect(result).toEqual({ error: `not the owner of event ${eventId}` });
    expect(revalidatePathMock).not.toHaveBeenCalled();
  });

  it('returns an error when the RPC reply has no ids (no silent success), and still refreshes the pages the call changed', async () => {
    mockRpcResult = { data: null, error: null };
    const result = await updateEvent(eventId, {
      event: validEvent,
      blocks: [validBlock],
    });
    expect(result).toHaveProperty('error');
    expect(revalidatePathMock).toHaveBeenCalledWith(`/events/${eventId}/edit`);
  });

  it('revalidates event, edit, details, and dashboard paths on success', async () => {
    const result = await updateEvent(eventId, {
      event: validEvent,
      blocks: [validBlock],
    });
    expect(result).toEqual({ ok: true, blockIds: ['new-0'] });
    expect(revalidatePathMock).toHaveBeenCalledWith(`/events/${eventId}`);
    expect(revalidatePathMock).toHaveBeenCalledWith(`/events/${eventId}/edit`);
    expect(revalidatePathMock).toHaveBeenCalledWith(`/events/${eventId}/details`);
    expect(revalidatePathMock).toHaveBeenCalledWith('/dashboard');
    expect(revalidatePathMock).toHaveBeenCalledTimes(4);
  });

  describe('agenda block ids (DB-04)', () => {
    const idA = 'aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa';
    const idB = 'bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb';
    const blockA = { ...validBlock, title: 'A', id: idA };
    const blockB = { ...validBlock, title: 'B', id: idB };

    it('sends the id of an existing block to the RPC and none for a new one', async () => {
      await updateEvent(eventId, { event: validEvent, blocks: [blockA, validBlock] });
      const sent = rpcCalls[0].params.blocks_input as Array<{ id?: string }>;
      expect(sent[0].id).toBe(idA);
      expect(sent[1].id).toBeUndefined();
    });

    it('returns the saved block ids in payload order, reordered and new blocks included', async () => {
      const result = await updateEvent(eventId, { event: validEvent, blocks: [blockB, blockA, validBlock] });
      expect(result).toEqual({ ok: true, blockIds: [idB, idA, 'new-2'] });
    });

    // Backtest M2: saved in start-time order. blockIds stay in PAYLOAD order (the client writes them back by the order
    // it sent), so a client that sends an unsorted payload still maps every id to the right block.
    describe('start-time order on save', () => {
      const at = (hhmm: string) => `2026-06-15T${hhmm}:00.000Z`;
      const late = { ...validBlock, title: 'Late', id: idA, start_time: at('13:00'), end_time: at('14:00') };
      const early = { ...validBlock, title: 'Early', id: idB, start_time: at('09:30'), end_time: at('10:30') };
      const mid = { ...validBlock, title: 'Mid', start_time: at('11:00'), end_time: at('12:00') }; // new: no id

      it('sends the blocks to the RPC ordered by start time', async () => {
        await updateEvent(eventId, { event: validEvent, blocks: [late, early, mid] });
        const sent = rpcCalls[0].params.blocks_input as Array<{ title: string }>;
        expect(sent.map((b) => b.title)).toEqual(['Early', 'Mid', 'Late']);
      });

      it('returns the ids in the order the blocks were SENT, not the order they were saved in', async () => {
        // saved: Early (idB), Mid (new-1), Late (idA). Payload: Late, Early, Mid.
        const result = await updateEvent(eventId, { event: validEvent, blocks: [late, early, mid] });
        expect(result).toEqual({ ok: true, blockIds: [idA, idB, 'new-1'] });
      });

      it('a payload already in start order returns the saved order unchanged', async () => {
        const result = await updateEvent(eventId, { event: validEvent, blocks: [early, mid, late] });
        expect(result).toEqual({ ok: true, blockIds: [idB, 'new-1', idA] });
      });

      it.each([undefined, ''])('a block with start_time %j is refused with a sentence and nothing is sent', async (start_time) => {
        const result = await updateEvent(eventId, { event: validEvent, blocks: [{ ...mid, start_time }] });
        expect(result).toEqual({ error: expect.stringContaining('Every agenda block needs a start time.') });
        expect(rpcCalls).toHaveLength(0);
      });
    });

    it('names a refused block by its title, not by its position in the start-sorted list', async () => {
      const result = await updateEvent(eventId, {
        event: validEvent,
        blocks: [validBlock, { ...validBlock, title: 'Late talk', start_time: '2026-06-15T11:00:00.000Z', end_time: '2026-06-15T10:30:00.000Z' }],
      });
      expect((result as { error: string }).error).toBe('Agenda block “Late talk” (end_time): Block end must be after start');
      expect(rpcCalls).toHaveLength(0);
    });

    it('rejects a block id that is not a uuid without calling the RPC', async () => {
      const result = await updateEvent(eventId, { event: validEvent, blocks: [{ ...validBlock, id: 'b1' }] });
      expect(result).toHaveProperty('error');
      expect(rpcCalls).toHaveLength(0);
    });

    it('refuses a reply whose block ids do not match the blocks sent, says the save went through, and refreshes the pages', async () => {
      mockRpcResult = { data: { event_id: eventId, block_ids: [idA] }, error: null };
      const result = await updateEvent(eventId, { event: validEvent, blocks: [blockA, blockB] });
      expect(result).toEqual({
        error: 'Your changes were saved, but the agenda could not be read back. Reload this page before saving again.',
      });
      // The RPC committed, so the pages must not keep serving the old agenda.
      expect(revalidatePathMock).toHaveBeenCalledWith(`/events/${eventId}/edit`);
    });

    it('turns the database window refusal into a sentence, not the raw database message', async () => {
      mockRpcResult = {
        data: null,
        error: { message: 'agenda_block_outside_event_window: block 0b1c2d3e-0000-4000-8000-000000000001 runs outside its event\'s start/end window' },
      };
      const result = await updateEvent(eventId, { event: validEvent, blocks: [blockA] });
      expect(result).toEqual({
        error: 'A block runs outside the event’s start/end window, so your changes were not saved. Check the agenda times and save again.',
      });
    });

    it('turns the RPC refusal for a non-draft event into the same sentence as the action gate', async () => {
      mockRpcResult = { data: null, error: { message: `event_not_draft: ${eventId} is published` } };
      const result = await updateEvent(eventId, { event: validEvent, blocks: [blockA] });
      expect(result).toEqual({
        error: 'This event is no longer a draft, so its details cannot be edited yet. Your changes were not saved.',
      });
    });

    it('says the agenda changed elsewhere when the RPC no longer knows a block id (a second tab removed it)', async () => {
      mockRpcResult = { data: null, error: { message: 'update_event_with_blocks: block 0b1c2d3e-0000-4000-8000-000000000001 is not part of event 5a6b7c8d-0000-4000-8000-000000000002' } };
      const result = await updateEvent(eventId, { event: validEvent, blocks: [] });
      expect(result).toEqual({ error: 'The agenda changed in another tab or window, so your changes were not saved. Reload this page and try again.' });
      expect(revalidatePathMock).not.toHaveBeenCalled();
    });

    it('names the block with survey answers when the RPC refuses to remove it', async () => {
      mockRpcResult = { data: null, error: { message: 'block_has_survey_answers: Opening keynote' } };
      const result = await updateEvent(eventId, { event: validEvent, blocks: [] });
      expect(result).toEqual({
        error: 'The block “Opening keynote” has survey answers, so it cannot be removed. Nothing was saved.',
      });
      expect(revalidatePathMock).not.toHaveBeenCalled();
    });
  });

  it('propagates requireStaff rejection before validation or RPC work', async () => {
    requireStaffMock.mockRejectedValueOnce(new Error('not authorized'));
    await expect(
      updateEvent(eventId, { event: validEvent, blocks: [validBlock] }),
    ).rejects.toThrow(/not authorized/);
    expect(rpcCalls).toHaveLength(0);
    expect(revalidatePathMock).not.toHaveBeenCalled();
  });
});

// Q51 (Ivan, 2026-11-07): within the organisation a member edits only its own events; body_admin and auditor none.
describe('updateEvent — Q51 event-writer rule', () => {
  it.each([
    ['organiser_member', 's-2', 'Only the organizer who created this event, or an organizer admin, can change it.'],
    ['body_admin', 's-1', "Your role cannot change events. Ask an organizer admin."],
    ['auditor', 's-1', "Your role cannot change events. Ask an organizer admin."],
  ])('%s (%s) is refused before the RPC', async (role, id, message) => {
    requireStaffMock.mockResolvedValueOnce({ id, email: 'a@b.com', role, organisation_id: 'org-1' });
    const result = await updateEvent(eventId, { event: validEvent, blocks: [validBlock] });
    expect(result).toEqual({ error: message });
    expect(rpcCalls).toEqual([]);
  });

  it('an organiser_admin may edit a colleague\'s draft', async () => {
    requireStaffMock.mockResolvedValueOnce({ id: 's-2', email: 'a@b.com', role: 'organiser_admin', organisation_id: 'org-1' });
    const result = await updateEvent(eventId, { event: validEvent, blocks: [validBlock] });
    expect(result).not.toEqual({ error: 'Only the organizer who created this event, or an organizer admin, can change it.' });
    expect(rpcCalls.length).toBe(1);
  });
});

// Organiser walk finding 7: moving a draft to a past day is refused; saving a draft whose day is already past is not.
describe('updateEvent — past dates', () => {
  it('refuses moving the event to a day before today at the venue', async () => {
    at('2026-06-20T20:00:00Z');
    const res = await updateEvent(eventId, { event: { ...validEvent, start_time: '2026-06-18T09:00:00.000Z', end_time: '2026-06-18T16:00:00.000Z' }, blocks: [] });
    expect(res).toEqual({ error: expect.stringMatching(/in the past/i) });
    expect(rpcCalls).toHaveLength(0);
  });

  it('still saves a draft whose day was already past when the date is not changed', async () => {
    at('2026-06-20T20:00:00Z');
    const res = await updateEvent(eventId, { event: validEvent, blocks: [] });
    expect(res).toMatchObject({ ok: true });
  });

  it('allows moving the event to a later day', async () => {
    at('2026-06-20T20:00:00Z');
    const res = await updateEvent(eventId, { event: { ...validEvent, start_time: '2026-06-25T09:00:00.000Z', end_time: '2026-06-25T16:00:00.000Z' }, blocks: [] });
    expect(res).toMatchObject({ ok: true });
  });
});
