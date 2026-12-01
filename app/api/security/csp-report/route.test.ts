import { describe, expect, it, vi, afterEach } from 'vitest';
import { NextRequest } from 'next/server';
vi.mock('server-only', () => ({}));
const { rateLimitByIp } = vi.hoisted(() => ({ rateLimitByIp: vi.fn(async () => ({ allowed: true })) }));
vi.mock('@/lib/rateLimit', () => ({ rateLimitByIp }));

import { POST } from './route';

function makeRequest(body: unknown): NextRequest {
  return new NextRequest('http://localhost:3000/api/security/csp-report', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: typeof body === 'string' ? body : JSON.stringify(body),
  });
}

describe('POST /api/security/csp-report', () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it('logs origin-only blocked-uri + violated directive and returns 204 for a well-formed report', async () => {
    const warnSpy = vi.spyOn(console, 'warn').mockImplementation(() => {});

    const req = makeRequest({
      'csp-report': {
        'violated-directive': 'script-src-elem',
        'blocked-uri': 'https://evil.example.com/x?token=secret',
      },
    });

    const res = await POST(req);

    expect(res.status).toBe(204);
    expect(warnSpy).toHaveBeenCalledTimes(1);
    const [, logged] = warnSpy.mock.calls[0];
    expect(logged).toMatchObject({
      violatedDirective: 'script-src-elem',
      blockedOrigin: 'https://evil.example.com',
    });
    // No-PII guarantee: the path/query must NOT survive into the logged value.
    expect(logged.blockedOrigin).not.toContain('/x');
    expect(logged.blockedOrigin).not.toContain('token=secret');
    expect(typeof logged.id).toBe('string');
  });

  it('returns 204 without throwing for a malformed (invalid JSON) body', async () => {
    vi.spyOn(console, 'warn').mockImplementation(() => {});
    const req = makeRequest('{not valid json');

    const res = await POST(req);

    expect(res.status).toBe(204);
  });

  it('returns 204 without throwing for an empty body', async () => {
    vi.spyOn(console, 'warn').mockImplementation(() => {});
    const req = makeRequest('');

    const res = await POST(req);

    expect(res.status).toBe(204);
  });

  it('falls back to "inline-or-eval" when blocked-uri is missing, without crashing on new URL(undefined)', async () => {
    const warnSpy = vi.spyOn(console, 'warn').mockImplementation(() => {});

    const req = makeRequest({
      'csp-report': {
        'violated-directive': 'style-src',
      },
    });

    const res = await POST(req);

    expect(res.status).toBe(204);
    const [, logged] = warnSpy.mock.calls[0];
    expect(logged).toMatchObject({
      violatedDirective: 'style-src',
      blockedOrigin: 'inline-or-eval',
    });
  });

  it('caps and type-guards violated-directive so the whole client-supplied report is sanitized, not just blocked-uri', async () => {
    const warnSpy = vi.spyOn(console, 'warn').mockImplementation(() => {});

    // Case 1: absurdly long / non-truncated directive string.
    const longDirective = 'x'.repeat(500);
    let res = await POST(makeRequest({ 'csp-report': { 'violated-directive': longDirective } }));
    expect(res.status).toBe(204);
    let [, logged] = warnSpy.mock.calls.at(-1)!;
    expect((logged.violatedDirective as string).length).toBeLessThanOrEqual(100);

    // Case 2: non-string directive (a malicious/malformed report) must not crash or pass through untouched.
    res = await POST(makeRequest({ 'csp-report': { 'violated-directive': { nested: 'object' } } }));
    expect(res.status).toBe(204);
    [, logged] = warnSpy.mock.calls.at(-1)!;
    expect(logged.violatedDirective).toBe('unknown');
  });
});

describe('POST /api/security/csp-report limits', () => {
  afterEach(() => vi.restoreAllMocks());
  const report = { 'csp-report': { 'violated-directive': 'img-src' } };
  async function logged(req: NextRequest) {
    const warn = vi.spyOn(console, 'warn').mockImplementation(() => {});
    expect((await POST(req)).status).toBe(204);
    return warn.mock.calls.length;
  }
  const withType = (type: string, body: string = JSON.stringify(report)) =>
    new NextRequest('http://localhost:3000/api/security/csp-report', { method: 'POST', headers: { 'Content-Type': type }, body });

  it.each(['application/csp-report', 'application/reports+json', 'application/json; charset=utf-8'])('logs a %s report', async (type) => {
    expect(await logged(withType(type))).toBe(1);
  });

  it('ignores a body that is not a report content type', async () => {
    expect(await logged(withType('text/plain'))).toBe(0);
  });

  it('ignores a body over 16 KB', async () => {
    expect(await logged(withType('application/csp-report', JSON.stringify({ ...report, pad: 'x'.repeat(20_000) })))).toBe(0);
  });

  it('logs nothing once the address is over its limit', async () => {
    rateLimitByIp.mockResolvedValueOnce({ allowed: false });
    expect(await logged(withType('application/csp-report'))).toBe(0);
  });
});
