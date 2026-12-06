'use client';

import { useState } from 'react';
import Link from 'next/link';
import { usePathname } from 'next/navigation';
import { BrandMark } from './BrandMark';
import { SiteFooter } from './SiteFooter';
import { firstName } from '@/lib/name';
import { ROLE_LABELS } from '@/lib/roleLabels';
import { signOutAndLeave } from '@/lib/signOut';
import { Tip } from '@/components/ui/tooltip';
import { Icon } from '@/components/ui/Icon';

// Organiser shell — rebuilt 2026-08-09 to `docs/plans/2026-07-12-organiser-ia-spec.md`.
//
// That spec's layout decision is explicit and was NOT optional:
//   "Left sidebar for the organiser web app (witan/Cadre pattern - both
//    references use it; 8 nav areas outgrow the shipped 3-part top bar), plus
//    a slim top context bar (org name, global search, user menu)."
//
// On 2026-08-08 I replaced that sidebar with a single top pill nav. That was a
// mistake with a specific cause worth recording so it does not recur: the
// option Ivan chose was about applying ONE DESIGN LANGUAGE across surfaces, and
// I wrote "replaces the sidebar architecture" into that option's description.
// A paint decision was allowed to carry an architecture decision. The IA spec
// was never read; this file's own comment already said the sidebar was locked.
//
// The design language still applies - it is applied TO the sidebar (glass
// material, pill active states, the blue ramp, one type scale) rather than by
// deleting it.
//
// Palette note: the 2026-07-12 mockups are teal. Teal was retired 2026-07-16 in
// favour of the blue ramp, which is the newer locked decision, so the STRUCTURE
// comes from the mockups and the COLOUR from the current tokens.
//
// Wordmark: the mockup puts "Eventar" at the top of the sidebar. That reverses
// the older "no wordmark in shell chrome" rule - Ivan's call 2026-08-09, taken
// explicitly after being shown the conflict.

export type StaffNavItem = { label: string; href: string | null; icon: string; count?: number };

type StaffShellBaseProps = {
  staff: {
    email: string;
    role: 'organiser_admin' | 'organiser_member' | 'body_admin' | 'auditor' | 'eventar_staff';
    full_name?: string | null;
  };
  children: React.ReactNode;
  /** Design-round specimens only: replaces the sidebar list. Production callers omit it, so output is unchanged. */
  navItems?: StaffNavItem[];
  /** Design-round specimens only: lights this href instead of reading the pathname. */
  activeHref?: string;
};

type StaffShellBackProps =
  | { backHref: string; backLabel: string }
  | { backHref?: never; backLabel?: never };

export type StaffShellProps = StaffShellBaseProps & StaffShellBackProps;

/**
 * The organiser sidebar is four items: Check-in, Events, History and Settings (rendered separately below).
 * Doctrine 2026-10-30 (docs/plans/DOCTRINE-two-persona-2026-10-30.md section 3) replaced the older seven-area list
 * (Programme, Manage, Participants, Accreditation, Check-in, Communications, Reports). CX-04R folded Programme and
 * Manage into one Events home at /dashboard; History is /analytics (what we ran). The public attendee directory
 * (/events) is not a staff nav destination, and a surface that does not exist yet gets no row: `href: null` still
 * renders an inert row, but nothing uses it.
 */
const NAV: { label: string; href: string | null; icon: string; count?: number }[] = [
  { label: 'Check-in', href: '/checkin', icon: 'how_to_reg' },
  { label: 'Events', href: '/dashboard', icon: 'event' },
  { label: 'History', href: '/analytics', icon: 'history' },
];

function isActive(pathname: string, href: string): boolean {
  if (href === '/checkin') return pathname === '/checkin' || pathname.endsWith('/checkin');
  if (href === '/analytics') return pathname === '/analytics' || pathname.endsWith('/analytics');
  return pathname === href;
}

export function NavRow({
  label,
  href,
  icon,
  count,
  active,
  accent = false,
}: {
  label: string;
  href: string | null;
  icon: string;
  count?: number;
  active: boolean;
  /** The highlighted tab of the phone bottom bar (option 1C: Check-in). No effect from md up. */
  accent?: boolean;
}) {
  const inner = (
    <>
      {/* Current phone tab: a line as well as colour (WCAG 1.4.1), as on the attendee bar. */}
      {active && <span aria-hidden data-current-rule className="absolute inset-x-1 -top-xs h-[0.125rem] rounded-full bg-primary-ink md:hidden" />}
      {/* On a phone every icon sits in the same 56x28 box, so the labels share one line. On the web the box does
          not exist (md:contents), so the sidebar row is unchanged. */}
      <span
        aria-hidden
        data-accent={accent || undefined}
        className={`md:contents max-md:grid max-md:h-7 max-md:w-14 max-md:place-items-center max-md:rounded-full${
          accent ? ' max-md:bg-primary max-md:text-on-primary' : ''
        }`}
      >
        <Icon name={icon} className="text-[calc(1.25rem*var(--text-scale))]" />
      </span>
      {/* No `truncate`: at 248px every label fits, and truncating clipped
          "Communications" to "Communicati…" once the Soon chip took its space. */}
      <span
        className={`reserve-bold flex-1 whitespace-nowrap text-left max-md:flex-none${
          accent && active ? ' max-md:underline max-md:underline-offset-4' : ''
        }`}
        data-text={label}
      >
        {label}
      </span>
      {count !== undefined && (
        <span className="inline-flex items-center h-8 rounded-full bg-surface-container-high px-sm text-label-md font-semibold text-on-surface-variant">
          {count}
        </span>
      )}
    </>
  );

  const base =
    'nav-item flex min-h-11 items-center md:w-full gap-sm rounded-full px-md py-sm text-body-sm font-semibold ' +
    // Phone bottom bar: icon over a small label, 3rem tall.
    'max-md:relative max-md:min-h-12 max-md:min-w-11 max-md:flex-col max-md:justify-center max-md:gap-[0.125rem] max-md:rounded-none max-md:px-[0.125rem] max-md:py-0 max-md:text-label-md';

  if (!href) {
    return (
      <Tip label={`${label} — surface not built yet`}>
      <span
        // Not a <button>: it is not actionable, and a disabled button is still
        // a tab stop in some AT. `aria-disabled` + the visible "Soon" chip say
        // the same thing to sighted and non-sighted users.
        aria-disabled="true"
        className={`${base} cursor-default text-on-surface-variant/45`}
      >
        {inner}
        <span className="inline-flex items-center h-8 rounded-full border border-outline-variant px-sm text-label-md font-semibold text-on-surface-variant/70">
          Soon
        </span>
      </span>
      </Tip>
    );
  }

  return (
    <Link
      href={href}
      aria-current={active ? 'page' : undefined}
      className={`${base} ${
        active
          ? 'font-semibold md:bg-primary-container md:text-on-primary-container max-md:text-primary-ink'
          : `text-on-surface-variant md:hover:bg-surface-container-high md:hover:text-on-surface${accent ? ' max-md:text-primary-ink' : ''}`
      }`}
    >
      {inner}
    </Link>
  );
}

export function StaffShell(props: StaffShellProps) {
  const { staff, children, backHref, backLabel, navItems = NAV, activeHref } = props;
  const pathname = usePathname() ?? '';
  // The one sign-out (lib/signOut.ts): leaves for /login only after the server revoke worked, else says so.
  const [signOutError, setSignOutError] = useState<string | null>(null);
  const [signingOut, setSigningOut] = useState(false);
  const signOut = async () => {
    setSigningOut(true);
    setSignOutError(null);
    setSignOutError(await signOutAndLeave('/login'));
    setSigningOut(false);
  };

  return (
    <div className="app-atmo flex min-h-dvh w-full flex-col text-on-surface">
      <a
        href="#main-content"
        className="sr-only focus:not-sr-only focus:absolute focus:left-md focus:top-md focus:z-50 focus:rounded-full focus:bg-primary focus:px-md focus:py-sm focus:text-body-sm focus:font-semibold focus:text-on-primary"
      >
        Skip to content
      </a>

      <div className="flex flex-1 flex-col md:flex-row">
        {/* SIDEBAR — the navigation, per the IA spec. Sticky and viewport-tall
            on desktop so Settings at the foot stays reachable at any scroll
            position. Below md it is a one-row header (logo, back link, Sign out)
            and the same <nav> is fixed to the bottom of the screen, with
            Check-in highlighted (Ivan, 2026-11-27, option 1C; the spec's mobile
            answer). Phones and web differ on purpose. */}
        <aside className="shrink-0 bg-sidebar md:sticky md:top-0 md:h-dvh md:w-[15.5rem] md:self-start">
          <div className="flex h-full flex-col gap-md p-md max-md:flex-row max-md:flex-wrap max-md:items-center max-md:gap-sm max-md:py-sm">
            {/* Brand mark. Reinstated 2026-08-09 per the mockup. Staff shell
                points at /dashboard (BrandMark's own docblock already specified
                this — the earlier default of "/" ejected the organiser to the
                marketing landing). Fixed 2026-09-07 as part of the programme
                calendar pass. */}
            <BrandMark compact href="/dashboard" />
            <span aria-hidden className="flex-1 md:hidden" />

            {backHref && backLabel && (
              <Link
                href={backHref}
                // Named in full: a phone shows only the destination.
                aria-label={`Back to ${backLabel}`}
                className="nav-item block max-w-full truncate px-md text-body-sm text-on-surface-variant hover:text-on-surface max-md:min-h-11 max-md:min-w-0 max-md:rounded-full max-md:border max-md:border-outline-variant max-md:leading-[2.625rem]"
              >
                <span aria-hidden>← </span>
                <span className="max-md:sr-only">Back to </span>
                {backLabel}
              </Link>
            )}

            <nav
              aria-label="Primary"
              // globals.css keys the toast offset and focus scroll padding off this attribute.
              data-bottom-bar
              className="flex gap-xs md:flex-1 md:flex-col md:overflow-y-auto max-md:fixed max-md:inset-x-0 max-md:bottom-0 max-md:z-30 max-md:grid max-md:grid-flow-col max-md:auto-cols-fr max-md:gap-0 max-md:border-t max-md:border-outline-variant max-md:bg-surface max-md:px-xs max-md:pt-xs max-md:pb-[max(0.25rem,env(safe-area-inset-bottom))]"
            >
              {navItems.map((item) => (
                <NavRow
                  key={item.label}
                  {...item}
                  accent={item.href === '/checkin'}
                  active={item.href ? (activeHref !== undefined ? item.href === activeHref : isActive(pathname, item.href)) : false}
                />
              ))}

              {/* ADMIN group, per the mockup. */}
              <p className="mt-md hidden px-md text-label-md font-semibold text-on-surface-variant/70 md:block">
                Admin
              </p>
              <NavRow label="Settings" href="/settings" icon="settings" active={pathname === '/settings' || pathname.startsWith('/settings/')} />
            </nav>

            {/* Sign out: a quiet row under the nav, same shape as the attendee rail (UX-02 pick 2a; no-silence area 6,
                pick 6b). A button, not a link: it acts. On a phone it is the icon at the end of the header, and the
                error takes its own line. */}
            <div className="max-md:contents">
              <button
                // ui-primitive-allow: rail row, shaped like the nav rows above it (quiet row under the nav)
                type="button"
                disabled={signingOut}
                onClick={signOut}
                className="nav-item flex w-full items-center gap-sm rounded-full px-md py-sm text-body-sm font-semibold text-on-surface-variant hover:bg-surface-container-high hover:text-on-surface max-md:size-11 max-md:justify-center max-md:p-0"
              >
                <Icon name="logout" className="text-[calc(1rem*var(--text-scale))] max-md:text-[calc(1.25rem*var(--text-scale))]" />
                <span className="flex-1 whitespace-nowrap text-left max-md:sr-only">{signingOut ? 'Signing out…' : 'Sign out'}</span>
              </button>
              {signOutError && (
                <p role="alert" className="m-0 px-md pt-xs text-body-sm text-error max-md:w-full max-md:px-0">
                  {signOutError}
                </p>
              )}
            </div>

            {/* Account chip pinned bottom-left (Ivan's call 2026-09-07). The
                top bar this used to live in is gone — org identity now shows
                on the programme page's own H1 (see app/dashboard/page.tsx),
                and this chip carries the signed-in person and their role.
                Static on purpose (no hover fill, no pointer): it has no
                handler; Settings and Sign out are the rows above. */}
            <div className="mt-auto flex items-center gap-sm rounded-control px-md py-sm max-md:hidden">
              <span
                className="grid h-[1.875rem] w-[1.875rem] flex-shrink-0 place-items-center rounded-full bg-primary-container text-label-md font-semibold text-on-primary-container"
                aria-hidden
              >
                {staff.email.slice(0, 2).toUpperCase()}
              </span>
              <div className="min-w-0">
                <div className="truncate text-body-sm font-semibold leading-tight text-on-surface">
                  {firstName(staff.full_name) || staff.email.split('@')[0]}
                </div>
                <Tip label={staff.email}>
                  <div className="max-w-[10rem] truncate text-label-md text-on-surface-variant">
                    {staff.email}
                  </div>
                </Tip>
                <div className="text-label-md text-on-surface-variant">{ROLE_LABELS[staff.role]}</div>
              </div>
            </div>
          </div>
        </aside>

        <div className="flex min-w-0 flex-1 flex-col bg-sidebar max-md:pb-[4.5rem]">
          <main
            id="main-content"
            tabIndex={-1}
            className="w-full max-w-workspace flex-1 p-grid-margin pb-xxl"
          >
            {children}
          </main>

          <SiteFooter links={false} />
        </div>
      </div>
    </div>
  );
}
