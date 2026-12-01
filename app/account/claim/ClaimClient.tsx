'use client';

// Explicit-button claim UX (Stage C decision Q3). Renders a card explaining
// what "link past registrations" means, a Claim button, and a result surface
// that distinguishes "we linked N" from "nothing to link".

import { useState, useTransition } from 'react';
import Link from 'next/link';
import { Button } from '@/components/ui/button';
import { claimMyRegistrations } from '../actions';
import { claimErrorCopy } from '../claimErrorCopy';

type Status =
  | null
  | { kind: 'linked'; count: number }
  | { kind: 'nothing' }
  | { kind: 'error'; message: string };

export function ClaimClient({
  email,
  emailVerified,
}: {
  email: string;
  emailVerified: boolean;
}) {
  const [status, setStatus] = useState<Status>(null);
  const [pending, startTransition] = useTransition();

  function onClaim() {
    setStatus(null);
    startTransition(async () => {
      const result = await claimMyRegistrations();
      if (!result.ok) {
        // H4 — one dictionary; do NOT branch per-caller. Copy for
        // email_unverified now says the actual next step (check inbox) —
        // matches what AccountClient shows for the same error.
        setStatus({ kind: 'error', message: claimErrorCopy(result.error) });
        return;
      }
      setStatus(
        result.data.claimed > 0
          ? { kind: 'linked', count: result.data.claimed }
          : { kind: 'nothing' },
      );
    });
  }

  return (
    <div className="space-y-md">
      <header className="space-y-xs">
        <p className="text-label-md font-semibold m-0">
          <span className="text-[color:var(--on-primary-container)]">Account</span>
        </p>
        <h1 className="font-headline-lg text-headline-lg text-on-surface m-0">
          Link past registrations
        </h1>
      </header>

      <section className="bg-surface-container-lowest border border-outline-variant rounded-card p-lg shadow-sm space-y-md">
        <div className="flex items-start gap-md">
          <div
            aria-hidden
            className="w-10 h-10 rounded-full bg-primary-fixed text-primary-ink flex items-center justify-center shrink-0"
          >
            <span className="material-symbols-outlined text-[calc(1.25rem*var(--text-scale))]">link</span>
          </div>
          <div className="min-w-0 flex-1">
            <h2 className="font-headline-sm text-title-lg text-on-surface m-0 [overflow-wrap:anywhere]">
              Guest registrations under {email || 'your email'}
            </h2>
            <p className="font-body-md text-body-md text-on-surface-variant mt-xs">
              Registrations you made as a guest move to this account, so held{' '}
              <abbr title="Continuing medical education">CME</abbr>/<abbr title="Continuing professional development">CPD</abbr> points can release.
            </p>
          </div>
        </div>

        {!emailVerified && (
          <div
            role="status"
            aria-live="polite"
            className="font-body-md text-body-md text-on-warning-container bg-warning-container border border-warning-container rounded-lg px-md py-sm flex items-start gap-sm"
          >
            <span className="material-symbols-outlined text-[calc(1.125rem*var(--text-scale))] mt-[0.125rem]" aria-hidden>
              info
            </span>
            <span className="flex-1">
              Verify your email first.{' '}
              <Link href="/account" className="font-semibold text-primary-ink underline">
                Resend the link
              </Link>
            </span>
          </div>
        )}

        {status?.kind === 'linked' && (
          <div
            role="status"
            aria-live="polite"
            className="font-body-md text-body-md text-on-success-container bg-success-container border border-success-container rounded-lg px-md py-sm flex items-start gap-sm"
          >
            <span className="material-symbols-outlined text-[calc(1.125rem*var(--text-scale))] mt-[0.125rem]" aria-hidden data-fill="1">
              check_circle
            </span>
            <span className="flex-1">
              Linked {status.count} past {status.count === 1 ? 'registration' : 'registrations'} to your account.
            </span>
          </div>
        )}

        {status?.kind === 'nothing' && (
          <div
            role="status"
            aria-live="polite"
            className="font-body-md text-body-md text-on-surface-variant bg-surface-container border border-outline-variant rounded-lg px-md py-sm flex items-start gap-sm"
          >
            <span className="material-symbols-outlined text-[calc(1.125rem*var(--text-scale))] mt-[0.125rem]" aria-hidden>
              info
            </span>
            <span className="flex-1">
              No past guest registrations found under your email.{' '}
              <Link href="/account" className="font-semibold text-primary-ink underline">
                Back to account
              </Link>
              .
            </span>
          </div>
        )}

        {status?.kind === 'error' && (
          <div
            role="status"
            aria-live="polite"
            className="font-body-md text-body-md text-on-error-container bg-error-container border border-error-container rounded-lg px-md py-sm"
          >
            {status.message}
          </div>
        )}

        <div className="flex items-center justify-between flex-wrap gap-x-md gap-y-lg">
          <Link
            href="/account"
            className="tap-44 text-base font-semibold text-primary-ink hover:underline"
          >
            Back to account
          </Link>
          <Button type="button" onClick={onClaim} disabled={pending || !emailVerified}>
            {pending ? 'Linking…' : 'Link past registrations'}
          </Button>
        </div>
      </section>
    </div>
  );
}
