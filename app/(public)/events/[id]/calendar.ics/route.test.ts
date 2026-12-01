// Audit 2026-11-04 (Low): a non-uuid id reached PostgREST, which refused it (22P02), and the route answered 503.
import { describe, expect, it, vi } from 'vitest';
import { NextRequest } from 'next/server';
vi.mock('server-only', () => ({}));

const { from } = vi.hoisted(() => ({ from: vi.fn() }));
vi.mock('@/lib/supabase/server', () => ({ supabaseServer: vi.fn(async () => ({ from })) }));
vi.mock('@/lib/rateLimit', () => ({ rateLimitByIp: vi.fn(async () => ({ allowed: true })) }));
vi.mock('@/lib/origin', () => ({ getRequestOrigin: vi.fn(async () => 'http://localhost:3100') }));

import { GET } from './route';

describe('GET /events/[id]/calendar.ics', () => {
  it.each(['not-a-uuid', '123', '00000000-0000-0000-0000-00000000000'])('answers 404 for %j without querying', async (id) => {
    const res = await GET(new NextRequest(`http://localhost:3100/events/${id}/calendar.ics`), { params: Promise.resolve({ id }) });
    expect(res.status).toBe(404);
    expect(from).not.toHaveBeenCalled();
  });
});
