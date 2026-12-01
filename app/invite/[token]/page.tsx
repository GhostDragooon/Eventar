'use client';

import { useEffect, useRef, useState } from 'react';
import Link from 'next/link';
import { useParams, useRouter } from 'next/navigation';
import { Button, buttonVariants } from '@/components/ui/button';
import { SiteShell } from '@/components/shell/SiteShell';
import { cn } from '@/lib/utils';
import { supabaseBrowser } from '@/lib/supabase/browser';
import { signOutAndLeave } from '@/lib/signOut';
import { acceptInvite } from './actions';
import { INVALID_INVITE_LINK, isInviteToken } from './linkFailure';

type View =
  | { kind: 'ready' }
  | { kind: 'confirm'; email: string | null }
  | { kind: 'success'; orgName: string };

// What the action returns on failure; the page's own errors (a dropped
// connection, a failed sign-out) use the same shape.
type Failure = Extract<Awaited<ReturnType<typeof acceptInvite>>, { error: string }>;

export default function InviteAcceptPage() {
  const { token } = useParams<{ token: string }>();
  const router = useRouter();
  // null = the browser session has not been read yet.
  const [signedIn, setSignedIn] = useState<boolean | null>(null);
  // Shown so someone signed in under a personal address does not join a team as
  // that identity without noticing (user-lens round 2, m1).
  const [email, setEmail] = useState<string | null>(null);
  const [view, setView] = useState<View>({ kind: 'ready' });
  const [pending, setPending] = useState(false);
  // A link that cannot be real is refused at once, not after the visitor signs in and presses Accept.
  const [error, setError] = useState<Failure | null>(() =>
    isInviteToken(token) ? null : { error: INVALID_INVITE_LINK, final: true },
  );
  const headingRef = useRef<HTMLHeadingElement>(null);
  // The pressed button is disabled while the action runs, which drops keyboard
  // focus on <body>. When a retryable error lands, focus goes to the error itself:
  // a screen reader reads it where focus is (moving focus to the button instead
  // can cut the alert short), and Shift+Tab is one step back to the button.
  const alertRef = useRef<HTMLParagraphElement>(null);

  // An invitee signs in through the organiser door and comes back here (B1,
  // 2026-09-25). The shell's own "Sign in" pill is the practitioner door and
  // would drop the invite on the floor.
  const signInHref = `/login?next=${encodeURIComponent(`/invite/${token}`)}` as const;

  // Read the session in the browser so a signed-out visitor is offered the
  // sign-in link up front rather than an accept button that can only fail. The
  // action re-checks on the server either way: if the browser session turns
  // out to be stale, its error carries the same link.
  useEffect(() => {
    let cancelled = false;
    (async () => {
      let has = false;
      let who: string | null = null;
      try {
        // No session, or an unreadable one, collapses to "signed out" on purpose.
        const session = (await supabaseBrowser().auth.getSession()).data.session;
        has = Boolean(session);
        who = session?.user.email ?? null;
      } catch {
        // Unreadable storage: offer the sign-in link rather than an invite card
        // with no action at all.
      }
      if (!cancelled) {
        setSignedIn(has);
        setEmail(who);
      }
    })();
    return () => {
      cancelled = true;
    };
  }, []);

  // The card the visitor just pressed a button in is replaced by the prompt,
  // the success screen or the closing frame; put focus on the new heading
  // rather than <body>.
  useEffect(() => {
    if (view.kind !== 'ready' || error?.final) headingRef.current?.focus();
  }, [view.kind, error?.final]);

  useEffect(() => {
    if (error && !error.final) alertRef.current?.focus();
  }, [error]);

  async function accept(confirmed: boolean) {
    setPending(true);
    setError(null);
    try {
      const res = await acceptInvite(token, { confirmed });
      if ('error' in res) {
        setError(res);
      } else if ('needsConfirm' in res) setView({ kind: 'confirm', email: res.email });
      else setView({ kind: 'success', orgName: res.orgName });
    } catch {
      // A rejected Server Action (network down) must not leave a dead button.
      setError({ error: "We couldn’t reach Eventar just now. Check your connection and try again." });
    } finally {
      setPending(false);
    }
  }

  // D3: the invitee chose a separate organiser email. Sign out explicitly, then
  // the organiser door, carrying the invite.
  async function switchToAnotherEmail() {
    setPending(true);
    setError(null);
    const failed = await signOutAndLeave(signInHref);
    // On success the page is reloading: stay "pending" until it does.
    if (failed) {
      setPending(false);
      setError({ error: failed });
    }
  }

  const signInLink = (
    <Link href={signInHref} className={cn(buttonVariants(), 'min-h-11 w-full')}>
      Log in to accept
    </Link>
  );

  const errorBlock = error && (
    <>
      <p
        ref={alertRef}
        tabIndex={-1}
        role="alert"
        className="mb-md rounded-lg border border-error-container bg-error-container px-md py-sm text-on-error-container text-body-md outline-none"
      >
        {error.error}
      </p>
      {error.needsSignIn && <div className="mb-md">{signInLink}</div>}
    </>
  );

  // Used, expired, unknown, or already a member: nothing on this page can fix
  // it, so say why and what to do next instead of leaving a live button.
  if (error?.final) {
    return (
      <InviteFrame>
        <span className="material-symbols-outlined text-[48px] text-on-surface-variant mb-md" aria-hidden>
          {error.alreadyMember ? 'group' : 'link_off'}
        </span>
        <h1 ref={headingRef} tabIndex={-1} className="font-headline-lg text-headline-lg text-on-surface mb-sm text-balance outline-none">
          {error.alreadyMember ? "You’re already on this team" : "This invite can’t be used"}
        </h1>
        <p className="mb-lg font-body-lg text-body-lg text-on-surface-variant">
          {error.error}
        </p>
        {error.alreadyMember && (
          <Button onClick={() => router.push('/dashboard')} className="w-full">
            Go to dashboard
          </Button>
        )}
        {/* They may be the person who used this link: they joined, then reopened
            the email. "Ask your admin for a new one" is the wrong advice for them. */}
        {error.used && !error.alreadyMember && (
          <Button variant="outline" onClick={() => router.push('/dashboard')} className="w-full">
            Already joined? Go to your dashboard
          </Button>
        )}
        {!error.used && !error.alreadyMember && (
          <Link href="/events" className={cn(buttonVariants(), 'min-h-11 w-full')}>
            Browse events
          </Link>
        )}
      </InviteFrame>
    );
  }

  if (view.kind === 'success') {
    return (
      <InviteFrame token={token}>
        <span className="material-symbols-outlined text-[48px] text-success mb-md" aria-hidden>check_circle</span>
        <h1 ref={headingRef} tabIndex={-1} className="font-headline-lg text-headline-lg text-on-surface mb-sm text-balance outline-none">You’re in!</h1>
        <p className="font-body-lg text-body-lg text-on-surface-variant mb-lg [overflow-wrap:anywhere]">
          You’ve joined <strong>{view.orgName}</strong>
          {email ? ` as ${email}` : ''}.
        </p>
        <Button onClick={() => router.push('/dashboard')} className="w-full">
          Go to dashboard
        </Button>
      </InviteFrame>
    );
  }

  if (view.kind === 'confirm') {
    return (
      <InviteFrame token={token}>
        <span className="material-symbols-outlined text-[48px] text-primary mb-md" aria-hidden>info</span>
        <h1 ref={headingRef} tabIndex={-1} className="font-headline-lg text-headline-lg text-on-surface mb-md text-balance outline-none">
          This email already has practitioner records
        </h1>
        <div className="mb-lg flex flex-col gap-md text-left font-body-lg text-body-lg text-on-surface-variant">
          <p>
            {/* The explicit space is deliberate: Next 16.2.12's SWC drops the space
                after a closing tag when a multi-line text node also holds an
                entity. tests/jsxWhitespace.test.ts guards the class. */}
            <strong className="[overflow-wrap:anywhere]">{view.email ?? 'This email'}</strong>{' '}
            has practitioner records on Eventar (profile, licences or event registrations).
          </p>
          <p>
            If you accept with this email, those records stay saved, but you won’t be able to open them while
            it’s an organiser account. We recommend signing up for your organiser account with a different email.
          </p>
        </div>
        {errorBlock}
        <div className="flex flex-col gap-sm">
          <Button onClick={switchToAnotherEmail} disabled={pending} className="w-full">
            Use a different email
          </Button>
          <Button variant="outline" onClick={() => accept(true)} disabled={pending} className="w-full">
            Accept with this email anyway
          </Button>
        </div>
      </InviteFrame>
    );
  }

  return (
    <InviteFrame token={token}>
      <span className="material-symbols-outlined text-[48px] text-primary mb-md" aria-hidden>group_add</span>
      <h1 className="font-headline-lg text-headline-lg text-on-surface mb-sm text-balance">Join your team</h1>
      <p className="font-body-lg text-body-lg text-on-surface-variant mb-lg">
        You’ve been invited to join an organisation on Eventar. Click below to accept.
        {signedIn === true && email && (
          <span className="mt-sm block [overflow-wrap:anywhere]">
            You’re signed in as <strong>{email}</strong>.
          </span>
        )}
      </p>
      {errorBlock}
      {signedIn === true && (
        <Button onClick={() => accept(false)} disabled={pending} className="w-full">
          {pending ? 'Joining…' : 'Accept invite'}
        </Button>
      )}
      {signedIn === false && signInLink}
    </InviteFrame>
  );
}

/** `token` sends the header's Log in back to the invite; without it the header keeps its usual link. */
function InviteFrame({ token, children }: { token?: string; children: React.ReactNode }) {
  return (
    // No `active` item: this page belongs to none of the nav entries, and
    // marking Home as "you are here" was wrong (as the organiser door, M1).
    <SiteShell loginHref={token ? `/login?next=${encodeURIComponent(`/invite/${token}`)}` : undefined}>
      {/* py-xl, as the door pages have: the spacing token is xxl, so the py-2xl
          this had set no padding at all and the card sat under the sticky header. */}
      <div className="mx-auto max-w-narrow px-md py-xl text-center">
        <div className="rounded-card border border-outline-variant bg-surface-container-lowest p-xl shadow-sm">
          {children}
        </div>
      </div>
    </SiteShell>
  );
}
