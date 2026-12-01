// Guided account-completion flow. Forced destination for any practitioner
// whose account is incomplete (redirect wired in /account, /account/profile,
// /account/claim via lib/accountCompleteness.ts).
//
// Plan: docs/plans/2026-09-16-practitioner-account-creation-plan.md Phase 5.
// Frontend pipeline run (impeccable-design-polish -> hallmark ->
// frontend-design -> stitch/design-taste/high-end/gpt-taste -> ui-ux-pro-max
// -> emilkowalski-motion): the four stage-3 taste skills and the two
// stage-2 skills all target landing/marketing pages (macrostructure, hero,
// nav/footer archetypes, AIDA) — none apply to a signed-in compliance-gate
// form using an already-locked design system (vault Q32). design-taste-
// frontend explicitly lists "multi-step forms / wizards" as out of scope.
// ui-ux-pro-max's Forms + Navigation categories are the one directly
// applicable stage: step indicator, back navigation, progressive
// disclosure — all in CompleteClient. Motion: emilkowalski-motion's
// restrained-transform-only guidance, no library (this app has none
// installed). review-animations could not run (disable-model-invocation —
// reserved for /review-animations).
//
// This page does NOT run the isAccountComplete redirect guard itself (that
// would infinite-loop). If the caller is ALREADY complete AND has declared a
// licence, it redirects instead of showing the flow again. A complete account
// with no licence stays and resumes at step 4: a reload there must keep the
// licence and photo step, and the photo can be added nowhere else.
//
// That guard must not fire on a Server Action's own re-render of this same
// route: whichever step saves last flips completeness to true (usually the
// professional profile; a licence is optional, so step 4 is only reached from
// step 3 in the same visit), so that POST would otherwise trigger this page's
// redirect mid-action — skipping the licence step and the wizard's own "Done"
// button entirely. `next-action` is Next's
// own request header identifying that a render is happening as a Server
// Action response, not a fresh navigation (confirmed against
// node_modules/next/dist/client/components/app-router-headers.js:
// ACTION_HEADER = 'next-action') — a real BROWSER navigation (bookmark, back
// button) never carries it, so the bounce-if-already-complete behavior is
// unchanged for them. (An arbitrary HTTP client could set this header on a
// plain GET; harmless here — this check is a routing convenience, not an
// authorization control, per lib/accountCompleteness.ts's own header, and
// every step it would let through is idempotent against the caller's own
// already-authenticated account.)

import { redirect } from 'next/navigation';
import { headers } from 'next/headers';
import { supabaseServer } from '@/lib/supabase/server';
import { isAccountComplete } from '@/lib/accountCompleteness';
import { getMyAccountAndProfile, listMyLicences } from '../actions';
import { wizardLandingPath } from '../sign-in/attendeeNext';
import { CompleteClient } from './CompleteClient';
import { AccountShell } from '@/components/shell/AccountShell';
import type { AccreditingBodyView } from '../schema';
import type { ControlledListOption } from './schema';

export const metadata = {
  title: 'Complete your account',
};

export default async function CompleteAccountPage({
  searchParams,
}: {
  searchParams: Promise<{ next?: string }>;
}) {
  // Where the visitor was going before the wizard (spec 001 FR-005), set by the
  // sign-up door: carried through every redirect below and handed to the client
  // for "Done". Read from the query, so it is gated here: an attendee path
  // other than the wizard itself, or nothing (which means the record).
  const landing = wizardLandingPath((await searchParams).next);
  const here = landing ? `/account/complete?next=${encodeURIComponent(landing)}` : '/account/complete';

  const supabase = await supabaseServer();
  // eslint-disable-next-line no-restricted-syntax -- no-session and call-failed collapse to "must sign in"
  const { data: authRes } = await supabase.auth.getUser();
  if (!authRes?.user) {
    redirect(`/account/sign-in?next=${encodeURIComponent(here)}`);
  }

  const emailConfirmed = authRes.user.email_confirmed_at != null;
  const completeness = await isAccountComplete(authRes.user.id, emailConfirmed);
  const isActionRerender = (await headers()).has('next-action');
  if (completeness.complete && completeness.licence && !isActionRerender) {
    redirect(landing ?? '/account/registrations');
  }

  const [accountResult, licencesResult, bodiesResult, professionsResult, positionsResult, specialtiesResult] =
    await Promise.all([
      getMyAccountAndProfile(),
      listMyLicences(),
      supabase
        .from('accrediting_bodies')
        .select('id, short_name, full_name, jurisdiction')
        .eq('status', 'active')
        .order('short_name', { ascending: true }),
      supabase.from('professions').select('code, label_en').order('display_order', { ascending: true }),
      supabase.from('positions').select('code, label_en').order('display_order', { ascending: true }),
      supabase.from('specialties').select('code, profession_code, label_en').order('display_order', { ascending: true }),
    ]);

  if (!accountResult.ok) {
    const errorParam = accountResult.error === 'not_authorized' ? 'not_authorized' : 'unavailable';
    redirect(`/account/sign-in?error=${errorParam}&next=${encodeURIComponent(here)}`);
  }

  const bodies: AccreditingBodyView[] = (bodiesResult.data ?? []) as AccreditingBodyView[];
  const professions: ControlledListOption[] = professionsResult.data ?? [];
  const positions: ControlledListOption[] = positionsResult.data ?? [];
  const specialties: (ControlledListOption & { profession_code: string | null })[] = specialtiesResult.data ?? [];

  // Resume where the caller left off — Consent -> Identity -> Professional ->
  // Licence — rather than always restarting at step 1. A caller who already
  // has identity + consents but is missing only a licence shouldn't re-click
  // through three done steps.
  const initialStep = !completeness.consents
    ? 1
    : !completeness.identity
      ? 2
      : !completeness.profile
        ? 3
        : 4;

  return (
    <AccountShell variant="onboarding" email={authRes.user.email ?? undefined}>
      <div className="mx-auto w-full max-w-reading px-grid-margin py-xl">
        <CompleteClient
          initialStep={initialStep}
          initialAccount={accountResult.data.account}
          initialProfile={accountResult.data.profile}
          initialLicences={licencesResult.ok ? licencesResult.data.licences : []}
          activeBodies={bodies}
          professions={professions}
          positions={positions}
          specialties={specialties}
          next={landing ?? undefined}
        />
      </div>
    </AccountShell>
  );
}
