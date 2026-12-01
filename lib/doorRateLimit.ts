import 'server-only';
import { createHash } from 'node:crypto';
import { getClientIp, rateLimit, rateLimitBackoff } from './rateLimit';

const waitCopy = (ms: number) => {
  const minutes = Math.max(1, Math.ceil(ms / 60_000));
  return `Too many tries. Use the newest link in your inbox, or wait ${minutes} minute${minutes === 1 ? '' : 's'}.`;
};

/** One subscriber holds a whole IPv6 /64, so its first four groups name the network. IPv4 is used whole. */
function networkOf(ip: string): string {
  if (ip.includes('.') || !ip.includes(':')) return ip;
  const [head, tail] = ip.split('::').map((part) => part.split(':').filter(Boolean));
  const groups = tail ? [...head!, ...Array<string>(Math.max(0, 8 - head!.length - tail.length)).fill('0'), ...tail] : head!;
  return groups.slice(0, 4).map((g) => parseInt(g, 16).toString(16)).join(':');
}

/**
 * The limit shared by both emailed-link doors (/login and /account/sign-in): null to go on, else the refusal to show.
 * The IP check runs first, so a flood from one place cannot spend someone else's email allowance. The IP limit is
 * generous because a venue's attendees share one address. Per email and network: 5 free tries, then waits of 1, 5 and
 * 15 minutes (Ivan, 2026-11-25), so one network cannot spend the owner's tries (Ivan, 2026-11-30). Per email: 20 an
 * hour across all networks. The refusal names no account fact: any address gets it. The email, alone and with the
 * network, is hashed so rate_limits keys hold no readable address (CLAUDE.md Rule 10).
 * ponytail: several networks together can still spend the 20 (an IPv6 owner of a /56 or larger holds several), and
 * people behind one address (a venue) share one wait for one email. Turnstile is the next step (docs/DEFERRED.md).
 */
export async function magicLinkRefusal(email: string): Promise<string | null> {
  const ip = await getClientIp();
  const byIp = await rateLimit(`magicLink.ip:${ip}`, { windowMs: 60_000, max: 120 });
  if (!byIp.allowed) return waitCopy(byIp.retryAfterMs);
  const emailKey = createHash('sha256').update(email).digest('hex');
  // The wait belongs to one address from one network, so another network cannot spend the owner's tries.
  const pairKey = createHash('sha256').update(`${email}|${networkOf(ip)}`).digest('hex');
  const byPair = await rateLimitBackoff(`magicLink.wait:${pairKey}`);
  if (!byPair.allowed) return waitCopy(byPair.retryAfterMs);
  const byEmail = await rateLimit(`magicLink.email:${emailKey}`, { windowMs: 3_600_000, max: 20 });
  return byEmail.allowed ? null : waitCopy(byEmail.retryAfterMs);
}
