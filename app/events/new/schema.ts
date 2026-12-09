import { z } from 'zod';

// Whole-event format — drives the programme home's filter chip row. Distinct
// from KINDS below, which is the per-agenda-block "Event type".
export const EVENT_FORMATS = [
  'conference', 'symposium', 'seminar', 'lecture', 'workshop', 'webinar', 'other',
] as const;
export type EventFormat = typeof EVENT_FORMATS[number];

// Agenda block types — 2026-09-13 taxonomy locked by Ivan ("VENTAR — AGENDA
// BLOCK TYPES INSTRUCTION"). Primary + secondary are the UI-facing types;
// the last four are legacy-only (dropped from the UI, kept so existing rows
// stay valid — webinar is a delivery mode not a block type, scientific_program
// is too vague, transition is superseded by Break, seminar was folded into
// the new primary/secondary list without a direct replacement).
export const KINDS = [
  // primary (always-visible chips)
  'keynote','lecture','symposium','panel','workshop',
  'case_presentation','oral_abstract','debate','break','other',
  // secondary (behind "More")
  'roundtable','masterclass','case_discussion','case_competition',
  'poster_session','moderated_poster','meet_the_expert','fireside_chat',
  'opening_ceremony','closing_ceremony','awards',
  // legacy — not offered in the UI
  'seminar','webinar','scientific_program','transition',
] as const;

// Wave 2 — partner reference for hosted_by / organized_by. URL is optional
// (some partners just have a name). Empty string normalises to undefined so
// the DB sees null rather than ''. Hard cap at 8 partners per side to keep
// the PE strip layout readable.
export const EVENT_DATE_PAST = 'The event date is in the past. Choose today or a later date. Nothing was saved.';
export const EVENT_DATE_PAST_PUBLISH = 'The event date is in the past. Change the date to today or later, then publish. Nothing was published.';

export const PARTNER_LINK_MESSAGE = 'Enter a full web address that starts with https:// or http://.';
const PARTNER_LINK_LONG_MESSAGE = 'Use a web address of 500 characters or fewer.';
const partnerSchema = z.object({
  name: z.string().trim().min(1, 'Partner name required').max(80),
  url: z
    .string()
    .trim()
    .max(500, PARTNER_LINK_LONG_MESSAGE)
    .optional()
    .transform((v) => (v === '' || v === undefined ? undefined : v))
    .pipe(
      z
        .string()
        .refine((v) => /^https?:\/\//i.test(v) && z.string().url().safeParse(v).success, PARTNER_LINK_MESSAGE)
        .optional(),
    ),
});
/** Blank, or a link the server will accept. The form asks the same schema before it sends. */
/** Why a partner link cannot be accepted, or null. An empty link is accepted. */
export const partnerLinkError = (url: string) => partnerSchema.shape.url.safeParse(url).error?.issues[0]?.message ?? null;
export type Partner = z.infer<typeof partnerSchema>;
export const PARTNER_MAX = 8;

const topicSchema = z.object({
  title: z.string().trim().min(1, 'Every topic needs a title.').max(200),
  speaker_name: z.string().trim().min(1, 'Every topic needs a speaker name.').max(100),
  speaker_credential: z.string().trim().max(120).optional().default(''),
  speaker_affiliation: z.string().trim().max(120).optional().default(''),
});

// A block saves in start-time order, so a block without a start time cannot be placed. The form never sends one.
const BLOCK_START_REQUIRED = 'Every agenda block needs a start time.';
const BLOCK_END_REQUIRED = 'Every agenda block needs an end time.';

export const blockInputSchema = z.object({
  // Present on a block that already exists: update_event_with_blocks updates that row instead of replacing it,
  // so its id (and any survey answer pointing at it) survives a save. Absent = a new block.
  id: z.string().uuid().optional(),
  start_time: z.string({ error: BLOCK_START_REQUIRED }).datetime({ error: BLOCK_START_REQUIRED }),
  end_time: z.string().datetime({ error: BLOCK_END_REQUIRED }),
  kind: z.enum(KINDS),
  title: z.string().trim().min(1, 'Every agenda block needs a title.').max(200),
  host: z.string().trim().max(120).optional().default(''),
  topics: z.array(topicSchema).default([]),
  notes: z.string().max(2000).optional().default(''),
  display_order: z.number().int().nonnegative().default(0),
  // Sponsored / industry-supported toggle — not a separate kind (instruction
  // §5). sponsor_name is only meaningful when sponsored is true.
  sponsored: z.boolean().default(false),
  sponsor_name: z.string().trim().max(200).optional().default(''),
})
.refine(d => Number.isNaN(Date.parse(d.start_time)) || new Date(d.end_time) > new Date(d.start_time), {
  // (an unreadable start is already reported on start_time; a second "end must be after start" would mislead)
  message: 'Block end must be after start', path: ['end_time'],
})
.refine(d => !(d.kind === 'break' || d.kind === 'transition') || d.topics.length === 0, {
  message: 'Break/transition blocks must not have topics', path: ['topics'],
});

export const eventInputSchema = z.object({
  title: z.string().trim().min(1, 'Event name required').max(200),
  topic: z.string().trim().max(80).optional().default(''),
  description: z.string().max(4000).optional().default(''),
  start_time: z.string().datetime(),
  end_time: z.string().datetime(),
  venue_name: z.string().trim().min(1, 'Pick a venue from the dropdown').max(200),
  venue_address: z.string().trim().max(300).optional().default(''),
  city: z.string().trim().min(1).max(120),
  region: z.string().trim().max(120).optional().default(''),
  country: z.string().trim().min(1).max(120),
  latitude: z.coerce.number().min(-90).max(90),
  longitude: z.coerce.number().min(-180).max(180),
  max_attendees: z.coerce.number().int().positive().optional(),
  hosted_by:    z.array(partnerSchema).max(PARTNER_MAX).default([]),
  organized_by: z.array(partnerSchema).max(PARTNER_MAX).default([]),
  hero_image_url: z
    .string()
    .trim()
    .max(500)
    .optional()
    .default(''),
  // Editor v4: explicit registration window (open → close) + the profession
  // category behind the dashboard tag / public-list tabs. All optional.
  registration_open_at:  z.string().datetime().optional(),
  registration_close_at: z.string().datetime().optional(),
  // WP5 E1 (2026-09-05) — profession categories aligned to Eventar's HK medical
  // CPD audience: medicine_dentistry / allied_health / other. Old cross-industry
  // keys (life_sciences / engineering / finance / technology) are removed. No
  // events use them (WP5 E1 rename shipped alongside; the public /events tabs
  // and this picker were mismatched between shipping and now, guaranteeing every
  // non-All tab was empty). If any legacy row exists with an old key, it fails
  // this validate — that's the intended fail-visibly (Rule 12) posture: an
  // organiser sees the mismatch and picks a valid category on next save.
  category: z.enum(['medicine_dentistry', 'allied_health', 'other']).optional(),
  // Whole-event format (programme home chip filter). Nullable is legitimate —
  // existing events have none, and older organisers may skip it.
  format: z.enum(EVENT_FORMATS).nullable().optional(),
  // How attendance is captured at the door. `self_serve` is the only half the
  // form offers: nothing reads `staff` (mark_attended has no flag check), so a
  // staff toggle would be a control that does nothing — the form sends
  // `staff: true` constant, which is the accurate description of reality.
  //
  // The default MUST match events.checkin_modes' column default. Both event
  // RPCs are full-replace, so a drift between the two defaults would silently
  // change how the door works on a no-edit Save.
  checkin_modes: z
    .object({ staff: z.boolean(), self_serve: z.boolean() })
    .default({ staff: true, self_serve: false }),
})
.refine(d => new Date(d.end_time) > new Date(d.start_time), {
  message: 'End time must be after start time', path: ['end_time'],
})
.refine(
  d => !d.registration_open_at || !d.registration_close_at ||
    new Date(d.registration_close_at) > new Date(d.registration_open_at),
  { message: 'Registration must close after it opens', path: ['registration_close_at'] },
);

/**
 * Block issues named by the block's title. `path[0]` is the block's position in the start-sorted list the action
 * receives, a number the organiser never sees on screen, so it never reaches the message. `path.slice(1)` keeps the
 * field for the generic zod messages (a too-long host reads differently from a too-long title).
 */
export function blockZodErrors(issues: z.ZodIssue[], blocks: unknown[]): string {
  return issues
    .map((i) => {
      const at = typeof i.path[0] === 'number' ? (blocks[i.path[0]] as { title?: unknown } | undefined)?.title : undefined;
      const name = typeof at === 'string' && at.trim() ? `Agenda block “${at.trim()}”` : 'An agenda block';
      const field = i.path.slice(1).join('.');
      return `${name}${field ? ` (${field})` : ''}: ${i.message}`;
    })
    .join('; ');
}

export type EventInput = z.infer<typeof eventInputSchema>;
export type BlockInput = z.infer<typeof blockInputSchema>;
