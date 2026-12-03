'use client';

import { useEffect, useRef, useState, useTransition, type ReactNode } from 'react';
import { Input } from '@/components/ui/input';
import { Button } from '@/components/ui/button';
import { AuthStatusMessage, type AuthStatus } from './AuthStatusMessage';
import { Icon } from '@/components/ui/Icon';

export type MagicLinkResult = { ok: true } | { error: string };

type Props = {
  submitMagicLink: (formData: FormData) => Promise<MagicLinkResult>;
  initialError?: string | null;
  placeholder?: string;
  submitLabel?: string;
  /**
   * Optional post-sign-in destination the caller wants to round-trip through
   * OTP. Rendered as a hidden field so the Server Action can read it from
   * formData; the callback route validates it (same guard as the raw
   * `?next=` param on `/auth/callback`). Omit and the action falls back to
   * its own default destination.
   */
  next?: string;
  /**
   * Shown under the button once this form has returned an error twice in a row
   * (Ivan 2026-11-22: a wrong-door hint, triggered by the visitor's own failed
   * attempts counted here in the browser, never by a lookup of the address).
   */
  helpAfterFailures?: ReactNode;
};

export function MagicLinkSignInForm({
  submitMagicLink,
  initialError = null,
  placeholder = 'you@company.com',
  submitLabel = 'Send magic link',
  next,
  helpAfterFailures,
}: Props) {
  const [pending, startTransition] = useTransition();
  // The error the page arrived with (an expired link, a failed role check) sits
  // above the form, where it is seen before the field it asks you to use again;
  // it used to render after the submit button, below the fold on a laptop
  // (Band 1 review F4). What a submit returns still lands under the button.
  const [notice, setNotice] = useState<AuthStatus | null>(
    initialError ? { kind: 'error', message: initialError } : null,
  );
  const [status, setStatus] = useState<AuthStatus | null>(null);
  const [failures, setFailures] = useState(0);
  // Controlled, because React resets an uncontrolled form once its action completes: a failed attempt used to
  // empty the field. Only a sent link clears it.
  const [email, setEmail] = useState('');
  const emailRef = useRef<HTMLInputElement>(null);
  // The field is disabled while the action runs, which drops focus to <body>; give it back once an error shows.
  useEffect(() => {
    if (!pending && status?.kind === 'error') emailRef.current?.focus();
  }, [pending, status]);

  function submit(formData: FormData) {
    setNotice(null);
    setStatus(null);
    // The field clears when the action completes; naming the address lets a
    // mistyped one be spotted instead of waiting for an email that never comes.
    const sentTo = String(formData.get('email') ?? '').trim();
    startTransition(async () => {
      const result = await submitMagicLink(formData);
      setFailures((n) => ('error' in result ? n + 1 : 0));
      if (!('error' in result)) setEmail('');
      setStatus(
        'error' in result
          ? { kind: 'error', message: result.error }
          : {
              kind: 'success',
              message: sentTo ? `Check your inbox (${sentTo}) for a log-in link.` : 'Check your inbox for a log-in link.',
            },
      );
    });
  }

  // No `noValidate` on the form: the browser's own constraint check on a
  // required type="email" field is the first of the three validation layers
  // and stops empty/malformed addresses before any network call. The Server
  // Action re-validates regardless — this layer is an affordance, not the
  // guarantee.
  return (
    <form action={submit} className="space-y-md">
      {/* Errors sit above the field, as on a payment-grade log-in (Ivan 2026-11-22); only the success note lands under the button. */}
      {notice && <AuthStatusMessage status={notice} />}
      {status?.kind === 'error' && <AuthStatusMessage status={status} id="magic-link-error" />}
      {next && <input type="hidden" name="next" value={next} />}
      <label className="block space-y-xs">
        <span className="font-label-md text-label-md text-on-surface">Email address</span>
        {/* The field announces itself: 2px accent border + soft accent halo
            (ring-4 = the same 4px spread the halo always was, now off tokens). */}
        <Input
          ref={emailRef}
          value={email}
          onChange={(e) => setEmail(e.target.value)}
          aria-invalid={status?.kind === 'error' || undefined}
          aria-describedby={status?.kind === 'error' ? 'magic-link-error' : undefined}
          name="email"
          type="email"
          autoComplete="email"
          inputMode="email"
          placeholder={placeholder}
          required
          disabled={pending}
          className="border-2 border-on-primary-container ring-4 ring-primary/8"
        />
      </label>
      {/* text-on-primary!: tailwind-merge reads `text-label-md` (a font size) as
          a text colour and drops the Button's own text-on-primary, leaving dark
          text on the blue fill (3.82:1, and 1.96:1 in dark). Remove the `!` when
          cn() learns the type scale (G1 token sweep). */}
      <Button type="submit" disabled={pending} className="w-full font-label-md text-label-md text-on-primary!">
        <Icon name="mail" className="text-[calc(0.875rem*var(--text-scale))]" />
        {pending ? 'Sending…' : submitLabel}
      </Button>
      {status?.kind === 'success' && <AuthStatusMessage status={status} />}
      {failures >= 2 && helpAfterFailures}
    </form>
  );
}
