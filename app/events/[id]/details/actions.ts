'use server';

import { revalidatePath } from 'next/cache';
import { z } from 'zod';
import { canWriteEvent, requireStaff } from '@/lib/auth';
import { eventWriteRefusal } from '@/lib/lifecycle/eventLifecycle';
import { supabaseServer } from '@/lib/supabase/server';

const inputSchema = z.object({
  // datetime-local form input arrives as 'YYYY-MM-DDTHH:mm' (no seconds, no tz)
  // — accept that OR a full ISO string. Empty/null clears the column.
  registration_close_at: z
    .union([z.string().min(1), z.literal(''), z.null()])
    .transform((v) => (v === '' || v == null ? null : v)),
});

type UpdateResult = { error?: string };

export async function updateRegistrationClose(
  eventId: string,
  registrationCloseAt: string | null,
): Promise<UpdateResult> {
  const staff = await requireStaff();

  const parsed = inputSchema.safeParse({ registration_close_at: registrationCloseAt });
  if (!parsed.success) {
    return { error: 'Invalid registration close timestamp.' };
  }
  const next = parsed.data.registration_close_at;

  let parsedDate: Date | null = null;
  if (next != null) {
    parsedDate = new Date(next);
    if (isNaN(parsedDate.getTime())) {
      return { error: 'Invalid registration close timestamp.' };
    }
  }

  const supabase = await supabaseServer();

  const { data: event, error: readError } = await supabase
    .from('events')
    .select('id, start_time, organisation_id, created_by')
    .eq('id', eventId)
    .maybeSingle();

  if (readError) {
    console.error('[updateRegistrationClose] failed', { code: readError.code });
    return { error: 'Could not save. Try again.' };
  }
  if (!event) return { error: 'Event not found.' };
  // Q51: before any write. This action had only requireStaff, so body_admin and auditor could change it.
  if (!canWriteEvent(staff, event)) return { error: eventWriteRefusal(staff.role) };

  if (parsedDate != null) {
    const startMs = new Date(event.start_time).getTime();
    if (parsedDate.getTime() >= startMs) {
      return { error: 'Registration close must be before event start.' };
    }
  }

  // .select('id') + .maybeSingle() lets us detect when the update affected 0
  // rows — which happens when RLS silently blocks (e.g. manager-role staff
  // trying to update an event they don't own). Without this check the action
  // would return success but the row would be unchanged. CLAUDE.md rule 12;
  // same pattern as publishEvent in /events/[id]/edit/actions.ts.
  const { data: updated, error: updateError } = await supabase
    .from('events')
    .update({ registration_close_at: parsedDate ? parsedDate.toISOString() : null })
    .eq('id', eventId)
    .select('id')
    .maybeSingle();

  if (updateError) {
    console.error('[updateRegistrationClose] failed', { code: updateError.code });
    return { error: 'Could not save. Try again.' };
  }
  if (!updated) return { error: 'Update failed — event not found or not owned by you.' };

  // Without revalidatePath the Server Component keeps the stale event prop on
  // the next render, so the page's lifecycle pill, action toolbar, and the
  // RegistrationCloseEditor's `dirty`/Saved indicator all stay wrong until a
  // full reload. Dashboard also groups events by lifecycle so invalidate it
  // too. Mirrors publishEvent's pattern in /events/[id]/edit/actions.ts.
  revalidatePath(`/events/${eventId}/details`);
  revalidatePath('/dashboard');
  return {};
}
