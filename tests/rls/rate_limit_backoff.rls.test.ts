// Ivan 2026-11-25: a log-in link is free 5 times, then each next try waits 1, 5, then 15 minutes.
// Migration 20261125130000.
import { randomUUID } from 'node:crypto';
import { afterAll, describe, expect, it } from 'vitest';
import { admin, createAnonClient, createTestUser, deleteTestUser } from '../helpers/clients';

// Many round trips per test: 5s is too tight when the whole suite runs beside it.
describe.skipIf(!process.env.RLS_TESTS)('rate_limit_backoff', { timeout: 30_000 }, () => {
  const keys: string[] = [];
  const newKey = () => {
    keys.push(`zz-backoff:${randomUUID()}`);
    return keys.at(-1)!;
  };
  afterAll(async () => {
    if (keys.length) await admin.from('rate_limits').delete().in('key', keys);
  });

  const attempt = async (key: string) => {
    const { data, error } = await admin.rpc('rate_limit_backoff', { p_key: key });
    expect(error).toBeNull();
    return data as { allowed: boolean; retry_after_ms: number };
  };
  /** Moves the last allowed try into the past, instead of waiting for real minutes. */
  const ago = async (key: string, seconds: number) => {
    const { error } = await admin.from('rate_limits').update({ window_start: new Date(Date.now() - seconds * 1000).toISOString() }).eq('key', key);
    expect(error).toBeNull();
  };
  const refusedFor = async (key: string, minutes: number) => {
    const r = await attempt(key);
    expect(r.allowed).toBe(false);
    expect(Math.ceil(r.retry_after_ms / 60_000)).toBe(minutes);
  };

  it('allows 5 tries, then waits 1, 5, 15 and 15 minutes', async () => {
    const key = newKey();
    for (let i = 0; i < 5; i++) expect((await attempt(key)).allowed).toBe(true);
    for (const [wait, minutes] of [[61, 1], [301, 5], [901, 15], [901, 15]] as const) {
      await refusedFor(key, minutes);
      await ago(key, wait);
      expect((await attempt(key)).allowed).toBe(true);
    }
  });

  it('does not lengthen or restart the wait when a refused caller keeps trying', async () => {
    const key = newKey();
    for (let i = 0; i < 5; i++) await attempt(key);
    await ago(key, 30);
    const first = await attempt(key);
    const second = await attempt(key);
    expect([first.allowed, second.allowed]).toEqual([false, false]);
    expect(first.retry_after_ms).toBeGreaterThan(25_000);
    // `ago` writes this machine's clock and the function reads the database's, so allow a second between them.
    expect(first.retry_after_ms).toBeLessThanOrEqual(31_000);
    expect(second.retry_after_ms).toBeLessThanOrEqual(first.retry_after_ms);
    await ago(key, 61);
    expect((await attempt(key)).allowed).toBe(true);
  });

  it('starts again after an hour without a try', async () => {
    const key = newKey();
    for (let i = 0; i < 5; i++) await attempt(key);
    await ago(key, 3601);
    for (let i = 0; i < 5; i++) expect((await attempt(key)).allowed).toBe(true);
    await refusedFor(key, 1);
  });

  it('lets exactly 5 of 12 simultaneous tries through', async () => {
    const key = newKey();
    const results = await Promise.all(Array.from({ length: 12 }, () => attempt(key)));
    expect(results.filter((r) => r.allowed)).toHaveLength(5);
  });

  it('is closed to anon and signed-in callers (42501)', async () => {
    const user = await createTestUser('backoff');
    try {
      for (const client of [createAnonClient(), user.client]) {
        const { error } = await client.rpc('rate_limit_backoff', { p_key: newKey() });
        expect(error?.code).toBe('42501');
      }
    } finally {
      await deleteTestUser(user);
    }
  });
});
