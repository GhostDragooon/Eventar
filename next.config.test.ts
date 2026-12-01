import { describe, expect, it } from 'vitest';
import nextConfig from './next.config';

describe('security headers', () => {
  it('lets the browser open the Supabase Realtime socket: an https: source does not cover wss:', async () => {
    const [{ headers }] = await nextConfig.headers!();
    const csp = headers.find((h) => h.key.startsWith('Content-Security-Policy'))!.value;
    const connect = csp.split('; ').find((d) => d.startsWith('connect-src '))!;
    expect(connect.split(' ')).toEqual(expect.arrayContaining(['https://*.supabase.co', 'wss://*.supabase.co']));
  });
});
