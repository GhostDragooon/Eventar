// Audit M4: the invite link showed the database's own message.
import { afterEach, describe, expect, it, vi } from 'vitest';

const { rpc } = vi.hoisted(() => ({ rpc: vi.fn() }));
vi.mock('server-only', () => ({}));
vi.mock('@/lib/auth', async (orig) => ({
  ...(await orig<typeof import('@/lib/auth')>()),
  requireStaff: async () => ({ id: 's-1', email: 'a@x.test', role: 'organiser_admin', organisation_id: 'org-1' }),
}));
vi.mock('@/lib/supabase/server', () => ({ supabaseServer: async () => ({ rpc }) }));
vi.mock('@/lib/origin', () => ({ getRequestOrigin: async () => 'http://localhost:3100' }));

import { createInviteLink } from './actions';

afterEach(() => vi.restoreAllMocks());

describe('createInviteLink', () => {
  it('reports a database error in plain words and logs only its code', async () => {
    const log = vi.spyOn(console, 'error').mockImplementation(() => {});
    rpc.mockResolvedValue({ data: null, error: { code: '42501', message: 'permission denied for function create_invite_token' } });
    expect(await createInviteLink('organiser_member')).toEqual({ error: 'Could not create the invite link. Try again.' });
    expect(JSON.stringify(log.mock.calls)).toContain('42501');
    expect(JSON.stringify(log.mock.calls)).not.toContain('permission denied');
  });

  it('keeps the message for the invite cap', async () => {
    rpc.mockResolvedValue({ data: null, error: { code: 'P0001', message: 'too many active invites' } });
    expect(await createInviteLink('organiser_member')).toEqual({ error: 'Too many active invites (max 10). Wait for some to expire or be used.' });
  });
});
