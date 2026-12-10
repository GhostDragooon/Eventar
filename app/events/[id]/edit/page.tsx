import Link from 'next/link';
import { notFound, redirect } from 'next/navigation';
import { z } from 'zod';
import { requireStaff, NotAuthorizedError, canManageEvent, canPublishEvents, canSetAccreditation, canWriteEvent } from '@/lib/auth';
import { computeLifecycle, eventWriteRefusal, type EventLifecycleRow } from '@/lib/lifecycle/eventLifecycle';
import { StatusPill as LifecyclePill } from '@/components/lifecycle/StatusPill';
import { supabaseServer } from '@/lib/supabase/server';
import { formatInTz } from '@/lib/tz';
import { labelForBlockKind, type AgendaTopic } from '@/lib/agenda';
import PublishDraftButton from './PublishDraftButton';
import { updateEvent } from './updateAction';
import DownloadQrButton from '@/components/DownloadQrButton';
import ExportRegistrantsButton from '@/components/ExportRegistrantsButton';
import { supabaseAdmin } from '@/lib/supabase/admin';
import { CpdAccreditationSection } from '@/components/details/CpdAccreditationSection';
import { DraftSavedBanner } from '@/components/event-form/DraftSavedBanner';
import { MultiBodyAccreditationWizard, type WizardGroup, type WizardOccurrence } from '@/components/details/MultiBodyAccreditationWizard';
import { isMultiBodyConfigured } from '@/lib/cpd/multiBodyShape';
import { listAuthorisedBodies } from '@/lib/cpd/authorisedBodies';
import { StaffShell } from '@/components/shell/StaffShell';
import { Breadcrumbs } from '@/components/navigation/Breadcrumbs';
import { LayoutDashboardIcon, CalendarDaysIcon, SquarePenIcon, EyeIcon } from 'lucide-react';
import NewEventForm, {
  type InitialEvent,
  type InitialBlock,
  type SubmitPayload,
} from '@/app/events/new/NewEventForm';
import type { BlockKind, TopicDraft } from '@/components/event-form/AgendaSection';
import { Icon } from '@/components/ui/Icon';

// Ivan's pick 1B, 2026-12-10: the tab title follows the breadcrumb, so a cancelled event, or a role that cannot
// change it, reads "View event" in the tab and to a screen reader as well.
export async function generateMetadata({ params }: { params: Promise<{ id: string }> }) {
  const robots = { index: false, follow: false };
  try {
    const staff = await requireStaff();
    const { id } = await params;
    // The one read where the swallow is correct: the title is decoration. The page's own reads below are not
    // swallowed and surface a real outage, a missing event or a signed-out visitor.
    // eslint-disable-next-line no-restricted-syntax -- see above: metadata is decoration
    const { data: event } = await (await supabaseServer())
      .from('events')
      .select('status, created_by, organisation_id')
      .eq('id', id)
      .maybeSingle();
    if (event && (event.status === 'cancelled' || !canWriteEvent(staff, event))) return { title: 'View event', robots };
  } catch {
    // Signed out or not staff: the page redirects; the title falls back.
  }
  return { title: 'Edit event', robots };
}

export default async function StaffEventEditPage({
  params,
  searchParams,
}: {
  params: Promise<{ id: string }>;
  searchParams: Promise<{ saved?: string }>;
}) {
  let staff;
  try {
    staff = await requireStaff();
  } catch (e) {
    if (e instanceof NotAuthorizedError) redirect('/login');
    throw e;
  }
  const { id } = await params;
  if (!z.guid().safeParse(id).success) notFound(); // a cut or mistyped address, not a database error
  const { saved } = await searchParams;

  const supabase = await supabaseServer();
  const { data: event, error: eventErr } = await supabase
    .from('events')
    .select('id, title, topic, start_time, end_time, timezone, venue_name, venue_address, city, region, country, latitude, longitude, description, status, max_attendees, created_by, hosted_by, organized_by, hero_image_url, registration_open_at, registration_close_at, category, format, checkin_modes, accrediting_body_id, cpd_hours, organisation_id')
    .eq('id', id)
    .maybeSingle();
  // Thrown, not swallowed: a discarded error fell through to notFound(), which
  // on the edit surface reads as "your event was deleted" — the same class the
  // agenda read below was fixed for in 2ad5f09 (rule 12).
  if (eventErr) throw eventErr;
  if (!event) notFound();

  // Owner-only gate: /edit is the mutation surface (Publish, future field
  // edits). Per the 2026-06-02 access policy refinement, only the event
  // owner reaches this page; non-owners (other organisers via direct URL,
  // managers viewing on the dashboard) get bounced to /details. Since
  // ea5a6a7 /details answers 404 for anyone who cannot manage the event, so
  // for another organisation's staff the redirect ends at "not found" and
  // never confirms the event exists. RLS would deny their UPDATEs anyway —
  // this just stops them from seeing a page their writes would silently fail.
  if (!canManageEvent(event, staff)) {
    redirect(`/events/${id}/details`);
  }
  // Q51: a member edits only events it created; body_admin and auditor edit none. They get the same read-only view
  // a published event has (the Events list labels the link "View"), with the reason on top, and no live controls.
  const writable = canWriteEvent(staff, event);
  const readOnly = event.status !== 'draft' || !writable;
  const cancelled = event.status === 'cancelled';
  // Option C (Ivan's pick, 2026-12-10): a cancelled event's accreditation is frozen in the database too.
  const canAccredit = canSetAccreditation(staff.role) && writable && !cancelled;
  const canPublish = canPublishEvents(staff.role);

  // Read every column the form treats as full-replace input. Omitting any of
  // them and round-tripping to updateEvent would silently wipe the persisted
  // value (rule 12) — the RPC overwrites NULLable keys to NULL when absent.
  // - `notes` was previously omitted: a no-edit Save wrote '' over every
  //   organiser-authored block note.
  // - `display_order` was previously omitted and order came from `start_time`
  //   only: identical start times (or any future drift between persisted
  //   `display_order` and chronological order) would have shuffled blocks on
  //   save, since the form re-emits `display_order: i` from the in-memory
  //   array index. Ordering by `display_order` first pins the round-trip.
  // - a swallowed error here was the same wipe hazard one level up: the form
  //   would render with zero blocks, and the next Save round-trips that
  //   emptiness through the RPC, replacing a real agenda with none. Throw so
  //   the organiser sees the error boundary instead of an agenda that looks
  //   deleted and then becomes deleted.
  const { data: blocks, error: blocksErr } = await supabase
    .from('agenda_blocks')
    .select('id, kind, title, host, topics, notes, start_time, end_time, display_order, sponsored, sponsor_name')
    .eq('event_id', id)
    .order('display_order', { ascending: true })
    .order('start_time', { ascending: true });
  if (blocksErr) throw blocksErr;

  // Close gate for the CSV export: registration is "closed" when end_time has
  // passed OR capacity is reached. Service-role count mirrors the public page +
  // the exportRegistrantsCsv action's gate. Computing server-side so the button
  // renders disabled at first paint (no client-side flicker).
  const { count: registeredCount, error: countErr } = await supabaseAdmin()
    .from('registrations')
    .select('id', { count: 'exact', head: true })
    .eq('event_id', event.id);
  if (countErr) throw countErr;

  // CPD accreditation inputs. Creating an event redirects HERE, so without the
  // accreditation card on this page a brand-new event's CPD config would only
  // be reachable by knowing to navigate on to /details. Same audited write path
  // and same component as the details page — one mutation surface, two homes.
  // Only bodies this organisation may actually claim (DEFERRED 56). Offering
  // every active body meant most choices failed at save, AFTER the organiser
  // had picked one and typed the hours.
  const [authorised, creditsRes, accGroupsRes, occurrencesRes] = await Promise.all([
    listAuthorisedBodies(event.organisation_id as string),
    supabaseAdmin()
      .from('credit_ledger')
      .select('id', { count: 'exact', head: true })
      .eq('event_id', event.id),
    // C5 wizard state, mirroring app/events/[id]/details/page.tsx — the two
    // pages must stay in step. Rendering the wizard on only one of them is
    // exactly what produced the defect this fixes.
    supabase
      .from('event_accreditation_groups')
      .select('id, body_id, category_code, unit, award_scheme, event_accreditations(id, credit_value, event_accreditation_occurrences(occurrence_id))')
      .eq('event_id', event.id),
    supabase
      .from('event_occurrences')
      .select('id, ordinal, name, starts_at')
      .eq('event_id', event.id)
      .order('ordinal'),
  ]);
  if (creditsRes.error) {
    console.error('[edit] credit_ledger count failed', { code: creditsRes.error.code });
  }
  // Neither read may take the page down — an organiser must still be able to
  // edit an event when the accreditation panel's data is unavailable — but
  // neither may fail silently either (rule 12).
  if (accGroupsRes.error) {
    console.error('[edit] event_accreditation_groups read failed', { code: accGroupsRes.error.code });
  }
  if (occurrencesRes.error) {
    console.error('[edit] event_occurrences read failed', { code: occurrencesRes.error.code });
  }

  type RawGroup = {
    id: string;
    body_id: string;
    category_code: string | null;
    unit: string | null;
    award_scheme: 'proportional' | 'explicit_schedule';
    event_accreditations: Array<{ id: string; credit_value: number; event_accreditation_occurrences: Array<{ occurrence_id: string }> }>;
  };
  const wizardGroups: WizardGroup[] = ((accGroupsRes.data ?? []) as RawGroup[]).map((g) => ({
    id: g.id,
    bodyId: g.body_id,
    categoryCode: g.category_code,
    unit: g.unit,
    awardScheme: g.award_scheme,
    rows: g.event_accreditations.map((a) => ({
      id: a.id,
      credit_value: a.credit_value,
      occurrenceIds: a.event_accreditation_occurrences.map((o) => o.occurrence_id),
    })),
  }));
  const wizardOccurrences: WizardOccurrence[] = (occurrencesRes.data ?? []) as WizardOccurrence[];
  const multiBodyConfigured = isMultiBodyConfigured(wizardGroups, wizardOccurrences.length);

  // Same "still show the real binding" posture as details: a body bound to an
  // existing group whose org-authorisation has since lapsed must remain
  // nameable, or the wizard renders a group labelled by a missing id.
  const authorisedIds = new Set(authorised.bodies.map((b) => b.id));
  const missingBodyIds = [...new Set(wizardGroups.map((g) => g.bodyId).filter((bid) => !authorisedIds.has(bid)))];
  let bodyDirectory = authorised.bodies;
  if (missingBodyIds.length > 0) {
    const missingRes = await supabaseAdmin()
      .from('accrediting_bodies')
      .select('id, full_name, short_name, cycle_config, jurisdiction')
      .in('id', missingBodyIds);
    if (missingRes.error) {
      console.error('[edit] missing accrediting_bodies lookup failed', { code: missingRes.error.code });
    }
    bodyDirectory = [...authorised.bodies, ...(missingRes.data ?? [])];
  }

  const nowMs = new Date().getTime();
  const ended = new Date(event.end_time).getTime() < nowMs;
  const atCapacity =
    event.max_attendees != null && (registeredCount ?? 0) >= event.max_attendees;
  const registrationClosed = ended || atCapacity;
  const lifecycle = computeLifecycle(event as EventLifecycleRow, nowMs);

  return (
    <StaffShell staff={{ email: staff.email, role: staff.role }} backHref="/dashboard" backLabel="Events">
      <Breadcrumbs
        items={[
          { label: 'Events', href: '/dashboard', icon: LayoutDashboardIcon },
          { label: event.title, href: `/events/${id}/details`, icon: CalendarDaysIcon },
          // Ivan's pick 1B, 2026-12-10: nothing on a cancelled event can change, so the crumb says View.
          { label: writable && !cancelled ? 'Edit' : 'View', icon: writable && !cancelled ? SquarePenIcon : EyeIcon },
        ]}
        className="mb-sm"
      />

      <header className="mb-lg">
        <div className="flex items-center gap-md mb-sm flex-wrap">
          {/* Ivan's pick B, 2026-12-10: the lifecycle chip, the same one the panel and the details page show. The
              old pill printed the stored status, so an event that had ended still read "published". */}
          <LifecyclePill lifecycle={lifecycle} full={atCapacity} />
          {event.topic && (
            <span className="font-label-md text-label-md text-on-surface-variant">
              {event.topic}
            </span>
          )}
        </div>
        <h1 className="font-headline-lg text-headline-lg text-on-surface">{event.title}</h1>
        <p className="font-body-lg text-body-lg text-on-surface-variant mt-sm">
          {formatInTz(event.start_time, event.timezone)} → {formatInTz(event.end_time, event.timezone)} ({event.timezone})
        </p>
        {/* Ivan's pick 2B, 2026-12-10: the reason comes before the read-only cards, not under Venue. */}
        {writable && cancelled && (
          <p className="mt-sm flex items-center gap-xs font-body-md text-body-md text-on-surface-variant">
            <Icon name="lock" className="text-[calc(1rem*var(--text-scale))]" />
            This event is cancelled. Its details can no longer be changed.
          </p>
        )}
      </header>

      <div className="mb-lg">
        <CpdAccreditationSection
          eventId={event.id}
          startTime={event.start_time}
          endTime={event.end_time}
          bodies={authorised.bodies}
          currentBodyId={event.accrediting_body_id}
          currentHours={event.cpd_hours}
          multiBodyConfigured={multiBodyConfigured}
          creditsIssued={creditsRes.count ?? 0}
          bodiesUnavailable={authorised.unavailable}
          noAuthorisedBodies={!authorised.unavailable && authorised.bodies.length === 0}
          canSetAccreditation={canAccredit}
          cancelled={cancelled}
          secondarySave={!readOnly}
        />
        {event.status === 'draft' && canAccredit && (
          <p className="mt-xs font-body-md text-body-md text-on-surface-variant">
            Saves accreditation only. Use Save changes at the bottom for the rest of the event.
          </p>
        )}

        {/* Decision 9: parity with /details. Without this an organiser could
            only ever configure a second accrediting body from the details
            page, and the legacy field above sat unlocked on a wizard-
            configured event — offering stale single-body values whose save
            the DB then refused with 42501. */}
        <MultiBodyAccreditationWizard
          eventId={event.id}
          startTime={event.start_time}
          bodies={authorised.bodies}
          bodyDirectory={bodyDirectory}
          occurrences={wizardOccurrences}
          initialGroups={wizardGroups}
          frozen={(creditsRes.count ?? 0) > 0}
          canSetAccreditation={canAccredit}
        />
      </div>

      {/* Draft state: render the generalized event form pre-filled with the
          stored values (Task D.3a). The form owns its own status/completion
          panel and Save Changes button; lifecycle (Publish) lives on a
          separate ActionCard in the right column so the form's "Save
          changes" stays purely about content edits. The D.3 plan requires
          publish to remain reachable from /edit while the event is a draft.
          Non-draft: keep the existing read-only + ActionCards sidebar
          layout untouched. */}
      {!readOnly ? (
        <>
        {/* UX-01 pick c1: the draft is saved (this page is where Save draft lands), then Save changes later. */}
        <DraftSavedBanner eventId={event.id} savedOnLoad={saved === '1'} canPublish={canPublish} />
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-grid-gutter items-start">
          <div className="lg:col-span-8 min-w-0">
            <DraftEditFormPanel event={event} blocks={blocks ?? []} />
          </div>
          <aside className="lg:col-span-4 lg:sticky lg:top-[4.5rem] space-y-md self-start">
            {/* The card sits OUTSIDE the form, so it publishes what was last SAVED,
                not what is typed in the form (a typo fix pressed straight into
                Publish went live with the old title: user-lens 2026-10-02). And a
                published event is read-only until package P9b, so the card says so
                before the one-way step. Role-aware: a role that cannot publish
                gets the reason in the heading, not a sales line above a missing
                button. */}
            <div id="publish-card">
            <ActionCard
              icon="publish"
              title={canPublish ? 'Ready to publish?' : 'Publishing needs an organizer admin'}
              body={
                canPublish
                  ? 'Makes the registration page live with the version you last saved, and unlocks the event QR code.'
                  : "Your role cannot publish events."
              }
            >
              <PublishDraftButton
                eventId={event.id}
                canPublish={canPublish}
                title={event.title}
                startIso={event.start_time}
                timezone={event.timezone}
                registrationOpenIso={event.registration_open_at}
              />
            </ActionCard>
            </div>
          </aside>
        </div>
        </>
      ) : (
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-grid-gutter">
        {/* Left (8 cols): event content */}
        <div className="lg:col-span-8 space-y-md">
          <Section icon="location_on" iconBg="bg-secondary-fixed" iconColor="text-secondary" title="Venue">
            <p className="font-body-md text-body-md text-on-surface">{event.venue_name}</p>
            {event.venue_address && (
              <p className="font-body-md text-body-md text-on-surface-variant">{event.venue_address}</p>
            )}
            <p className="font-body-md text-body-md text-on-surface-variant">
              {event.city}{event.region ? `, ${event.region}` : ''}, {event.country}
            </p>
          </Section>

          {event.description && (
            <Section icon="description" iconBg="bg-tertiary-fixed" iconColor="text-primary-ink" title="About">
              <p className="font-body-md text-body-md text-on-surface whitespace-pre-wrap">
                {event.description}
              </p>
            </Section>
          )}

          {(blocks?.length ?? 0) > 0 && (
            <Section icon="view_agenda" iconBg="bg-primary-fixed" iconColor="text-primary-ink" title="Agenda">
              <ul className="divide-y divide-outline-variant -mx-lg -mb-lg mt-md">
                {blocks!.map(b => {
                  const topics = (Array.isArray(b.topics) ? b.topics : []) as AgendaTopic[];
                  return (
                    <li key={b.id} className="px-lg py-md">
                      <div className="flex items-center justify-between flex-wrap gap-sm mb-xs">
                        <span className="font-label-md text-label-md text-on-surface-variant">
                          {labelForBlockKind(b.kind)}
                        </span>
                        <span className="font-body-md text-body-md text-on-surface-variant">
                          {formatInTz(b.start_time, event.timezone)} → {formatInTz(b.end_time, event.timezone)}
                        </span>
                      </div>
                      <p className="font-title-lg text-title-lg text-on-surface">{b.title}</p>
                      {b.host && (
                        <p className="font-body-md text-body-md text-on-surface-variant mt-xs">
                          Chair: {b.host}
                        </p>
                      )}
                      {topics.length > 0 && (
                        <ul className="mt-sm font-body-md text-body-md text-on-surface space-y-xs">
                          {topics.map((t, i) => (
                            <li key={i}>
                              • {t.title} — <em>{t.speaker_name}</em>
                              {t.speaker_credential && (
                                <span className="text-on-surface-variant"> ({t.speaker_credential})</span>
                              )}
                              {t.speaker_affiliation && (
                                <span className="text-on-surface-variant">, {t.speaker_affiliation}</span>
                              )}
                            </li>
                          ))}
                        </ul>
                      )}
                    </li>
                  );
                })}
              </ul>
            </Section>
          )}

          {/* What a published event really allows (read from the code, not promised): CPD accreditation above
              (admin, until credit is issued or the event is cancelled), registration close on the Event Manager page, cancel and create on the
              Events page. Nobody can edit details or the agenda (UPD-01), so no "ask an admin". */}
          {!writable && (
            <p className="font-body-md text-body-md text-on-surface-variant">{eventWriteRefusal(staff.role)}</p>
          )}
          {/* B10 (Ivan's pick, 2026-12-10): the accreditation clause went; its card, with its own Save, is directly
              above. A cancelled event offers neither link. */}
          {writable && event.status !== 'draft' && !cancelled && (
            <div className="space-y-xs font-body-md text-body-md text-on-surface-variant">
              <p className="flex items-center gap-xs">
                <Icon name="lock" className="text-[calc(1rem*var(--text-scale))]" />
                Details are locked after publishing.
              </p>
              {event.status === 'published' && (
                <ul role="list" className="space-y-xs">
                  <li>
                    Registration close date:{' '}
                    <Link href={`/events/${event.id}/details`} className="text-primary-ink hover:underline">Event Manager</Link>
                  </li>
                  <li>
                    Cancel the event:{' '}
                    <Link href="/dashboard" className="text-primary-ink hover:underline">Events</Link>
                  </li>
                </ul>
              )}
            </div>
          )}
        </div>

        {/* Right (4 cols): sticky action panel */}
        <aside className="lg:col-span-4 lg:sticky lg:top-[4.5rem] space-y-md self-start">
          {/* No `event.status === 'draft'` publish card here: this whole
              branch only renders in the ternary's ELSE, which already
              guarantees status !== 'draft'. A guard for it was dead code —
              found while sweeping this file for the primitive gate, removed
              per rule 12 (a condition that can never be true is worse than
              no condition; it reads as live). The draft path's own Publish
              card lives in the ternary's other branch, ~40 lines up. */}
          {/* B10 (Ivan's pick A, 2026-12-10): one list of 44px rows, icon plus label, the details page's toolbar
              look stacked for this column. Open check-in is the only filled row. Each card used to repeat its own
              link in a sentence; what stays is the lifecycle chip above the rows and the export reason below them. */}
          {event.status === 'published' && (
            <div className="bg-surface-container-lowest border border-outline-variant rounded-card p-md shadow-sm">
              {/* Ivan's pick B, 2026-12-10: the same StatusPill that StatusChip wraps on the details page and the Events list. The old
                  sentence read only "full or not", so an ended or live event said it was accepting registrations. */}
              <div className="mb-sm">
                <LifecyclePill lifecycle={lifecycle} full={atCapacity} />
              </div>
              <div className="flex flex-col gap-sm">
                <Link href={`/events/${event.id}/checkin`} className={`${ACTION_ROW} border-transparent bg-primary text-on-primary hover:opacity-90`}>
                  <Icon name="how_to_reg" className="text-[calc(1.25rem*var(--text-scale))]" />Open check-in
                </Link>
                <Link href={`/events/${event.id}/details`} className={ACTION_ROW_OUTLINE}>
                  <Icon name="dashboard" className="text-[calc(1.25rem*var(--text-scale))]" />View details
                </Link>
                <Link href={`/events/${event.id}`} target="_blank" rel="noreferrer" className={ACTION_ROW_OUTLINE}>
                  <Icon name="public" className="text-[calc(1.25rem*var(--text-scale))]" />View public page
                </Link>
                <Link href={`/events/${event.id}/analytics`} className={ACTION_ROW_OUTLINE}>
                  <Icon name="analytics" className="text-[calc(1.25rem*var(--text-scale))]" />View analytics
                </Link>
                <DownloadQrButton eventId={event.id} className={ACTION_ROW_BUTTON} />
                <Link href={`/events/${event.id}/poster`} target="_blank" rel="noreferrer" className={ACTION_ROW_OUTLINE}>
                  <Icon name="qr_code_2" className="text-[calc(1.25rem*var(--text-scale))]" />View poster
                </Link>
                <ExportRegistrantsButton
                  eventId={event.id}
                  disabled={!registrationClosed}
                  className={ACTION_ROW_BUTTON}
                  describedBy="export-reason"
                />
              </div>
              <p id="export-reason" className="font-body-md text-label-md text-on-surface-variant mt-xs">
                {registrationClosed
                  ? `Registration closed (${atCapacity ? 'capacity reached' : 'event ended'}).`
                  : event.max_attendees != null
                    ? 'Available once the event ends or reaches capacity.'
                    : 'Available once the event ends.'}
              </p>
            </div>
          )}
        </aside>
      </div>
      )}
    </StaffShell>
  );
}

/**
 * Draft-state edit view: pre-fills the generalized NewEventForm with the
 * stored event row + agenda blocks, then dispatches save through the
 * updateEvent server action (which the form receives as a `submit` prop so
 * the form itself stays free of action-routing logic).
 *
 * Publishing is not on this form: the Publish card beside it (PublishDraftButton) publishes the last SAVED
 * version after a confirm, and refuses while the form has unsaved changes. Saving the form never changes the
 * event's status (updateAction.ts sends none), so a saved draft stays a draft.
 */
function DraftEditFormPanel({
  event,
  blocks,
}: {
  event: {
    id: string;
    title: string;
    topic: string | null;
    description: string | null;
    max_attendees: number | null;
    start_time: string;
    end_time: string;
    venue_name: string;
    venue_address: string | null;
    city: string;
    region: string | null;
    country: string;
    latitude: number;
    longitude: number;
  };
  blocks: Array<{
    id: string;
    kind: string;
    title: string;
    host: string | null;
    topics: unknown;
    notes: string | null;
    start_time: string;
    end_time: string;
    sponsored: boolean | null;
    sponsor_name: string | null;
  }>;
}) {
  const initialEvent: InitialEvent = {
    title: event.title,
    topic: event.topic,
    description: event.description,
    max_attendees: event.max_attendees,
    start_time: event.start_time,
    end_time: event.end_time,
    venue_name: event.venue_name,
    venue_address: event.venue_address,
    city: event.city,
    region: event.region,
    country: event.country,
    latitude: event.latitude,
    longitude: event.longitude,
    // Wave 2 — supabase-js's generated types haven't picked up the new
    // jsonb columns yet; cast through unknown until typegen is rerun.
    hosted_by: (() => {
      const v = (event as unknown as { hosted_by?: unknown }).hosted_by;
      return Array.isArray(v) ? (v as Array<{ name: string; url?: string }>) : [];
    })(),
    organized_by: (() => {
      const v = (event as unknown as { organized_by?: unknown }).organized_by;
      return Array.isArray(v) ? (v as Array<{ name: string; url?: string }>) : [];
    })(),
    hero_image_url: (() => {
      const v = (event as unknown as { hero_image_url?: unknown }).hero_image_url;
      return typeof v === 'string' ? v : null;
    })(),
    // Editor v4 — registration window + category (same cast rationale).
    registration_open_at: (() => {
      const v = (event as unknown as { registration_open_at?: unknown }).registration_open_at;
      return typeof v === 'string' ? v : null;
    })(),
    registration_close_at: (() => {
      const v = (event as unknown as { registration_close_at?: unknown }).registration_close_at;
      return typeof v === 'string' ? v : null;
    })(),
    category: (() => {
      const v = (event as unknown as { category?: unknown }).category;
      return typeof v === 'string' ? v : null;
    })(),
    format: (() => {
      const v = (event as unknown as { format?: unknown }).format;
      return typeof v === 'string' ? v : null;
    })(),
    // Check-in mode. Load-bearing prefill, not decoration: the form re-emits
    // the complete checkin_modes object on every save, so omitting it here
    // would turn self-serve OFF for any organiser who saved an unrelated typo
    // fix — the same rule-12 silent-loss pattern as block `notes` below.
    checkin_modes: (() => {
      const v = (event as unknown as { checkin_modes?: unknown }).checkin_modes;
      return v && typeof v === 'object' && !Array.isArray(v)
        ? (v as { staff?: boolean; self_serve?: boolean })
        : null;
    })(),
  };

  // Pass raw ISO strings + the rest of each row's fields; the form converts
  // them to HH:MM client-side so encode and decode share the browser's tz.
  // Doing the HH:MM derivation here would use the Vercel function's tz
  // (UTC), causing a silent tz drift on every no-edit Save.
  const initialBlocks: InitialBlock[] = blocks.map((b) => ({
    id: b.id,
    start_time: b.start_time,
    end_time: b.end_time,
    kind: b.kind as BlockKind,
    title: b.title,
    host: b.host,
    topics: (Array.isArray(b.topics) ? b.topics : []) as Array<Partial<TopicDraft>>,
    // Prefill from the row (nullable in the DB; the form converts to ''). A
    // no-edit Save would otherwise wipe organiser notes via the full-replace
    // payload — exactly the rule-12 silent-loss pattern.
    notes: b.notes,
    sponsored: b.sponsored,
    sponsor_name: b.sponsor_name,
  }));

  return (
    <NewEventForm
      mode="edit"
      eventId={event.id}
      initialEvent={initialEvent}
      initialBlocks={initialBlocks}
      submit={async (payload: SubmitPayload) => {
        'use server';
        return updateEvent(event.id, { event: payload.event, blocks: payload.blocks });
      }}
    />
  );
}

function Section({
  icon,
  iconBg,
  iconColor,
  title,
  children,
}: {
  icon: string;
  iconBg: string;
  iconColor: string;
  title: string;
  children: React.ReactNode;
}) {
  return (
    <section className="bg-surface-container-lowest border border-outline-variant rounded-card p-lg shadow-sm">
      <div className="flex items-center gap-md mb-md">
        <div aria-hidden className={`w-10 h-10 rounded-full flex items-center justify-center ${iconBg} ${iconColor}`}>
          <Icon name={icon} className="text-[calc(1.25rem*var(--text-scale))]" />
        </div>
        <h2 className="font-headline-sm text-title-lg text-on-surface">{title}</h2>
      </div>
      <div className="space-y-xs">{children}</div>
    </section>
  );
}

// B10 action rows: 44px, icon plus label, outline except the one filled action (the details page's ActionToolbar look).
const ACTION_ROW =
  'inline-flex w-full min-h-11 items-center gap-sm px-md py-sm rounded-lg border font-label-md text-label-md transition-colors text-left';
const ACTION_ROW_OUTLINE = `${ACTION_ROW} border-outline-variant text-on-surface hover:bg-surface-container-high`;
// For the two <Button>s: the same row over Button's outline variant (cn() merges, so these win).
const ACTION_ROW_BUTTON =
  'w-full min-h-11 justify-start gap-sm px-md rounded-lg border-outline-variant bg-transparent font-label-md text-label-md text-on-surface ' +
  // Replace the outline variant's hover and OS-dark tints so these two rows match the five link rows.
  'not-aria-disabled:hover:bg-surface-container-high hover:text-on-surface dark:border-outline-variant dark:bg-transparent dark:hover:bg-surface-container-high';

function ActionCard({
  icon,
  title,
  body,
  children,
}: {
  icon: string;
  title: string;
  body: string;
  children: React.ReactNode;
}) {
  return (
    <div className="bg-surface-container-lowest border border-outline-variant rounded-card p-md shadow-sm">
      <div className="flex items-start gap-sm mb-sm">
        <Icon name={icon} className="text-primary-ink text-[calc(1.25rem*var(--text-scale))] mt-[0.125rem]" />
        <div className="flex-1 min-w-0">
          <h3 className="font-title-lg text-body-lg text-on-surface leading-tight">{title}</h3>
          <p className="font-body-md text-label-md text-on-surface-variant mt-xs">{body}</p>
        </div>
      </div>
      <div className="mt-sm">{children}</div>
    </div>
  );
}
