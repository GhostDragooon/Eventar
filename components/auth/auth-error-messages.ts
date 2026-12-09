// Kept in sync with the production dictionary in app/login/page.tsx
// (URL_ERROR_MESSAGES) — that one is inline/unexported, this is the
// reusable copy for the ported auth components.
//
// Two codes have audience-dependent copy: `not_authorized` (attendees are
// self-serve — there's no allowlist) and `unavailable` (mentions "organizer
// access", which is meaningless on the attendee door). The remaining two
// (`missing_code`, `exchange_failed`) are neutral and shared verbatim.
// `not_organiser` is organiser-door only (proxy.ts never sends an attendee
// there), so it has no attendee entry.
export type AuthAudience = 'organizer' | 'attendee';

// Wrong-door line (Ivan 2026-11-01): the same words for every reason an organiser log-in cannot proceed, so it never
// says whether the email is on a staff list, and no password language (the door is magic-link only). The nav's Log in
// pill is the attendee door; /login adds a Sign up link under the form when this message shows.
const ORGANISER_WRONG_DOOR =
  "We could not log you in as an organiser. If you attend events, use Log in at the top of the page, or Sign up instead.";

const AUTH_ERROR_MESSAGES_ORGANIZER: Readonly<Record<string, string>> = {
  missing_code: 'This log-in link has expired or was already used. Request a new one below.',
  exchange_failed:
    "This log-in link could not be completed. It may have expired, or been opened in a different browser or app from the one you asked for it in. Request a new link below and open it in the same browser.",
  not_authorized: ORGANISER_WRONG_DOOR,
  unavailable:
    'We could not check your organizer access just now. This is on our side — please try again in a moment.',
  // `staff` allows one email in two organisations; the single-row read then fails (PGRST116) and proxy.ts
  // sends the person here. Not a transient outage, so no "try again". Organiser door only (CX-07).
  multiple_organisations:
    "Your account belongs to more than one organisation, which is not supported yet. Ask Eventar support.",
  // proxy.ts keeps the session of a signed-in non-organiser and sends them to
  // /login?error=not_organiser. With a session /login shows its practitioner
  // panel instead; this line is what a visitor with no session sees.
  not_organiser: ORGANISER_WRONG_DOOR,
  // proxy.ts sends any signed-in session whose address is not confirmed here, before it looks at the staff table,
  // so the line is the same for everyone and says nothing about staff membership.
  email_unconfirmed:
    "Your email address is not confirmed yet. Open the confirmation email we sent you, or request a new log-in link below.",
};

const AUTH_ERROR_MESSAGES_ATTENDEE: Readonly<Record<string, string>> = {
  missing_code: 'This log-in link has expired or was already used. Request a new one below.',
  exchange_failed:
    "This log-in link could not be completed. It may have expired, or been opened in a different browser or app from the one you asked for it in. Request a new link below and open it in the same browser.",
  not_authorized: 'This email is not recognised. Sign up first by registering for an event.',
  unavailable:
    'We could not verify your account just now. This is on our side — please try again in a moment.',
  // Set by /account/sign-in itself, never by a URL: the browser still held a
  // session the server had already ended (abuse-tier revoke, sign-out on
  // another device, expiry). Q45, 2026-10-14.
  session_ended:
    'Your previous session has ended (for example, for your security after repeated rapid attempts, or after signing out on another device). Log in again to continue.',
};

/** @deprecated Prefer `resolveAuthError(code, audience)`. Kept for callers that predate the audience param. */
export const AUTH_ERROR_MESSAGES = AUTH_ERROR_MESSAGES_ORGANIZER;

export function resolveAuthError(code: string | null, audience: AuthAudience = 'organizer'): string | null {
  if (!code) return null;
  const dict = audience === 'attendee' ? AUTH_ERROR_MESSAGES_ATTENDEE : AUTH_ERROR_MESSAGES_ORGANIZER;
  return dict[code] ?? 'Log-in could not be completed. Request a new link below.';
}
