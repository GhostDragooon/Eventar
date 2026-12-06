/** @vitest-environment jsdom */
import { afterEach, describe, expect, it, vi } from 'vitest';
import { cleanup, render, screen } from '@testing-library/react';
import { LandingNav } from './LandingNav';
import { AudienceProvider } from './AudienceContext';

afterEach(cleanup);

// Stub the browser Supabase client — LandingAuthPill (used when `signedIn`
// is undefined) calls `supabaseBrowser().auth.getSession()` on mount. In
// jsdom without env vars, the real client would crash on construction.
vi.mock('@/lib/supabase/browser', () => ({
  supabaseBrowser: () => ({
    auth: { getSession: async () => ({ data: { session: null }, error: null }) },
  }),
}));

// LandingAuthPill statically imports getAccountMenuState (a Server Action)
// from app/account/actions — that file transitively imports the
// server-only-guarded admin client. Next's real build splits Server Actions
// into a client-safe RPC stub automatically; Vitest doesn't, so the real
// module (and its server-only import) would load directly and crash. Same
// convention as app/account/AccountClient.test.tsx.
vi.mock('@/app/account/actions', () => ({
  getAccountMenuState: async () => ({ accountComplete: false, unlinkedCount: 0 }),
}));

// Parity with components/shell/PublicShell.test.tsx + SiteShell.test.tsx —
// the landing surface's top-right pill was flipped to state-aware attendee-first
// on 2026-09-06 (superseding the 2026-08-08 "Log in only" pin) to align with
// the Q32 audience-boundary rule now that /account/sign-in is the attendee door.
//
// `signedIn` is pinnable server-side (used by tests + any non-browser caller);
// omitting it renders the client island (LandingAuthPill), which reads the
// browser session on mount and starts from a signed-out first paint so the
// landing page stays a static prerender.
describe('LandingNav — state-aware attendee-first CTA (shell parity)', () => {
  it('signedIn={false} renders a "Log in" pill pointing at the attendee door', () => {
    render(<LandingNav signedIn={false} />);
    const cta = screen.getByRole('link', { name: /^log in$/i });
    expect(cta).toHaveAttribute('href', '/account/sign-in');
    expect(screen.queryByRole('link', { name: /^account$/i })).not.toBeInTheDocument();
  });

  it('signedIn={true} renders an "Account" menu trigger, not a plain link', () => {
    // 2026-09-21: the pinned-signedIn path also renders AccountMenu now
    // (SiteShell/PublicShell parity) instead of a link straight to /account.
    render(<LandingNav signedIn />);
    const cta = screen.getByRole('button', { name: /^account$/i });
    expect(cta).toHaveAttribute('aria-haspopup', 'menu');
    expect(screen.queryByRole('link', { name: /^log in$/i })).not.toBeInTheDocument();
  });

  it('top-right CTA does NOT point at /login — Q32 audience-boundary regression guard', () => {
    // The organizer /login door is still reachable from the "Start an Event"
    // pill (requireStaff() redirects an anon caller there) — but the primary
    // top-right auth CTA must be the attendee door, never staff /login.
    render(<LandingNav signedIn={false} />);
    const cta = screen.getByRole('link', { name: /^log in$/i });
    expect(cta.getAttribute('href')).not.toBe('/login');
  });

  it('omitting `signedIn` renders the client island with a signed-out first paint', () => {
    // First paint of the client island matches the signed-out default so a
    // marketing visitor never sees a layout shift; the useEffect flip to
    // "Account" only fires if the mocked getSession returns a real session
    // (mock above returns null).
    render(<LandingNav />);
    expect(screen.getByRole('link', { name: /^log in$/i })).toHaveAttribute('href', '/account/sign-in');
  });

  it('attendee view: Upcoming events plus one Log in pill, no separate Organizer link', () => {
    render(<LandingNav signedIn={false} />);
    expect(screen.getByRole('link', { name: /upcoming events/i })).toHaveAttribute('href', '/events');
    expect(screen.queryByRole('link', { name: /organi[sz]ers? log in/i })).not.toBeInTheDocument();
    // Ivan 2026-11-22: web nav also carries the footer pages plus About and Plan (hidden on phone by CSS).
    expect(screen.getByRole('link', { name: /^how it works$/i })).toHaveAttribute('href', '/#how-it-works');
    expect(screen.getByRole('link', { name: /^platform$/i })).toHaveAttribute('href', '/#platform');
    expect(screen.getByRole('link', { name: /^about$/i })).toHaveAttribute('href', '/about');
    expect(screen.getByRole('link', { name: /^plan$/i })).toHaveAttribute('href', '/pricing');
    for (const gone of [/^for organizers$/i, /start an event/i, /^home$/i]) {
      expect(screen.queryByRole('link', { name: gone })).not.toBeInTheDocument();
    }
  });

  it('organizer view: the one pill reads "Organizer log in" and opens /login, no attendee Log in', () => {
    render(
      <AudienceProvider initial="organiser">
        <LandingNav signedIn={false} />
      </AudienceProvider>,
    );
    expect(screen.getByRole('link', { name: /^organizer log in$/i })).toHaveAttribute('href', '/login');
    expect(screen.queryByRole('link', { name: /^log in$/i })).not.toBeInTheDocument();
    // one button, one page: no two links in the nav open the same href
    // (the brand mark renders twice by design, phone and in-pill, so it is left out)
    const hrefs = screen.getAllByRole('link').map((a) => a.getAttribute('href')).filter((h) => h !== '/');
    expect(new Set(hrefs).size).toBe(hrefs.length);
  });
});
