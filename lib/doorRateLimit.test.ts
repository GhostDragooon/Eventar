// Audit M7 (2026-11-04): neither magic-link door had an app-level limit.
import { beforeEach, describe, expect, it, vi } from 'vitest';
vi.mock('server-only', () => ({}));

const { rateLimit, rateLimitBackoff, getClientIp } = vi.hoisted(() => ({ rateLimit: vi.fn(), rateLimitBackoff: vi.fn(), getClientIp: vi.fn() }));
vi.mock('./rateLimit', () => ({ rateLimit, rateLimitBackoff, getClientIp }));

import { magicLinkRefusal } from './doorRateLimit';

const ok = { allowed: true as const, remaining: 1, resetAt: new Date() };
const no = { allowed: false as const, retryAfterMs: 1000, firstRejection: true };

beforeEach(() => {
  getClientIp.mockReset().mockResolvedValue('203.0.113.7');
  rateLimit.mockReset().mockResolvedValue(ok);
  rateLimitBackoff.mockReset().mockResolvedValue({ allowed: true });
});

const wait = (ms: number) => ({ allowed: false as const, retryAfterMs: ms });
const copy = (n: string) => `Too many tries. Use the newest link in your inbox, or wait ${n}.`;

describe('magicLinkRefusal', () => {
  it('counts the address and the email, and never puts the email in a key', async () => {
    expect(await magicLinkRefusal('person@example.com')).toBeNull();
    expect(rateLimit.mock.calls[0][0]).toBe('magicLink.ip:203.0.113.7');
    const key = rateLimitBackoff.mock.calls[0][0] as string;
    expect(key).toMatch(/^magicLink\.wait:[0-9a-f]{64}$/);
    expect(key).not.toContain('person');
  });

  it('leaves room for a venue: attendees behind one network address sign in together', async () => {
    await magicLinkRefusal('person@example.com');
    expect(rateLimit.mock.calls[0][1]).toEqual({ windowMs: 60_000, max: 120 });
  });

  it('gives the same email the same bucket every time (callers lower-case it first)', async () => {
    await magicLinkRefusal('person@example.com');
    await magicLinkRefusal('person@example.com');
    expect(rateLimitBackoff.mock.calls[0][0]).toBe(rateLimitBackoff.mock.calls[1][0]);
  });

  // Review pick 1A, 2026-11-30: the wait belongs to one address from one network, so one network cannot lock the owner out.
  // The wait key for one address as seen from each client address in turn.
  const waitKeys = async (...ips: string[]) => {
    for (const ip of ips) {
      getClientIp.mockResolvedValue(ip);
      await magicLinkRefusal('person@example.com');
    }
    return rateLimitBackoff.mock.calls.map((c) => c[0] as string);
  };

  it('gives each IPv4 address its own wait, and stores no address beside the email', async () => {
    const [a, b] = await waitKeys('203.0.113.7', '203.0.113.8');
    expect(a).not.toBe(b);
    expect(a + b).not.toContain('203.0.113');
  });

  it('counts one IPv6 /64 as one network, however the address is written', async () => {
    const [a, b, c, other] = await waitKeys('2001:db8:1:2::1', '2001:0DB8:0001:0002:aaaa:bbbb:cccc:dddd', '2001:db8:1:2:ffff::', '2001:db8:1:3::1');
    expect(new Set([a, b, c]).size).toBe(1);
    expect(other).not.toBe(a);
  });

  it('keeps IPv4-mapped addresses apart', async () => {
    const [a, b] = await waitKeys('::ffff:203.0.113.7', '::ffff:203.0.113.8');
    expect(a).not.toBe(b);
  });

  it('caps one email at 20 an hour across networks, with no address in that key either', async () => {
    await magicLinkRefusal('person@example.com');
    const [key, opts] = rateLimit.mock.calls[1];
    expect(key).toMatch(/^magicLink\.email:[0-9a-f]{64}$/);
    expect(opts).toEqual({ windowMs: 3_600_000, max: 20 });
  });

  it('does not spend the email\u2019s hourly allowance on a try the network wait refuses', async () => {
    rateLimitBackoff.mockResolvedValueOnce(wait(60_000));
    await magicLinkRefusal('person@example.com');
    expect(rateLimit).toHaveBeenCalledTimes(1);
  });

  it('refuses when the email\u2019s hourly allowance is spent', async () => {
    rateLimit.mockResolvedValueOnce(ok).mockResolvedValueOnce(no);
    expect(await magicLinkRefusal('person@example.com')).toBe(copy('1 minute'));
  });

  it('refuses a flooding address without spending the email owner’s allowance', async () => {
    rateLimit.mockResolvedValueOnce(no);
    expect(await magicLinkRefusal('victim@example.com')).toBe(copy('1 minute'));
    expect(rateLimitBackoff).not.toHaveBeenCalled();
  });

  it.each([[59_000, '1 minute'], [60_000, '1 minute'], [300_000, '5 minutes'], [899_500, '15 minutes']])(
    'names the wait that is left (%i ms)',
    async (ms, text) => {
      rateLimitBackoff.mockResolvedValueOnce(wait(ms));
      expect(await magicLinkRefusal('person@example.com')).toBe(copy(text));
    },
  );
});
