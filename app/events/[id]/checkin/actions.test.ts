// Runtime Contract invariant 1 — "a credit failure must NEVER change the
// attendance outcome" — had no regression guard until this file. The whole CPD
// issuance build is arranged around that invariant, and it was held up by two
// hand-written try/catch blocks with nothing asserting them.
//
// That gap already let a real defect through: `supabaseAdmin()` was constructed
// OUTSIDE the try. It reads process.env with non-null assertions, so on a
// misconfigured deploy (missing SUPABASE_SERVICE_ROLE_KEY) it throws — AFTER
// mark_attended has already committed. The staff member would see a generic
// error for a check-in that actually succeeded, and a rescan would say "Already
// attended." That is the response inversion the invariant forbids.
import { vi, describe, it, expect, beforeEach } from 'vitest';

vi.mock('server-only', () => ({}));

const { MockNotAuthorizedError } = vi.hoisted(() => ({
  MockNotAuthorizedError: class NotAuthorizedError extends Error {},
}));
vi.mock('@/lib/auth', () => ({
  NotAuthorizedError: MockNotAuthorizedError,
  canCheckIn: (role: string) => ['organiser_admin', 'organiser_member', 'eventar_staff'].includes(role),
  requireStaff: vi.fn(async () => ({
    id: 'staff-1',
    email: 'operator@example.test',
    role: 'organiser_admin',
    full_name: 'Test Operator',
  })),
}));

vi.mock('next/cache', () => ({ revalidatePath: vi.fn() }));

const EVENT_ID = '11111111-2222-4333-8444-555555555555';
let checkinResult = 'ok';
let rpcError: { code: string; message: string } | null = null;
const markAttendedRow = {
  get result() {
    return checkinResult;
  },
  event_id: EVENT_ID,
  registration_id: 'reg-1',
  full_name: 'Test Attendee',
  event_title: 'Test Event',
};

vi.mock('@/lib/supabase/server', () => ({
  supabaseServer: vi.fn(async () => ({
    rpc: async () => ({ data: [markAttendedRow], error: rpcError }),
    auth: { getUser: async () => ({ data: { user: { id: 'auth-user-1' } } }) },
  })),
}));

// The failure modes we need to simulate live here: a throwing client factory
// (the real I1 bug) and a rejecting award call.
let adminThrows = false;
vi.mock('@/lib/supabase/admin', () => ({
  supabaseAdmin: () => {
    if (adminThrows) throw new Error('supabaseUrl is required');
    return {};
  },
}));

let awardRejects = false;
let awardOutcomes: Array<{ bodyId: string | null; status: string; reason?: string }> = [
  { bodyId: 'body-1', status: 'issued' },
];
const awardMock = vi.fn(async () => {
  if (awardRejects) throw new Error('credit issuance exploded');
  return awardOutcomes;
});
vi.mock('@/lib/cpd/awardAttendanceCredit', () => ({
  awardAttendanceCredit: (...args: unknown[]) => awardMock(...(args as [])),
}));

import { markAttended } from './actions';
import { requireStaff } from '@/lib/auth';

const SUCCESS_BASE = {
  ok: true as const,
  registration: {
    id: 'reg-1',
    full_name: 'Test Attendee',
    event_id: EVENT_ID,
    event_title: 'Test Event',
  },
};

describe('markAttended — attendance stays authoritative when credit fails', () => {
  beforeEach(() => {
    adminThrows = false;
    awardRejects = false;
    checkinResult = 'ok';
    awardOutcomes = [{ bodyId: 'body-1', status: 'issued' }];
    awardMock.mockClear();
  });

  it('returns the attendance success payload when the credit is issued', async () => {
    const res = await markAttended('WK-ABC234', 'qr');
    expect(res).toMatchObject(SUCCESS_BASE);
    if (!('ok' in res) || !res.ok) throw new Error('expected ok');
    expect(res.credit?.anyIssued).toBe(true);
    expect(res.credit?.lines).toContain('CPD credit issued');
    expect(awardMock).toHaveBeenCalledTimes(1);
  });

  it('returns the SAME attendance payload when the award call rejects', async () => {
    awardRejects = true;
    const res = await markAttended('WK-ABC234', 'qr');
    expect(res).toMatchObject(SUCCESS_BASE);
    if (!('ok' in res) || !res.ok) throw new Error('expected ok');
    // Credit summary reports the failure; attendance branch is still ok.
    expect(res.credit?.allSkipped).toBe(true);
    expect(res.credit?.lines.some((l) => l.includes('reconcile'))).toBe(true);
  });

  it('returns the SAME attendance payload when the admin client itself throws (the I1 regression)', async () => {
    adminThrows = true;
    // Pre-fix this rejected, inverting the response for an already-committed
    // check-in. The award is never reached, so nothing should have been called.
    const res = await markAttended('WK-ABC234', 'qr');
    expect(res).toMatchObject(SUCCESS_BASE);
    expect(awardMock).not.toHaveBeenCalled();
  });

  it('surfaces no_licence as an explicit credit line without failing attendance', async () => {
    awardOutcomes = [{ bodyId: 'body-1', status: 'skipped', reason: 'no_licence' }];
    const res = await markAttended('WK-ABC234', 'qr');
    expect(res).toMatchObject(SUCCESS_BASE);
    if (!('ok' in res) || !res.ok) throw new Error('expected ok');
    expect(res.credit?.allSkipped).toBe(true);
    // Copy tightened 2026-08-29 (Stage B4 broadened F4 to accept declared
    // OR verified — the old "no verified licence" line was inaccurate).
    expect(res.credit?.lines.some((l) => l.includes('no licence for this body'))).toBe(true);
  });

  it('gives no_matching_occurrence its own message, distinct from the generic default', async () => {
    checkinResult = 'no_matching_occurrence';
    const res = await markAttended('WK-ABC234', 'qr');
    expect(res).toEqual({ error: 'No matching session for this check-in time — check the event schedule.' });
    expect(res).not.toEqual({ error: 'Code not recognised.' });
    expect(awardMock).not.toHaveBeenCalled();
  });

  // DB-02: mark_attended refuses outside the live window with these two results; the desk must say which.
  it.each([
    ['not_open_yet', 'Check-in has not opened yet. It opens 60 minutes before the event starts.'],
    ['closed', 'Check-in is closed. This event has ended.'],
  ])('maps %s to its own message and awards nothing', async (result, message) => {
    checkinResult = result;
    const res = await markAttended('WK-ABC234', 'qr');
    expect(res).toEqual({ error: message });
    expect(res).not.toEqual({ error: 'Code not recognised.' });
    expect(awardMock).not.toHaveBeenCalled();
  });

  it('passes the staff auth user id as actorId, not the staff row id', async () => {
    await markAttended('WK-ABC234', 'qr');
    // credit_ledger.actor_id references public.users(id); staff.id is an
    // unrelated uuid, so passing it would raise 23503 and cost the credit.
    expect(awardMock).toHaveBeenCalledWith(
      expect.anything(),
      expect.objectContaining({ actorId: 'auth-user-1' }),
    );
  });
});

// Decision 1 (Ivan, 2026-10-15): a server-side sign-out mid-event (the §4 abuse
// tier, or another device) must come back as a message. It used to throw, which
// froze the manual-code dialog and made QR scans and row buttons do nothing.
describe('markAttended — signed out mid-event', () => {
  it('returns the signed-out message instead of throwing', async () => {
    vi.mocked(requireStaff).mockRejectedValueOnce(new MockNotAuthorizedError('no session'));
    await expect(markAttended('ABC-1234', 'qr')).resolves.toEqual({
      error: "You have been signed out. This check-in was not saved. Log in again to continue.",
    });
  });

  it('any other failure still throws (not masked as signed out)', async () => {
    vi.mocked(requireStaff).mockRejectedValueOnce(new Error('staff read failed'));
    await expect(markAttended('ABC-1234', 'qr')).rejects.toThrow('staff read failed');
  });
});

// RV-FINAL F2: a body_admin scan reached mark_attended, which refuses the role with 42501, and the action threw (HTTP 500).
describe('markAttended — role refused by the database', () => {
  beforeEach(() => {
    rpcError = null;
  });

  // The database raises the same 42501 ("not active staff in <roles>") for a wrong role and for a suspended or
  // removed staff row, so the message cannot tell them apart. The action knows the role it just read: only a role
  // that cannot check in gets the role message.
  it('a role that cannot check in: the 42501 becomes the role message instead of a throw', async () => {
    vi.mocked(requireStaff).mockResolvedValueOnce({ id: 'staff-2', email: 'a@example.test', role: 'body_admin', full_name: 'Body Admin' } as never);
    rpcError = { code: '42501', message: 'require_active_staff: caller is not active staff in {organiser_admin,organiser_member,eventar_staff}' };
    await expect(markAttended('WK-ABC234', 'qr')).resolves.toEqual({
      error: 'Your role cannot check people in. Ask an organizer admin, organizer member or body admin.',
    });
  });

  it('a role that CAN check in but is still refused (suspended or removed row): neutral message, not a role claim', async () => {
    rpcError = { code: '42501', message: 'require_active_staff: caller is not active staff in {organiser_admin,organiser_member,eventar_staff}' };
    await expect(markAttended('WK-ABC234', 'qr')).resolves.toEqual({
      error: 'You cannot check people in on this event.',
    });
  });

  it('any other RPC error still throws (not masked as a role problem)', async () => {
    rpcError = { code: '57014', message: 'timeout' };
    await expect(markAttended('WK-ABC234', 'qr')).rejects.toMatchObject({ code: '57014' });
  });
});

// Backtest MINOR: a hand-built method reached the database check constraint and came back as an HTTP 500.
describe('markAttended: method', () => {
  beforeEach(() => {
    rpcError = null;
  });

  it('refuses a method that is neither qr nor manual with a sentence, before the database is asked', async () => {
    // If validation did not run first, the RPC error below would be thrown instead of this sentence being returned.
    rpcError = { code: '23514', message: 'check_in_method_check' };
    await expect(markAttended('WK-ABC234', 'carrier-pigeon' as never)).resolves.toEqual({ error: 'Invalid check-in request.' });
  });
});

// Backtest MINOR: a check-in racing an email edit on the same registration row was a deadlock (40P01) and an HTTP 500.
describe('markAttended: a collision with another change', () => {
  beforeEach(() => {
    rpcError = null;
  });

  it.each(['40P01', '40001'])('%s becomes a plain sentence instead of a throw', async (code) => {
    rpcError = { code, message: 'deadlock detected' };
    await expect(markAttended('WK-ABC234', 'qr')).resolves.toEqual({ error: 'That check-in collided with another change. Try again.' });
  });
});
