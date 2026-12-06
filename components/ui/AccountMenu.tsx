'use client';

import Link from 'next/link';
import { useState } from 'react';
import { Menu } from '@base-ui/react/menu';
import { signOutAndLeave } from '@/lib/signOut';
import { useIsMobile } from '@/lib/useIsMobile';
import { Sheet } from '@/components/ui/Sheet';

// Signed-in Account menu (A7, Ivan's pick B, 2026-12-06: base-ui Menu on desktop, so arrow keys, typeahead, Escape
// and focus return come from the library). Phones keep the bottom Sheet, a dialog of plain links.
// Originally a disclosure menu — replaces the plain "Account" link on
// SiteShell / PublicShell / LandingNav / LandingAuthPill (2026-09-21
// two-persona funnel instruction §4.2). Same outside-click + Escape idiom as
// AgendaSection's MoreKindsMenu (components/event-form/AgendaSection.tsx:
// MoreKindsMenu) — the one existing menu with full close behaviour —
// combined with RecordActionsMenu's labelled-item-list shape.
//
// Item set depends on account completeness (Ivan, 2026-09-21
// AskUserQuestion): an incomplete account only sees Account + Sign
// out — Record, Profile, and Link past registrations all point
// at surfaces that would just bounce back to /account/complete, so they're
// hidden rather than shown-then-redirected. Link past registrations is itself
// conditional on unlinkedCount > 0 (Ivan's second call).
//
// Trigger keeps shrink-0 whitespace-nowrap always (previously only on
// SiteShell) — §4.2's explicit "Account control stays shrink-0" mobile
// requirement applies to every consumer, not just one shell.
const TRIGGER_CLASS =
  'inline-flex min-h-11 shrink-0 items-center whitespace-nowrap rounded-full bg-primary px-md py-[0.4375rem] text-body-sm font-semibold text-on-primary transition-[translate,scale] duration-150 ease-out hover:-translate-y-px active:scale-[.97] motion-reduce:transition-none motion-reduce:hover:translate-y-0';

const ITEM_CLASS =
  'block rounded-md px-sm py-sm text-body-md text-on-surface outline-none hover:bg-surface-container data-[highlighted]:bg-surface-container focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-solid focus-visible:outline-ring';

export function AccountMenu({
  complete,
  unlinkedCount = 0,
  active = false,
}: {
  complete: boolean;
  unlinkedCount?: number;
  /** Marks the trigger `aria-current="page"` — parity with the plain-Link
   * behaviour this menu replaces (SiteShell's `active === 'account'`). */
  active?: boolean;
}) {
  const [open, setOpen] = useState(false);
  const [signOutError, setSignOutError] = useState<string | null>(null);
  const [signingOut, setSigningOut] = useState(false);
  const mobile = useIsMobile();

  const items: { label: string; href: string }[] = complete
    ? [
        { label: 'History', href: '/account/record' },
        { label: 'Profile', href: '/account/profile' },
        { label: 'Account', href: '/account' },
        ...(unlinkedCount > 0 ? [{ label: 'Link past registrations', href: '/account/claim' }] : []),
      ]
    : [{ label: 'Account', href: '/account' }];

  // Stays open on failure so the error and the retry are in view (lib/signOut.ts).
  async function signOut() {
    setSigningOut(true);
    setSignOutError(null);
    setSignOutError(await signOutAndLeave('/'));
    setSigningOut(false);
  }
  const signOutLabel = signingOut ? 'Signing out…' : 'Sign out';
  const alert = signOutError && (
    // Outside role="menu" (ARIA allows only items there).
    <p role="alert" className="m-0 px-sm py-xs text-body-md text-error">
      {signOutError}
    </p>
  );

  if (mobile) {
    // Below 768px the menu is a Sheet in a portal; the dialog owns dismissal, so these are plain links.
    return (
      <div className="relative">
        <button
          type="button"
          aria-haspopup="dialog"
          aria-expanded={open}
          aria-current={active ? 'page' : undefined}
          onClick={() => {
            setSignOutError(null);
            setOpen((v) => !v);
          }}
          className={TRIGGER_CLASS}
        >
          Account
        </button>
        <Sheet open={open} onOpenChange={(next) => !signingOut && setOpen(next)} title="Account menu">
          {items.map((item) => (
            <Link key={item.href} href={item.href} onClick={() => setOpen(false)} className={ITEM_CLASS}>
              {item.label}
            </Link>
          ))}
          <div className="my-xs h-px bg-outline-variant" />
          <button
            // ui-primitive-allow: row inside the Account sheet, not a standalone action.
            type="button"
            disabled={signingOut}
            onClick={signOut}
            className={`${ITEM_CLASS} w-full text-left`}
          >
            {signOutLabel}
          </button>
          {alert}
        </Sheet>
      </div>
    );
  }

  return (
    <Menu.Root
      open={open}
      onOpenChange={(next) => {
        if (!next && signingOut) return;
        if (next) setSignOutError(null);
        setOpen(next);
      }}
    >
      <Menu.Trigger aria-current={active ? 'page' : undefined} className={TRIGGER_CLASS}>
        Account
      </Menu.Trigger>
      <Menu.Portal>
        <Menu.Positioner align="end" sideOffset={4} className="z-30">
          <div className="w-64 origin-top-right animate-overlay-in rounded-control border border-outline-variant bg-popover p-xs shadow-lg">
            <Menu.Popup aria-label="Account menu" className="outline-none">
              {items.map((item) => (
                <Menu.LinkItem
                  key={item.href}
                  // ui-primitive-allow: menu item inside an open AccountMenu popover, not a standalone action.
                  render={<Link href={item.href} />}
                  closeOnClick
                  className={ITEM_CLASS}
                >
                  {item.label}
                </Menu.LinkItem>
              ))}
              <Menu.Separator className="my-xs h-px bg-outline-variant" />
              <Menu.Item
                // ui-primitive-allow: menu item inside an open AccountMenu popover, not a standalone action.
                closeOnClick={false}
                disabled={signingOut}
                onClick={signOut}
                className={`${ITEM_CLASS} w-full text-left`}
              >
                {signOutLabel}
              </Menu.Item>
            </Menu.Popup>
            {alert}
          </div>
        </Menu.Positioner>
      </Menu.Portal>
    </Menu.Root>
  );
}
