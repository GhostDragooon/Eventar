'use server';

// Attendee sign-in via native email OTP. Parallels app/login/actions.ts
// (staff sign-in), same signInWithOtp mechanic, different redirect
// destination — attendees land on /account/registrations, not /dashboard, so the
// existing proxy.ts staff gate never touches them. (2026-09-21: default
// changed from /account to /account/record; 2026-11-01: to /account/registrations, the
// doctrine's attendee home — History is the past-events page.)
//
// Plan §7.4 + Q1 (2026-08-30 Stage C decision): separate /account/sign-in
// page using signInWithOtp is the attendee door
// (register-as-guest still works via the public event form; account +
// claim + profile is a different door).

import { supabaseAnonServer } from '@/lib/supabase/server';
import { getRequestOrigin } from '@/lib/origin';
import { magicLinkRefusal } from '@/lib/doorRateLimit';
import { attendeeNextPath } from './attendeeNext';

export async function sendAttendeeMagicLink(
  formData: FormData,
): Promise<{ ok: true } | { error: string }> {
  const email = String(formData.get('email') ?? '').trim().toLowerCase();
  if (!email || !/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(email)) {
    return { error: 'Please enter a valid email address.' };
  }

  // A limited caller is told how long to wait; the text is the same for any address.
  const refusal = await magicLinkRefusal(email);
  if (refusal) return { error: refusal };

  // Optional post-sign-in destination the caller passed as a hidden form
  // field. attendeeNextPath (./attendeeNext.ts) is the open-redirect guard
  // (safeNextPath, lib/authDoor.ts) narrowed to the attendee audience: a path on
  // this origin inside the attendee area only, so /dashboard and /login are as
  // dead as //evil.example; anything else drops to the default. Walk-in flow
  // round-trips /events/[id] this way, and the sign-up door routes through
  // /account/complete?next=... so the first-run wizard hands on to it.
  const nextPath = attendeeNextPath(String(formData.get('next') ?? '')) ?? '/account/registrations';

  const origin = await getRequestOrigin();
  const supabase = await supabaseAnonServer();

  // shouldCreateUser: true — attendees who have never signed in yet must
  // be able to create their account from this door. Staff /login keeps the
  // default (also true): a provisioned or invited staff member has no auth
  // user until that first link, so turning it off would lock them out.
  // emailRedirectTo carries ?next=<path> so /auth/callback lands the
  // attendee where the caller intended (default /account); the callback
  // re-validates the param.
  const { error } = await supabase.auth.signInWithOtp({
    email,
    options: {
      shouldCreateUser: true,
      emailRedirectTo: `${origin}/auth/callback?next=${encodeURIComponent(nextPath)}`,
    },
  });

  // Never leak whether an email already exists. Same response either way.
  if (error) {
    console.error('[sendAttendeeMagicLink] supabase error', {
      name: error.name,
      status: error.status,
      code: (error as { code?: string }).code,
    });
    return { error: 'Could not send link right now. Try again.' };
  }
  return { ok: true };
}
