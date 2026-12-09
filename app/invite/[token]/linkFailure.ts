// Shared by the page and its Server Action. A 'use server' file may only export async functions.

export const INVALID_INVITE_LINK =
  "This invite link is not valid. Check that you copied all of it, or ask your admin for a new one.";

/** create_invite_token makes base64url of 24 random bytes. Anything else cannot be a real link (cut or mistyped). */
export const isInviteToken = (token: string) => /^[A-Za-z0-9_-]{32}$/.test(token);
