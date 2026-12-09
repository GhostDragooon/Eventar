'use client';

import Link from 'next/link';
import { Abbr } from '@/components/ui/Abbr';
import { NativeSelect } from '@/components/ui/native-select';
import { useRouter } from 'next/navigation';
import { useEffect, useRef, useState, useTransition } from 'react';
import { Button } from '@/components/ui/button';
import { Dialog } from '@/components/ui/Dialog';
import { EventWizardStepIndicator } from '@/components/event-form/EventWizardStepIndicator';

import BasicsSection, {
  CapacityField,
  type BasicsValue, basicsValid,
} from '@/components/event-form/BasicsSection';
import VenueSection, {
  venueValid,
} from '@/components/event-form/VenueSection';
import DateTimeSection, {
  type DateTimeValue, dateTimeValid,
} from '@/components/event-form/DateTimeSection';
import AgendaSection, {
  type BlockDraft, type BlockKind, type TopicDraft, agendaProblem, agendaValid,
} from '@/components/event-form/AgendaSection';
import {
  PartnersSection,
  serializePartners,
  partnerLinkProblem,
  type PartnerDraft,
} from '@/components/event-form/PartnersSection';
import { HeroImageSection } from '@/components/event-form/HeroImageSection';
import { DatePicker } from '@/components/event-form/DatePicker';
import { TimePicker15 } from '@/components/event-form/TimePicker15';
import { sortBlocksByStart } from '@/lib/agenda';
import { registrationWindow } from '@/lib/registrationWindow';
import type { Venue } from '@/lib/venue';
import { tzFromCoords } from '@/lib/tz';
import { formatMinutes24h } from '@/components/event-form/DateTimeSection';
import { PublishConfirmDialog } from '@/components/event-form/PublishConfirmDialog';
import { markDraftSaved, resetDraftStatus, setDraftDirty } from '@/lib/draftDirty';
import { publishFacts, type PublishFacts } from '@/lib/publishFacts';
import { shake } from '@/lib/motion/shake';
import { Icon } from '@/components/ui/Icon';

// `preview` is edit-mode only — same write path as `draft` (no status sent)
// but Save & Preview opens the public page in a new tab after save resolves.
// The status-carrying intents (`draft` | `publish`) stay create-mode-only.
type Intent = 'draft' | 'publish' | 'preview';

/**
 * Shape the form passes to `props.submit`. The form always builds the same
 * event/blocks payload; `status` is included only in create mode (the update
 * action deliberately ignores lifecycle — see updateAction.ts).
 */
export type SubmitPayload = {
  event: Record<string, unknown>;
  blocks: Array<Record<string, unknown>>;
  status?: 'draft' | 'published';
  /** Create-mode only. Written by set_event_cpd_config AFTER the event exists. */
  cpd?: { bodyId: string | null; hours: number | null };
};

export type CpdBodyOption = { id: string; full_name: string; short_name: string | null };

// `eventId` rides along only when the event WAS saved but something after it failed
// (its accreditation); the form then links to it instead of stranding the organiser.
// `blockIds` (edit mode) are the saved agenda blocks' ids in the order they were sent.
type SubmitResult = { ok: true; blockIds?: string[] } | { error: string; eventId?: string };

/**
 * Pre-fill shape the edit page sends in. Mirrors the event row's columns +
 * the agenda BlockDraft shape used internally. Kept loose at the boundary so
 * the parent can pass an enriched row without coupling to the section state.
 */
export type InitialEvent = {
  title: string;
  topic?: string | null;
  description?: string | null;
  max_attendees?: number | null;
  start_time: string;   // ISO
  end_time: string;     // ISO
  venue_name: string;
  venue_address?: string | null;
  city: string;
  region?: string | null;
  country: string;
  latitude: number;
  longitude: number;
  // Wave 2 — JSON arrays of {name, url?}. Always present (DB defaults to []).
  hosted_by?: Array<{ name: string; url?: string }>;
  organized_by?: Array<{ name: string; url?: string }>;
  // Wave 3 — public URL into event-hero-images bucket, null when unset.
  hero_image_url?: string | null;
  // Editor v4 — explicit registration window + profession category.
  registration_open_at?: string | null;
  registration_close_at?: string | null;
  category?: string | null;
  // Whole-event format — programme home chip filter. Distinct from the
  // agenda block's "Event type" (BlockKind).
  format?: string | null;
  // jsonb {staff, self_serve}. Kept loose at the boundary (the column has no
  // TS type of its own) but always present on a real row — the DB default is
  // NOT NULL {"staff": true, "self_serve": false}.
  checkin_modes?: { staff?: boolean; self_serve?: boolean } | null;
};

/**
 * Pre-fill shape for one agenda block: raw ISO start/end + the rest of the
 * row's primitive fields. The form derives HH:MM client-side via
 * parseLocalDateTime so the round-trip is symmetric — the server side
 * cannot derive HH:MM because the server tz (UTC on Vercel) is different
 * from the browser tz the encode side uses.
 */
export type InitialBlock = {
  id: string;
  start_time: string;   // ISO
  end_time: string;     // ISO
  kind: BlockKind;
  title: string;
  host: string | null;
  topics: Array<Partial<TopicDraft>>;
  notes: string | null;
  sponsored?: boolean | null;
  sponsor_name?: string | null;
};

type Props =
  | {
      mode: 'create';
      submit: (payload: SubmitPayload) => Promise<SubmitResult>;
      /**
       * Bodies this organisation may actually claim. Empty is a legitimate
       * state (authorised by nobody yet), and is NOT the same as a failed
       * lookup — the section says which.
       */
      cpdBodies: CpdBodyOption[];
      cpdBodiesUnavailable: boolean;
      /**
       * Whether this role may publish (canPublishEvents). False hides the
       * Publish button and says why, instead of offering a control that ends on
       * a refusal. Default true so existing callers are unchanged.
       */
      canPublish?: boolean;
      /** Whether this role may set CPD accreditation during event creation. */
      canSetAccreditation?: boolean;
    }
  | {
      mode: 'edit';
      eventId: string;
      initialEvent: InitialEvent;
      initialBlocks: InitialBlock[];
      submit: (payload: SubmitPayload) => Promise<SubmitResult>;
    };

/**
 * Derive the YYYY-MM-DD + start/end minutes-of-day from an ISO timestamp
 * pair, using the browser-local timezone the way the create-side encode does
 * (new Date(`${date}T${hh:mm}:00`).toISOString()). Pairing this `parseLocal`
 * with the existing `formatMinutes24h`-into-`new Date(...).toISOString()`
 * encode round-trips identically — the value you put in is the value the form
 * re-emits if the user doesn't touch the picker.
 */
function parseLocalDateTime(iso: string): { date: string; minutes: number } {
  const d = new Date(iso);
  const yyyy = d.getFullYear();
  const mm = String(d.getMonth() + 1).padStart(2, '0');
  const dd = String(d.getDate()).padStart(2, '0');
  return {
    date: `${yyyy}-${mm}-${dd}`,
    minutes: d.getHours() * 60 + d.getMinutes(),
  };
}

function initialBasicsFrom(e: InitialEvent | null): BasicsValue {
  if (!e) return { title: '', topic: '', description: '', capacity: '' };
  return {
    title: e.title ?? '',
    topic: e.topic ?? '',
    description: e.description ?? '',
    capacity: e.max_attendees != null ? String(e.max_attendees) : '',
  };
}

function initialVenueFrom(e: InitialEvent | null): Venue | null {
  if (!e) return null;
  return {
    venue_name: e.venue_name,
    venue_address: e.venue_address ?? '',
    city: e.city,
    region: e.region ?? '',
    country: e.country,
    latitude: e.latitude,
    longitude: e.longitude,
  };
}

function initialDateTimeFrom(e: InitialEvent | null): DateTimeValue {
  if (!e) return { date: '', startMinutes: null, endMinutes: null };
  const start = parseLocalDateTime(e.start_time);
  const end = parseLocalDateTime(e.end_time);
  return { date: start.date, startMinutes: start.minutes, endMinutes: end.minutes };
}

function initialPartnersFrom(
  rows: Array<{ name: string; url?: string }> | undefined,
): PartnerDraft[] {
  if (!rows || rows.length === 0) return [];
  return rows.map((r) => ({ name: r.name ?? '', url: r.url ?? '' }));
}

function hhmmLocal(iso: string): string {
  const d = new Date(iso);
  return `${String(d.getHours()).padStart(2, '0')}:${String(d.getMinutes()).padStart(2, '0')}`;
}

/**
 * Convert the raw block rows the edit page passes in into BlockDraft state.
 * Runs client-side so the HH:MM derivation uses the same browser-local tz
 * as the encode path (parseLocalDateTime + new Date(`${date}T${hh:mm}:00`)).
 * Doing this server-side would derive HH:MM under the Vercel function's UTC
 * clock, then the form would re-emit at browser-local on save — silent tz
 * drift on every no-edit Save.
 */
function initialBlocksFrom(rows: InitialBlock[]): BlockDraft[] {
  return rows.map((b) => ({
    localId: b.id,
    start: hhmmLocal(b.start_time),
    end: hhmmLocal(b.end_time),
    kind: b.kind,
    title: b.title,
    host: b.host ?? '',
    topics: b.topics.map((t) => ({
      title: t.title ?? '',
      speaker_name: t.speaker_name ?? '',
      speaker_credential: t.speaker_credential ?? '',
      speaker_affiliation: t.speaker_affiliation ?? '',
    })),
    notes: b.notes ?? '',
    sponsored: b.sponsored === true,
    sponsorName: b.sponsor_name ?? '',
  }));
}

export default function NewEventForm(props: Props) {
  const router = useRouter();
  const [pending, start] = useTransition();
  const [intent, setIntent] = useState<Intent | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [savedEventId, setSavedEventId] = useState<string | null>(null);
  // A validation failure is shown IN the section it names (round 2, user-lens 2026-10-09).
  const [fieldErr, setFieldErr] = useState<{ section: FieldSection; message: string } | null>(null);
  // Three steps in create mode, three free-jump sections in edit mode. Every panel stays mounted (hidden), so what
  // was typed on one step is still there on the next and the save sends the whole form.
  const [step, setStep] = useState<Step>(0);
  const moveFocus = useRef(false);
  const panelRefs = [useRef<HTMLDivElement>(null), useRef<HTMLDivElement>(null), useRef<HTMLDivElement>(null)];

  const initialEvent = props.mode === 'edit' ? props.initialEvent : null;

  const [basics, setBasics] = useState<BasicsValue>(() => initialBasicsFrom(initialEvent));
  const [venue, setVenue] = useState<Venue | null>(() => initialVenueFrom(initialEvent));
  const [datetime, setDatetime] = useState<DateTimeValue>(() => initialDateTimeFrom(initialEvent));
  const [blocks, setBlocks] = useState<BlockDraft[]>(
    () => (props.mode === 'edit' ? initialBlocksFrom(props.initialBlocks) : []),
  );
  // Database ids of the saved agenda blocks, by the block's in-form localId. A block loaded from the page has
  // localId === id; one added in this session gets its id from the save result. Sent back as `id` so the next save
  // updates the row instead of inserting a copy. Kept apart from `blocks` so a write-back cannot flip the dirty check.
  const [savedBlockIds, setSavedBlockIds] = useState<Record<string, string>>(
    () => (props.mode === 'edit' ? Object.fromEntries(props.initialBlocks.map((b) => [b.id, b.id])) : {}),
  );
  const [hostedBy, setHostedBy] = useState<PartnerDraft[]>(
    () => initialPartnersFrom(initialEvent?.hosted_by),
  );
  const [organizedBy, setOrganizedBy] = useState<PartnerDraft[]>(
    () => initialPartnersFrom(initialEvent?.organized_by),
  );
  const [showLinkErrors, setShowLinkErrors] = useState(false);
  const [heroImageUrl, setHeroImageUrl] = useState<string>(
    initialEvent?.hero_image_url ?? '',
  );
  const [category, setCategory] = useState<string>(initialEvent?.category ?? '');
  // Format UI removed from Section 2; the value is still read from
  // initialEvent (edit mode) and resubmitted unchanged so existing events
  // don't lose their format on save.
  const [format] = useState<string>(initialEvent?.format ?? '');
  // Self-serve check-in. `=== true` deliberately, matching the read side in
  // app/(public)/checkin/confirm/page.tsx — anything else is OFF, so a
  // malformed row can never render as enabled on one side and disabled on the
  // other.
  const [cpdBodyId, setCpdBodyId] = useState<string>('');
  const [cpdHours, setCpdHours] = useState<string>('');
  const [selfServe, setSelfServe] = useState<boolean>(
    initialEvent?.checkin_modes?.self_serve === true,
  );
  // Registration window (editor v4) — date + minutes pairs, encoded to ISO at
  // submit exactly like the event date/time pair.
  const [regOpen, setRegOpen] = useState<{ date: string; minutes: number | null }>(() => {
    if (!initialEvent?.registration_open_at) return { date: '', minutes: null };
    const p = parseLocalDateTime(initialEvent.registration_open_at);
    return { date: p.date, minutes: p.minutes };
  });
  const [regClose, setRegClose] = useState<{ date: string; minutes: number | null }>(() => {
    if (!initialEvent?.registration_close_at) return { date: '', minutes: null };
    const p = parseLocalDateTime(initialEvent.registration_close_at);
    return { date: p.date, minutes: p.minutes };
  });
  // Edit-mode success confirmation. Set after a successful Save; cleared on
  // the next submit attempt. Without this, router.refresh() repaints the
  // form to the same values and the user has no way to tell their click
  // landed (the protocol's "did I do the right thing?" failure mode).
  const [savedAt, setSavedAt] = useState<Date | null>(null);
  // What was on screen when that save went through. The "Saved." line below the buttons is true only while the
  // form still matches it; one more keystroke makes it stale, and the banner above already says so.
  const [savedSnapshot, setSavedSnapshot] = useState<string | null>(null);
  // Create mode: the Publish confirm (UX-01 pick a1). Save draft never opens it. The facts it shows depend on
  // "now", so they are worked out when it opens, and null means closed.
  const [confirmFacts, setConfirmFacts] = useState<PublishFacts | null>(null);
  // A save the agenda refused: every block shows its errors, touched or not, so the block the message names is red.
  const [agendaRefused, setAgendaRefused] = useState(false);
  // Cancel with unsaved changes asks before it throws them away.
  const [confirmDiscard, setConfirmDiscard] = useState(false);

  // Section refs for scroll-to-first-invalid. All three steps stay mounted (hidden when not current), so a problem on
  // another step is shown by opening that step first, then smooth-scrolling to the section. Keyed by section id.
  const essentialsRef = useRef<HTMLElement>(null);
  const agendaRef    = useRef<HTMLElement>(null);
  const regRef       = useRef<HTMLElement>(null);
  const cpdRef       = useRef<HTMLElement>(null);
  const errRef       = useRef<HTMLParagraphElement>(null);

  // The failing section scrolls itself into view; its alert then takes focus without a
  // second scroll, so keyboard and screen-reader users land on the message too.
  useEffect(() => {
    if (fieldErr) {
      const el = document.getElementById('form-field-error');
      el?.focus({ preventScroll: true });
      shake(el);
    }
  }, [fieldErr]);
  // A step the organiser moved to takes focus, so a keyboard or screen-reader user lands on it.
  useEffect(() => {
    if (moveFocus.current) {
      moveFocus.current = false;
      panelRefs[step]!.current?.focus();
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps -- panelRefs are stable refs
  }, [step]);
  // A server refusal takes focus.
  useEffect(() => {
    if (err) {
      errRef.current?.focus();
      shake(errRef.current);
    }
  }, [err]);

  const v1 = basicsValid(basics);
  const v2 = venueValid(venue);
  const v3 = dateTimeValid(datetime);
  const v4 = agendaValid(blocks, datetime.startMinutes, datetime.endMinutes);

  // Timezone hint: derived once per render from the picked venue's lat/long
  // via tz-lookup (pure, no I/O — same package the server action uses to
  // persist events.timezone, so this hint matches what gets stored on save).
  // Only shown once a venue is picked — before that the hint would be
  // meaningless and the user has no expectation of seeing one.
  const venueTz = venue ? safeTzFromVenue(venue) : null;

  // Edit mode: is the form different from what was last saved? The Publish card and the saved banner sit
  // outside this component and read the answer from lib/draftDirty. Every field the form submits is in here.
  const snapshot = JSON.stringify([basics, venue, datetime, blocks, hostedBy, organizedBy, heroImageUrl, category, selfServe, regOpen, regClose, cpdBodyId, cpdHours]);
  const snapshotRef = useRef(snapshot);
  useEffect(() => {
    snapshotRef.current = snapshot;
  });
  const baselineRef = useRef(snapshot);
  const editEventId = props.mode === 'edit' ? props.eventId : null;
  useEffect(() => {
    if (editEventId) resetDraftStatus(editEventId);
  }, [editEventId]);
  useEffect(() => {
    if (editEventId) setDraftDirty(editEventId, snapshot !== baselineRef.current);
  }, [editEventId, snapshot]);

  /** A refused link's messages go as soon as a partner row is edited; the next Save checks again. */
  const editPartners = (set: (rows: PartnerDraft[]) => void) => (rows: PartnerDraft[]) => {
    set(rows);
    if (!showLinkErrors) return;
    setShowLinkErrors(false);
    setErr(null);
  };

  /**
   * The first thing that stops a save, in section order, and the step it lives on. Continue asks the same question as
   * Save, so the two can never disagree: Continue stops only on a problem on the step it is leaving, Save on any.
   */
  function firstProblem(): Problem | null {
    // Every missing required item at once, pointing at the first one's section: one Save click per field read as
    // a form that never finishes complaining.
    const missing = [
      !v1 && 'event name',
      !v2 && 'venue',
      !datetime.date && 'date',
      datetime.startMinutes === null && 'start time',
      datetime.endMinutes === null && 'end time',
    ].filter(Boolean);
    if (missing.length > 0) {
      return { step: 0, section: !v1 ? 'basics' : 'venue', ref: essentialsRef, message: `Still needed to continue: ${missing.join(', ')}.` };
    }
    if (!v3) {
      return { step: 0, section: 'venue', ref: essentialsRef, message: 'The end time must be after the start time.' };
    }
    // The server refuses these too, but in schema paths. Say which link, in words, and mark it.
    const linkProblem = partnerLinkProblem('Hosted by', hostedBy) ?? partnerLinkProblem('Organised by', organizedBy);
    if (linkProblem) return { step: 0, links: true, message: linkProblem };
    if (!v4) {
      // agendaValid and agendaProblem run the same checks, so a failure always has a sentence.
      return { step: 1, section: 'agenda', ref: agendaRef, message: agendaProblem(blocks, datetime.startMinutes, datetime.endMinutes)! };
    }
    // Registration window: each bound needs BOTH date and time once touched;
    // when both bounds exist, close must be after open.
    const openIso = encodeBound(regOpen);
    const closeIso = encodeBound(regClose);
    const openPartial = (regOpen.date !== '') !== (regOpen.minutes != null);
    const closePartial = (regClose.date !== '') !== (regClose.minutes != null);
    if (openPartial || closePartial) {
      return { step: 2, section: 'reg', ref: regRef, message: 'Registration period needs both a date and a time for each bound.' };
    }
    if (openIso && closeIso && new Date(closeIso) <= new Date(openIso)) {
      return { step: 2, section: 'reg', ref: regRef, message: 'Registration must close after it opens.' };
    }
    // A chosen accrediting body needs its hours. Both-or-neither is the server's own
    // rule, and this used to be enforced by SILENTLY sending "no accreditation" when
    // one half was empty: the event was created unaccredited and no credit would ever
    // post, with no message (user-lens 2026-10-09; rule 12).
    if (props.mode === 'create' && cpdBodyId) {
      const hours = Number(cpdHours);
      if (cpdHours.trim() === '' || !Number.isFinite(hours) || hours <= 0 || hours > 24) {
        return { step: 2, section: 'cpd', ref: cpdRef, message: 'Enter the CPD hours (more than 0, up to 24) for the accrediting body, or set it back to “Not accredited”.' };
      }
    }
    return null;
  }

  function clearMessages() {
    setErr(null);
    setFieldErr(null);
    setShowLinkErrors(false);
    setAgendaRefused(false);
    setSavedEventId(null);
    setSavedAt(null);
  }

  /** Open the step the problem lives on and say it THERE. Buttons stay enabled (disabled-with-no-reason reads as "broken"). */
  function surface(p: Problem) {
    setStep(p.step);
    if (p.links) {
      setShowLinkErrors(true);
      setErr(p.message);
      // The field is marked on the next paint; the banner sits by Save, far from it.
      requestAnimationFrame(() => {
        const field = document.querySelector<HTMLInputElement>('input[aria-invalid="true"][aria-label$=" URL"]');
        field?.scrollIntoView?.({ block: 'center' });
        field?.focus({ preventScroll: true });
      });
      return;
    }
    if (p.section === 'agenda') setAgendaRefused(true);
    setFieldErr({ section: p.section!, message: p.message });
    // The section is hidden until the step renders, so scroll on the next frame.
    requestAnimationFrame(() => p.ref?.current?.scrollIntoView({ behavior: 'smooth', block: 'start' }));
  }

  function goTo(n: Step) {
    moveFocus.current = true;
    setStep(n);
  }

  function onContinue() {
    // Validation state only: a partial-save error and its "Open the saved event" link must survive a step change.
    setFieldErr(null);
    setShowLinkErrors(false);
    setAgendaRefused(false);
    const p = firstProblem();
    if (p && p.step <= step) {
      surface(p);
      return;
    }
    goTo((step + 1) as Step);
  }

  function onSubmit(nextIntent: Intent, confirmed = false) {
    clearMessages();
    // Validate in section order; on the first failure, open its step and explain it THERE.
    const problem = firstProblem();
    if (problem) {
      surface(problem);
      return;
    }
    const openIso = encodeBound(regOpen);
    const closeIso = encodeBound(regClose);
    // Publishing is one-way for now, so the first click only asks; the confirm's own button sends it.
    if (nextIntent === 'publish' && !confirmed) {
      setConfirmFacts(
        publishFacts({
          // dateTimeValid (checked above) ensured the date and both times exist.
          startIso: new Date(`${datetime.date}T${formatMinutes24h(datetime.startMinutes!)}:00`).toISOString(),
          timezone: venueTz,
          registrationOpenIso: openIso ?? null,
          nowMs: Date.now(),
        }),
      );
      return;
    }
    setIntent(nextIntent);

    // dateTimeValid ensured startMinutes and endMinutes are non-null and end > start.
    const startTime = formatMinutes24h(datetime.startMinutes!);
    const endTime   = formatMinutes24h(datetime.endMinutes!);
    const event = {
      title:         basics.title,
      topic:         basics.topic || undefined,
      description:   basics.description,
      max_attendees: basics.capacity || undefined,
      start_time:    new Date(`${datetime.date}T${startTime}:00`).toISOString(),
      end_time:      new Date(`${datetime.date}T${endTime}:00`).toISOString(),
      ...venue!,
      hosted_by:    serializePartners(hostedBy),
      organized_by: serializePartners(organizedBy),
      hero_image_url: heroImageUrl || undefined,
      registration_open_at:  openIso,
      registration_close_at: closeIso,
      category: category || undefined,
      format: format || undefined,
      // `staff` is constant-true, not a control: nothing in the product reads
      // it (mark_attended has no flag check), so a toggle for it would be
      // fabricated chrome. True is the accurate description of reality.
      checkin_modes: { staff: true, self_serve: selfServe },
    };
    // Saved in start-time order (no reorder control). The returned block ids come back in this order, so the id
    // write-back below maps through the same sorted list.
    const sortedBlocks = sortBlocksByStart(blocks);
    const blocksPayload = sortedBlocks.map((b, i) => ({
      id: savedBlockIds[b.localId],
      start_time: new Date(`${datetime.date}T${b.start}:00`).toISOString(),
      end_time:   new Date(`${datetime.date}T${b.end}:00`).toISOString(),
      kind: b.kind,
      title: b.title,
      host: b.host,
      topics: b.topics,
      notes: b.notes,
      display_order: i,
      sponsored: b.sponsored,
      sponsor_name: b.sponsorName || undefined,
    }));

    // Edit mode never sends `status` — the update RPC keeps the current
    // lifecycle value when the key is absent. Lifecycle changes live on the
    // page-level Publish action, not in the form.
    const payload: SubmitPayload = props.mode === 'edit'
      ? { event, blocks: blocksPayload }
      : {
          event,
          blocks: blocksPayload,
          status: nextIntent === 'publish' ? 'published' : 'draft',
          // Both-or-neither, matching set_event_cpd_config's own rule. Sending
          // one without the other would half-configure the event, which
          // award_attendance_credit silently skips. A body with no valid hours
          // was stopped above, so this is always a complete pair or neither.
          cpd: cpdBodyId
            ? { bodyId: cpdBodyId, hours: Number(cpdHours) }
            : { bodyId: null, hours: null },
        };

    // Capture the edit-mode preview target BEFORE awaiting submit — props is
    // narrowed inside this closure, so we don't re-narrow after the await.
    const previewUrl = props.mode === 'edit' ? `/events/${props.eventId}` : null;
    const openPreview = nextIntent === 'preview';
    const submittedSnapshot = snapshot;
    const submittedLocalIds = sortedBlocks.map((b) => b.localId);

    start(async () => {
      const res = await props.submit(payload);
      if (res && 'error' in res) {
        setErr(res.error);
        setSavedEventId(res.eventId ?? null);
        setIntent(null);
        return;
      }
      // Create-mode success: parent's submit handler redirects (createEvent
      // throws the redirect; we never reach here). Edit-mode success: stay on
      // the page and pull the fresh server-rendered values (the action has
      // already revalidated /events/[id]/edit), so the form re-mounts with the
      // saved data as its initial values.
      if (props.mode === 'edit') {
        // The saved ids come back in the order the blocks were sent: keep them for the next save.
        const ids = res?.blockIds;
        if (ids?.length === submittedLocalIds.length) {
          setSavedBlockIds(Object.fromEntries(submittedLocalIds.map((localId, i) => [localId, ids[i]!])));
        }
        // Save & Preview path: open the public event page in a new tab AFTER
        // the save resolves ok. Use noopener,noreferrer so the popup can't
        // navigate this tab back (window.opener tampering surface) and the
        // referrer isn't leaked. Pop-up blockers may swallow this — accepted
        // tradeoff vs. opening before the save and then orphaning a tab if
        // the save fails.
        if (openPreview && previewUrl) {
          window.open(previewUrl, '_blank', 'noopener,noreferrer');
        }
        router.refresh();
        setIntent(null);
        setSavedAt(new Date());
        setSavedSnapshot(submittedSnapshot);
        // What was sent is the new baseline; anything typed while it was in flight is still unsaved.
        baselineRef.current = submittedSnapshot;
        if (snapshotRef.current === submittedSnapshot) markDraftSaved(props.eventId);
        else setDraftDirty(props.eventId, true);
      }
    });
  }

  function onCancel() {
    if (snapshot !== baselineRef.current) {
      setConfirmDiscard(true);
      return;
    }
    leave();
  }

  function leave() {
    if (props.mode === 'edit') {
      router.push(`/events/${props.eventId}/details`);
    } else {
      router.push('/dashboard');
    }
  }

  const isEdit = props.mode === 'edit';
  const canPublish = props.mode === 'create' ? (props.canPublish ?? true) : false;
  const canAccredit = props.mode === 'create' ? (props.canSetAccreditation ?? true) : false;

  const lastStep = step === 2;
  // Create mode: Continue is the primary action on steps 1 and 2, Publish on the last. With Publish hidden for the
  // role, Save draft is the only way forward on the last step, so it takes the primary style (one primary action per
  // card, D16).
  const saveIsPrimary = lastStep && !canPublish;
  const panel = (i: Step, children: React.ReactNode) => (
    <div
      ref={panelRefs[i]}
      role="group"
      aria-label={STEPS[i].label}
      hidden={step !== i}
      tabIndex={-1}
      className="space-y-xl outline-none"
    >
      {children}
    </div>
  );

  return (
    <div className="pb-xxl space-y-xl">
      {isEdit ? (
        <nav aria-label="Event sections" className="flex flex-wrap gap-sm border-b border-outline-variant">
          {STEPS.map((s, i) => (
            <button
              key={s.id}
              type="button"
              aria-current={step === i ? 'true' : undefined}
              onClick={() => setStep(i as Step)}
              className={`min-h-11 -mb-px border-b-2 px-md font-label-md text-label-md ${step === i ? 'border-primary text-on-surface' : 'border-transparent text-on-surface-variant hover:text-on-surface'}`}
            >
              {s.label}
            </button>
          ))}
        </nav>
      ) : (
        <EventWizardStepIndicator
          steps={[...STEPS]}
          currentIndex={step}
          completedIndexes={Array.from({ length: step }, (_, i) => i)}
          onStepSelect={(i) => goTo(i as Step)}
        />
      )}

      {panel(0, (
        <>
          {/* Essentials: what a draft needs. The venue comes before the date because the date picker reads the
              venue's timezone for "today". */}
          <FormSection ref={essentialsRef} title="Essentials" error={fieldErr?.section === 'basics' || fieldErr?.section === 'venue' ? fieldErr.message : null}>
            <div className="space-y-lg">
              <BasicsSection part="name" value={basics} onChange={(p) => setBasics({ ...basics, ...p })} />
              <VenueSection value={venue} onChange={setVenue} />
              {venueTz && (
                // Outside Hong Kong the line is bold: one mis-click once picked a place in Xizang and a grey line hid it (RV-FINAL F50).
                <p
                  className={`font-body-md text-body-md ${venueTz === 'Asia/Hong_Kong' ? 'text-on-surface-variant' : 'font-semibold text-on-surface'}`}
                  data-testid="venue-tz-hint"
                >
                  Timezone follows the venue: {venueTz}{venueTz === 'Asia/Hong_Kong' ? '' : ' (outside Hong Kong)'}.
                </p>
              )}
              <DateTimeSection value={datetime} onChange={(p) => setDatetime({ ...datetime, ...p })} venueTz={venueTz} />
            </div>
          </FormSection>

          {/* About the event: everything an attendee reads that a draft does not need. */}
          <FormSection title="About the event" optional>
            <div className="space-y-lg">
              <HeroImageSection
                value={heroImageUrl}
                onChange={setHeroImageUrl}
                eventId={props.mode === 'edit' ? props.eventId : undefined}
              />
              <BasicsSection part="about" value={basics} onChange={(p) => setBasics({ ...basics, ...p })} />
              <label className="block max-w-xs">
                <span className="block font-label-md text-label-md text-on-surface mb-xs">
                  Category <span className="text-on-surface-variant normal-case">(optional)</span>
                </span>
                <NativeSelect
                  value={category}
                  onChange={(e) => setCategory(e.target.value)}
                >
                  <option value="">No category</option>
                  <option value="medicine_dentistry">Medicine &amp; dentistry</option>
                  <option value="allied_health">Allied health</option>
                  <option value="other">Other</option>
                </NativeSelect>
              </label>
              <PartnersSection
                label="Hosted by"
                emptyHint="Add the institutions that host this event (optional)."
                value={hostedBy}
                onChange={editPartners(setHostedBy)}
                showLinkErrors={showLinkErrors}
              />
              <PartnersSection
                label="Organised by"
                emptyHint="Add the bodies that organise this event (optional)."
                value={organizedBy}
                onChange={editPartners(setOrganizedBy)}
                showLinkErrors={showLinkErrors}
              />
              <div>
                <CapacityField value={basics} onChange={(p) => setBasics({ ...basics, ...p })} />
                <p className="font-body-md text-label-md text-on-surface-variant mt-xs">
                  Blank = unlimited.
                </p>
              </div>
            </div>
          </FormSection>
        </>
      ))}

      {panel(1, (
        <FormSection ref={agendaRef} title="Agenda" optional error={fieldErr?.section === 'agenda' ? fieldErr.message : null}>
          <AgendaSection
            date={datetime.date}
            eventStartMinutes={datetime.startMinutes}
            eventEndMinutes={datetime.endMinutes}
            blocks={blocks}
            onChange={setBlocks}
            showAllErrors={agendaRefused}
          />
        </FormSection>
      ))}

      {panel(2, (
        <>
      {/* Registration period (v4 — moved to the bottom): explicit
          open → close range + the auto day-counter chip. */}
      <FormSection ref={regRef} title="Registration period" optional error={fieldErr?.section === 'reg' ? fieldErr.message : null}>
        <div className="space-y-md">
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-lg">
            <div>
              <span className="block font-label-md text-label-md text-on-surface mb-xs">Opens</span>
              <div className="flex flex-col gap-sm sm:flex-row">
                <DatePicker
                  value={regOpen.date}
                  onChange={(iso) => setRegOpen({ ...regOpen, date: iso })}
                  placeholder="Select date"
                  ariaLabel="Registration opens — date"
                />
                <TimePicker15
                  value={regOpen.minutes}
                  onChange={(m) => setRegOpen({ ...regOpen, minutes: m })}
                  ariaLabel="Registration opens — time"
                />
              </div>
            </div>
            <div>
              <span className="block font-label-md text-label-md text-on-surface mb-xs">Closes</span>
              <div className="flex flex-col gap-sm sm:flex-row">
                <DatePicker
                  value={regClose.date}
                  onChange={(iso) => setRegClose({ ...regClose, date: iso })}
                  placeholder="Select date"
                  ariaLabel="Registration closes — date"
                />
                <TimePicker15
                  value={regClose.minutes}
                  onChange={(m) => setRegClose({ ...regClose, minutes: m })}
                  ariaLabel="Registration closes — time"
                />
              </div>
            </div>
          </div>
          {(() => {
            const openIso = regOpen.date && regOpen.minutes != null
              ? new Date(`${regOpen.date}T${formatMinutes24h(regOpen.minutes)}:00`).toISOString() : null;
            const closeIso = regClose.date && regClose.minutes != null
              ? new Date(`${regClose.date}T${formatMinutes24h(regClose.minutes)}:00`).toISOString() : null;
            const w = registrationWindow(openIso, closeIso);
            if (!w) return (
              <p className="font-body-md text-label-md text-on-surface-variant">
                Blank = opens at publish, closes 60 min before start.
              </p>
            );
            return (
              <span className="inline-flex items-center gap-xs px-md h-8 rounded-full bg-surface-container-high font-label-md text-label-md text-on-surface normal-case tracking-normal">
                Registration window · {w.calendarDays} calendar day{w.calendarDays === 1 ? '' : 's'} · {w.workingDays} working day{w.workingDays === 1 ? '' : 's'}
              </span>
            );
          })()}
        </div>
      </FormSection>

      {/* Check-in — the self-serve flag has existed on events.checkin_modes
          since 20260701222914 but no surface ever wrote it, so every event
          created through the product was staff-only and the attendee's pass
          read "Self check-in isn't enabled — please see reception."
          Only self_serve is offered: `staff` is inert (mark_attended has no
          flag check), and a control that changes nothing is worse than none. */}
      <FormSection title="Check-in" optional>
        <label className="flex items-start gap-sm max-w-prose cursor-pointer">
          <input
            type="checkbox"
            checked={selfServe}
            onChange={(e) => setSelfServe(e.target.checked)}
            className="mt-[0.1875rem] w-[1.125rem] h-[1.125rem] shrink-0 accent-[color:var(--on-primary-container)] cursor-pointer"
          />
          <span>
            <span className="block font-body-lg text-body-lg text-on-surface">
              Let attendees check themselves in
            </span>
            {/* Copy states the consequence, not the state (§3.3 discipline):
                what appears, what stays unchanged, and the one non-obvious
                effect an organiser would not guess. */}
            <span className="block font-body-md text-body-md text-on-surface-variant mt-xs">
              Adds a &ldquo;Confirm I am here&rdquo; button to the pass page. Off: the pass tells them to
              see reception. Staff scanning works either way.
            </span>
            <span className="mt-sm flex items-start gap-sm rounded-lg bg-warning-container px-md py-sm font-body-md text-body-md text-on-warning-container">
              <Icon name="warning" className="mt-[0.125rem] text-[calc(1.125rem*var(--text-scale))]" />
              <span>
                On a <Abbr term="CPD" />-accredited event this posts attendance credit with no staff member present.
              </span>
            </span>
          </span>
        </label>
      </FormSection>

      {/* CPD accreditation — create-mode only. The /edit and /details cards
          own this after creation; offering it here saves the organiser a second
          trip for the common case of an event that is accredited from the
          start. Same audited definer either way (set_event_cpd_config): the
          columns are revoked from every app role, so there is no direct-write
          shortcut to take. */}
      {props.mode === 'create' && (
        <FormSection ref={cpdRef} title="CPD accreditation" optional error={fieldErr?.section === 'cpd' ? fieldErr.message : null}>
          {!canAccredit ? (
            <p className="rounded-lg bg-surface-container-low px-md py-sm font-body-md text-body-md text-on-surface-variant max-w-prose">
              Your role cannot set accreditation. You can still create the event without it and ask an organizer admin to add it later.
            </p>
          ) : props.cpdBodiesUnavailable ? (
            <p className="rounded-lg bg-error-container px-md py-sm font-body-md text-body-md text-on-error-container max-w-prose">
              The list of accrediting bodies could not be loaded. Save the event and set its accreditation from
              the event page.
            </p>
          ) : props.cpdBodies.length === 0 ? (
            <p className="rounded-lg bg-warning-container px-md py-sm font-body-md text-body-md text-on-warning-container max-w-prose">
              Your organisation is not authorised by any accrediting body yet, so events cannot be marked
              CPD-accredited. This is arranged with the body directly.
            </p>
          ) : (
            <div className="flex flex-col gap-md max-w-prose">
              <label className="block">
                <span className="block font-body-lg text-body-lg text-on-surface">Accrediting body</span>
                <span className="block font-body-md text-body-md text-on-surface-variant mt-xs">
                  Attendees with a verified licence from this body earn credit automatically when they check in.
                </span>
                <NativeSelect
                  name="cpdBodyId"
                  value={cpdBodyId}
                  onChange={(e) => setCpdBodyId(e.target.value)}
                  className="mt-xs"
                >
                  <option value="">Not accredited</option>
                  {props.cpdBodies.map((b) => (
                    <option key={b.id} value={b.id}>
                      {b.short_name ? `${b.short_name} — ${b.full_name}` : b.full_name}
                    </option>
                  ))}
                </NativeSelect>
              </label>
              <label className="block">
                <span className="block font-body-lg text-body-lg text-on-surface">CPD hours</span>
                <input
                  type="number"
                  name="cpdHours"
                  min="0.5"
                  max="24"
                  step="0.5"
                  value={cpdHours}
                  onChange={(e) => setCpdHours(e.target.value)}
                  disabled={!cpdBodyId}
                  className="mt-xs w-full rounded-lg border border-outline bg-surface px-md py-sm text-body-md text-on-surface disabled:border-disabled-line disabled:bg-disabled-fill disabled:text-disabled-ink"
                />
                <span className="block font-body-md text-body-md text-on-surface-variant mt-xs">
                  Required once a body is chosen. Can be changed later, until the first credit is issued.
                </span>
              </label>
            </div>
          )}
        </FormSection>
      )}

        </>
      ))}

      {/* Action row, kept on screen on a tablet or desktop so the next action never scrolls away. Create mode walks
          the steps: Back (Cancel on step 1) · Save draft · Continue, with Publish event in Continue's place on the
          last step. Edit mode keeps Cancel · Save & Preview · Save changes. The filled button is the next action;
          everything else is outlined. */}
      <div className="sticky bottom-0 z-10 bg-surface pb-md border-t border-outline-variant pt-lg flex flex-col-reverse sm:flex-row sm:items-center sm:justify-between gap-sm max-sm:static">
        <Button
          type="button"
          variant="outline"
          onClick={isEdit || step === 0 ? onCancel : () => goTo((step - 1) as Step)}
          disabled={pending}
        >
          {isEdit || step === 0 ? 'Cancel' : 'Back'}
        </Button>
        <div className="flex flex-col-reverse sm:flex-row gap-sm sm:items-center">
          {isEdit ? (
            <>
              <Button
                type="button"
                variant="outline"
                onClick={() => onSubmit('preview')}
                disabled={pending}
                focusableWhenDisabled
              >
                {pending && intent === 'preview' ? 'Saving…' : 'Save & Preview'}
              </Button>
              <Button
                type="button"
                onClick={() => onSubmit('draft')}
                disabled={pending}
                focusableWhenDisabled
              >
                {pending && intent === 'draft' ? 'Saving…' : 'Save changes'}
              </Button>
            </>
          ) : (
            <>
              <Button
                type="button"
                variant={saveIsPrimary ? 'default' : 'outline'}
                onClick={() => onSubmit('draft')}
                disabled={pending}
                focusableWhenDisabled
              >
                {pending && intent === 'draft' ? 'Saving…' : 'Save draft'}
              </Button>
              {!lastStep ? (
                <Button type="button" onClick={onContinue} disabled={pending} focusableWhenDisabled>
                  Continue
                </Button>
              ) : (
                canPublish && (
                  <Button
                    type="button"
                    onClick={() => onSubmit('publish')}
                    disabled={pending}
                    focusableWhenDisabled
                  >
                    {pending && intent === 'publish' ? 'Publishing…' : 'Publish event'}
                  </Button>
                )
              )}
            </>
          )}
        </div>
      </div>

      {!isEdit && !canPublish && (
        <p className="font-body-md text-body-md text-on-surface-variant">
          Your role cannot publish events. Save a draft and ask an organizer admin to publish it.
        </p>
      )}
      {!isEdit && canPublish && confirmFacts && (
        <PublishConfirmDialog
          open
          onOpenChange={() => setConfirmFacts(null)}
          onConfirm={() => {
            setConfirmFacts(null);
            onSubmit('publish', true);
          }}
          pending={false}
          title={basics.title}
          facts={confirmFacts}
        />
      )}

      <Dialog
        open={confirmDiscard}
        onOpenChange={setConfirmDiscard}
        title="Discard your changes?"
        description="You have changes that are not saved. Leaving now loses them."
        footer={
          <>
            <Button type="button" variant="outline" className="px-md" onClick={() => setConfirmDiscard(false)}>
              Keep editing
            </Button>
            <Button type="button" className="px-md bg-error text-on-error hover:bg-error/90" onClick={leave}>
              Discard changes
            </Button>
          </>
        }
      />

      {err && (
        <p
          ref={errRef}
          tabIndex={-1}
          role="alert"
          className="font-body-md text-body-md text-error bg-error-container border border-error-container rounded-lg px-md py-sm flex items-start gap-sm outline-none"
        >
          <Icon name="warning" className="text-[calc(1.125rem*var(--text-scale))] mt-[0.125rem]" />
          <span className="flex-1">{err}</span>
        </p>
      )}
      {/* Only when the event itself was saved: the organiser keeps their work
          and can open it, instead of being left on a failed form. */}
      {err && savedEventId && (
        <Link
          href={`/events/${savedEventId}/edit`}
          className="font-label-md text-label-md text-primary-ink underline underline-offset-4 min-h-11 inline-flex items-center"
        >
          Open the saved event
        </Link>
      )}
      {savedAt && !err && savedSnapshot === snapshot && (
        <p
          role="status"
          aria-live="polite"
          data-testid="save-confirmation"
          className="font-body-md text-body-md text-on-success-container bg-success-container border border-success-container rounded-lg px-md py-sm flex items-start gap-sm"
        >
          <Icon name="check_circle" className="text-[calc(1.125rem*var(--text-scale))] mt-[0.125rem]" />
          <span className="flex-1">Saved.</span>
        </p>
      )}
    </div>
  );
}

type FieldSection = 'basics' | 'venue' | 'agenda' | 'reg' | 'cpd';
type Step = 0 | 1 | 2;
// What stopped a save: the step it lives on, then either a section message or a partner-link banner.
type Problem = { step: Step; message: string; section?: FieldSection; ref?: React.RefObject<HTMLElement | null>; links?: true };
const STEPS = [
  { id: 'event', label: 'Event' },
  { id: 'programme', label: 'Programme' },
  { id: 'attendance', label: 'Attendance & credit' },
] as const;

/**
 * A titled section of the form. The `ref` is forwarded onto the outer <section> so a refused save can scroll to it.
 */
function FormSection({
  ref,
  title,
  optional = false,
  error = null,
  children,
}: {
  ref?: React.Ref<HTMLElement>;
  title: string;
  optional?: boolean;
  /** Validation message for THIS section, shown directly under its heading. */
  error?: string | null;
  children: React.ReactNode;
}) {
  return (
    <section ref={ref} className="space-y-md scroll-mt-grid-margin max-sm:scroll-mt-[2rem]">
      <h2 className="font-headline-sm text-title-lg text-on-surface flex items-baseline gap-sm">
        <span>{title}</span>
        {optional && (
          <span className="font-body-md text-body-md text-on-surface-variant font-normal">
            (optional)
          </span>
        )}
      </h2>
      {error && (
        <p
          id="form-field-error"
          role="alert"
          tabIndex={-1}
          className="font-body-md text-body-md text-error bg-error-container border border-error-container rounded-lg px-md py-sm flex items-start gap-sm outline-none"
        >
          <Icon name="warning" className="text-[calc(1.125rem*var(--text-scale))] mt-[0.125rem]" />
          <span className="flex-1">{error}</span>
        </p>
      )}
      {children}
    </section>
  );
}

/**
 * tz-lookup throws on out-of-range coords; defend with a try/catch so a
 * pathological venue (e.g. a manually-entered (0,0)) doesn't crash the form
 * — just hides the hint. The persisted timezone uses the same function in
 * the Server Action, so any failure there is the surface that owns the
 * recovery, not this client-side hint.
 */
// A registration bound is a date plus a time of day; both or neither. Local wall-clock to ISO, as the event's own pair.
function encodeBound(b: { date: string; minutes: number | null }): string | undefined {
  return b.date && b.minutes != null
    ? new Date(`${b.date}T${formatMinutes24h(b.minutes)}:00`).toISOString()
    : undefined;
}

function safeTzFromVenue(v: Venue): string | null {
  try {
    return tzFromCoords(v.latitude, v.longitude);
  } catch {
    return null;
  }
}
