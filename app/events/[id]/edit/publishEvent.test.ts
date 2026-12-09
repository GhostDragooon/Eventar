import { vi } from 'vitest';
vi.mock('server-only', () => ({}));

const { revalidatePath } = vi.hoisted(() => ({ revalidatePath: vi.fn() }));
vi.mock('next/cache', () => ({ revalidatePath }));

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

const { rpc, maybeSingle } = vi.hoisted(() => ({ rpc: vi.fn(), maybeSingle: vi.fn() }));
const eventRow = { select: () => ({ eq: () => ({ maybeSingle }) }) };
vi.mock('@/lib/supabase/server', () => ({ supabaseServer: async () => ({ rpc, from: () => eventRow }) }));
// The rest of actions.ts (QR, CSV export) is not under test here.
vi.mock('@/lib/supabase/admin', () => ({ supabaseAdmin: vi.fn() }));
vi.mock('@/lib/qr', () => ({ buildEventQrPng: vi.fn() }));
vi.mock('@/lib/origin', () => ({ getRequestOrigin: vi.fn() }));

import { beforeEach, describe, expect, it } from 'vitest';
import { publishEvent } from './actions';
import { EVENT_DATE_PAST_PUBLISH } from '@/app/events/new/schema';

const EVENT_ID = '11111111-2222-4333-8444-555555555555';

beforeEach(() => {
  mockRole = 'organiser_member';
  rpc.mockReset().mockResolvedValue({ data: null, error: null });
  // Fixed clock: 9 Dec 2026 noon UTC. Default row is a future draft, so the date check passes.
  vi.useFakeTimers({ toFake: ['Date'] });
  vi.setSystemTime(new Date('2026-12-09T12:00:00Z'));
  maybeSingle.mockReset().mockResolvedValue({ data: { start_time: '2026-12-20T02:00:00Z', timezone: 'Asia/Hong_Kong' }, error: null });
  revalidatePath.mockClear();
});

// P2a (finding D, 2026-10-01): a refusal used to be thrown, which ended on the
// public crash page. Expected refusals are now a result the draft card shows
// inline; only an unexpected database failure still throws.
describe('publishEvent', () => {
  it.each(['body_admin', 'auditor'] as const)('%s is refused with a plain reason, before the database is asked', async (role) => {
    mockRole = role;
    await expect(publishEvent(EVENT_ID)).resolves.toEqual({
      error: expect.stringMatching(/cannot publish events\. Ask an organizer admin to publish this draft/i),
    });
    expect(rpc).not.toHaveBeenCalled();
    expect(revalidatePath).not.toHaveBeenCalled();
  });

  it.each(['organiser_admin', 'organiser_member', 'eventar_staff'] as const)('%s publishes: the RPC carries the caller as actor and the three pages are revalidated', async (role) => {
    mockRole = role;
    await expect(publishEvent(EVENT_ID)).resolves.toEqual({ ok: true });
    expect(rpc).toHaveBeenCalledWith('publish_event', { p_event_id: EVENT_ID, p_actor_override: 'staff-1' });
    expect(revalidatePath.mock.calls.map((c) => c[0])).toEqual([`/events/${EVENT_ID}/edit`, `/events/${EVENT_ID}`, '/dashboard']);
  });

  it('a 42501 from the database comes back as a result, not a crash, and revalidates nothing', async () => {
    rpc.mockResolvedValue({ data: null, error: { code: '42501', message: "publish_event: event x not found or not in caller’s organisation" } });
    await expect(publishEvent(EVENT_ID)).resolves.toEqual({ error: 'Cannot publish: event not found or not in your organisation.' });
    expect(revalidatePath).not.toHaveBeenCalled();
  });

  it('explains when the event is no longer an active draft', async () => {
    rpc.mockResolvedValue({ data: null, error: { code: '22023', message: 'publish_event: only an active draft can be published' } });
    await expect(publishEvent(EVENT_ID)).resolves.toEqual({
      error: "This event cannot be published because it is no longer a current draft. It may have been cancelled or deleted.",
      stale: true,
    });
    // Plain words, not the database's vocabulary.
    expect(JSON.stringify(await publishEvent(EVENT_ID))).not.toMatch(/active draft/i);
    expect(revalidatePath).not.toHaveBeenCalled();
  });

  it('an unexpected database failure still throws, so it is never reported as a refusal or as success', async () => {
    rpc.mockResolvedValue({ data: null, error: { code: '57014', message: 'canceling statement due to statement timeout' } });
    await expect(publishEvent(EVENT_ID)).rejects.toMatchObject({ code: '57014' });
    expect(revalidatePath).not.toHaveBeenCalled();
  });

  describe('past dates', () => {
    it('refuses a draft whose day is before today at the venue, and never calls the RPC', async () => {
      maybeSingle.mockResolvedValue({ data: { start_time: '2026-12-08T02:00:00Z', timezone: 'Asia/Hong_Kong' }, error: null });
      await expect(publishEvent(EVENT_ID)).resolves.toEqual({ error: EVENT_DATE_PAST_PUBLISH });
      expect(rpc).not.toHaveBeenCalled();
      expect(revalidatePath).not.toHaveBeenCalled();
    });

    it('allows a draft that starts earlier today at the venue', async () => {
      // 9 Dec 00:30 HKT is 8 Dec 16:30Z: past by the clock, same venue day.
      maybeSingle.mockResolvedValue({ data: { start_time: '2026-12-08T16:30:00Z', timezone: 'Asia/Hong_Kong' }, error: null });
      await expect(publishEvent(EVENT_ID)).resolves.toEqual({ ok: true });
    });

    it('leaves the refusal to the RPC when the row is not visible to the caller', async () => {
      maybeSingle.mockResolvedValue({ data: null, error: null });
      await publishEvent(EVENT_ID);
      expect(rpc).toHaveBeenCalledOnce();
    });
  });
});
