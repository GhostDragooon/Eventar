import { NextRequest, NextResponse } from 'next/server';
import { randomUUID } from 'node:crypto';
import { rateLimitByIp } from '@/lib/rateLimit';

const REPORT_TYPES = ['application/csp-report', 'application/reports+json', 'application/json'];
const MAX_REPORT_CHARS = 16_384;

/** Minimal internal CSP violation sink (design §5 Catch 3). No PII: log the
 * violated-directive + blocked-uri ORIGIN only + a random correlation id.
 * Switches to Sentry when Sentry lands. */
export async function POST(req: NextRequest) {
  try {
    const type = (req.headers.get('content-type') ?? '').split(';')[0]!.trim().toLowerCase();
    // content-length is checked first so an honest oversized body is never read.
    if (!REPORT_TYPES.includes(type) || Number(req.headers.get('content-length') ?? 0) > MAX_REPORT_CHARS) {
      return new NextResponse(null, { status: 204 });
    }
    if (!(await rateLimitByIp('cspReport', { windowMs: 60_000, max: 60 })).allowed) {
      return new NextResponse(null, { status: 204 });
    }
    const text = await req.text();
    if (text.length > MAX_REPORT_CHARS) return new NextResponse(null, { status: 204 });
    const body = JSON.parse(text);
    const r = body?.['csp-report'] ?? body;
    let blockedOrigin = 'unknown';
    try { blockedOrigin = new URL(r?.['blocked-uri'] ?? '').origin || 'inline-or-eval'; } catch { blockedOrigin = 'inline-or-eval'; }
    // The whole report body is client-supplied and untrusted — cap and
    // type-guard every field we log, not just blocked-uri, so "no PII" is
    // actually enforced rather than true only by convention.
    const rawDirective = r?.['violated-directive'] ?? r?.['effective-directive'];
    const violatedDirective =
      typeof rawDirective === 'string' ? rawDirective.slice(0, 100) : 'unknown';
    console.warn('[csp-report]', {
      id: randomUUID(),
      violatedDirective,
      blockedOrigin: blockedOrigin.slice(0, 200),   // origin only — never full URL (may carry query PII)
    });
  } catch { /* malformed report — ignore, do not 500 */ }
  return new NextResponse(null, { status: 204 });
}
