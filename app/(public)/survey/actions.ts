'use server';

import { revalidatePath } from 'next/cache';
import { supabaseAdmin } from '@/lib/supabase/admin';
import { isValidRegistrationCode } from '@/lib/registrationCode';
import { isSessionBlockKind } from '@/lib/agenda';
import { rateLimitByIp } from '@/lib/rateLimit';
import { surveyInputSchema, type SubmitSurveyResult } from './schema';

/**
 * Public survey submission via /survey?code=WK-XXXX. No auth — the code IS the
 * bearer token. Admin client because anon has no insert policy on
 * survey_responses. Server re-validates eligibility (event published + attended)
 * — never trusts the page render. One survey per registration is enforced by the
 * registration_id UNIQUE constraint; a unique-violation maps to a friendly
 * "already submitted" (fail-visible, idempotent).
 */
export async function submitSurvey(
  code: string,
  rawAnswers: unknown,
): Promise<SubmitSurveyResult> {
  if (!isValidRegistrationCode(code)) return { error: 'Invalid code format.' };

  // Brute-force defense: cap per-IP submissions before any DB work.
  const limit = await rateLimitByIp('submitSurvey', { windowMs: 60_000, max: 10 });
  if (!limit.allowed) return { error: 'Too many attempts. Please try again in a moment.' };

  const parsed = surveyInputSchema.safeParse(rawAnswers);
  if (!parsed.success) return { error: 'Some answers were invalid. Please review and resubmit.' };
  const answers = parsed.data;

  const admin = supabaseAdmin();

  // Re-check eligibility server-side.
  type RegRow = {
    id: string;
    status: string;
    events: { id: string; status: string } | Array<{ id: string; status: string }> | null;
  };
  const { data: reg, error: lookupErr } = (await admin
    .from('registrations')
    .select('id, status, events!inner(id, status)')
    .eq('registration_code', code)
    .maybeSingle()) as { data: RegRow | null; error: unknown };
  if (lookupErr) {
    // Fail visibly (Rule 12) — log server-side, return friendly copy so the form's
    // error-state branch renders instead of Next's default error UI.
    // Log only code + message: PG/PostgREST `details` can echo row data (PII), Rule 10.
    const e = lookupErr as { code?: string; message?: string };
    console.error('[submitSurvey] registration lookup failed', { code: e.code, message: e.message });
    return { error: "We could not save your feedback. Please check your connection and try again." };
  }
  if (!reg || !reg.events) return { error: 'This code is not recognised.' };
  const event = Array.isArray(reg.events) ? reg.events[0] : reg.events;
  if (!event || event.status !== 'published') return { error: 'This code is not recognised.' };
  if (reg.status !== 'attended') return { error: 'The survey opens once you have been checked in.' };

  // Q2 (G1): a uuid answer must be a SESSION agenda block of THIS event —
  // never trust the client's option list (a crafted POST could submit a
  // coffee-break id or another event's block). 'general' / omitted need no lookup.
  let valuableBlockId: string | null = null;
  let valuableOverall = false;
  if (answers.valuable_session === 'general') {
    valuableOverall = true;
  } else if (answers.valuable_session) {
    const { data: block, error: blockErr } = await admin
      .from('agenda_blocks')
      .select('id, event_id, kind')
      .eq('id', answers.valuable_session)
      .maybeSingle();
    if (blockErr) {
      // Log only code + message (Rule 10) — PG error `details` can echo row data.
      const e = blockErr as { code?: string; message?: string };
      console.error('[submitSurvey] block lookup failed', { code: e.code, message: e.message });
      return { error: "We could not save your feedback. Please check your connection and try again." };
    }
    if (!block || block.event_id !== event.id || !isSessionBlockKind(block.kind)) {
      return { error: 'That session is not part of this event. Please review and resubmit.' };
    }
    valuableBlockId = block.id;
  }

  const { error: insertErr } = await admin.from('survey_responses').insert({
    registration_id: reg.id,
    event_id: event.id,
    session_format: answers.session_format ?? null,
    valuable_block_id: valuableBlockId,
    valuable_overall: valuableOverall,
    value_proposition: answers.value_proposition ?? null,
    expectations: answers.expectations ?? null,
    future_preferences: answers.future_preferences,
  });

  if (insertErr) {
    // 23505 = unique_violation on registration_id → already submitted.
    if ((insertErr as { code?: string }).code === '23505') {
      return { error: "You have already submitted this survey." };
    }
    // Log only code + message (Rule 10) — PG error `details` can echo row data.
    const e = insertErr as { code?: string; message?: string };
    console.error('[submitSurvey] insert failed', { code: e.code, message: e.message });
    return { error: "We could not save your feedback. Please check your connection and try again." };
  }

  revalidatePath('/survey');
  return { ok: true };
}
