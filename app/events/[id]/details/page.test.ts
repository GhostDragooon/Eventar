import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

vi.mock('server-only', () => ({}));
vi.mock('@/lib/origin', () => ({ getRequestOrigin: async () => 'https://events.example.test' }));

const h = vi.hoisted(() => ({
  staff: {} as Record<string, unknown>,
  tables: {} as Record<string, Record<string, unknown>[]>,
}));

vi.mock('@/lib/auth', async (importOriginal) => ({
  ...(await importOriginal<typeof import('@/lib/auth')>()),
  requireStaff: async () => h.staff,
}));
// The details page reads through BOTH clients: the session client under RLS, and the
// service-role client for email_log / credit_ledger / participation_evidence and the
// organisation's authorised bodies. The fake serves the same tables to either.
vi.mock('@/lib/supabase/server', async () => {
  const { fakeSupabase } = await import('@/tests/helpers/staffPageFakes');
  return { supabaseServer: async () => fakeSupabase(h.tables) };
});
vi.mock('@/lib/supabase/admin', async () => {
  const { fakeSupabase } = await import('@/tests/helpers/staffPageFakes');
  return { supabaseAdmin: () => fakeSupabase(h.tables) };
});

import { NOW, ended, eventRow, settle, textOf } from '@/tests/helpers/staffPageFakes';
import EventDetailsPage from './page';
import { PublishedNextSteps } from '@/components/details/PublishedNextSteps';
import { FeedbackSection } from '@/components/details/FeedbackSection';
import { ReadinessStrip, type ReadinessCell } from '@/components/details/ReadinessStrip';
import { EmailSendControls } from './EmailSendControls';
import { AttendanceExportButton } from './AttendanceExportButton';
import { CollegeExportButton } from './CollegeExportButton';
import { EvidenceExportButton } from './EvidenceExportButton';
import { CpdAccreditationSection } from '@/components/details/CpdAccreditationSection';
import { MultiBodyAccreditationWizard } from '@/components/details/MultiBodyAccreditationWizard';

const staff = (role: string, organisation_id: string) => ({
  id: 'staff-1', email: 'staff@example.test', role, full_name: null, organisation_id,
});
const open = (id: string, searchParams: { published?: string } = {}) =>
  settle(() => EventDetailsPage({ params: Promise.resolve({ id }), searchParams: Promise.resolve(searchParams) }));

// A published event of org B: readable by any session (events_public_read_published),
// and this page also renders admin-client values (credits issued, the organisation's
// authorised bodies) that belong to org B alone.
const eventB = eventRow({ id: 'bbbbbbbb-0000-4000-8000-000000000001', title: 'Org B event', organisation_id: 'org-b' });

describe('/events/[id]/details — Event Manager', () => {
  beforeEach(() => {
    vi.useFakeTimers({ toFake: ['Date'] });
    vi.setSystemTime(NOW);
    h.tables = { events: [eventB] };
  });
  afterEach(() => vi.useRealTimers());

  it("is a 404 for another organisation's staff", async () => {
    h.staff = staff('organiser_admin', 'org-a');
    expect(await open('bbbbbbbb-0000-4000-8000-000000000001')).toEqual({ kind: 'notFound' });
  });

  it('renders for the organisation that owns the event', async () => {
    h.staff = staff('organiser_admin', 'org-b');
    const out = await open('bbbbbbbb-0000-4000-8000-000000000001');
    expect(out.kind).toBe('render');
    if (out.kind !== 'render') return;
    expect(textOf(out.tree)).toContain('Org B event');
  });

  it('renders for eventar_staff on any organisation', async () => {
    h.staff = staff('eventar_staff', 'org-z');
    expect((await open('bbbbbbbb-0000-4000-8000-000000000001')).kind).toBe('render');
  });

  it('is a 404 for an event that does not exist', async () => {
    h.staff = staff('organiser_admin', 'org-a');
    expect(await open('no-such-event')).toEqual({ kind: 'notFound' });
  });
});

// UX-01 pick a1: Publish lands here with `?published=1`. Only an event that really is published may show it.
function findAll(node: unknown, type: unknown, found: { props: Record<string, unknown> }[] = []) {
  if (Array.isArray(node)) node.forEach((n) => findAll(n, type, found));
  else if (node && typeof node === 'object') {
    const el = node as { type?: unknown; props?: { children?: unknown } & Record<string, unknown> };
    // A string matches a component by name, for one this file cannot import (ActionToolbar is local to the page).
    if (el.type === type || (typeof el.type === 'function' && el.type.name === type)) found.push(el as { props: Record<string, unknown> });
    findAll(el.props?.children, type, found);
  }
  return found;
}

describe('/events/[id]/details: the Published next steps card', () => {
  beforeEach(() => {
    vi.useFakeTimers({ toFake: ['Date'] });
    vi.setSystemTime(NOW);
    h.staff = staff('organiser_admin', 'org-b');
  });
  afterEach(() => vi.useRealTimers());

  async function cardsFor(row: ReturnType<typeof eventRow>, searchParams: { published?: string }) {
    h.tables = { events: [row] };
    const out = await open(row.id as string, searchParams);
    expect(out.kind).toBe('render');
    return out.kind === 'render' ? findAll(out.tree, PublishedNextSteps) : [];
  }

  const inHours = (h: number) => new Date(+NOW + h * 3_600_000).toISOString();

  it('shows after publishing, with the event id, the canonical origin and when check-in opens', async () => {
    const cards = await cardsFor(
      eventRow({ id: 'bbbbbbbb-0000-4000-8000-000000000002', organisation_id: 'org-b', status: 'published', start_time: inHours(3), end_time: inHours(6) }),
      { published: '1' },
    );
    expect(cards).toHaveLength(1);
    expect(cards[0].props).toMatchObject({ eventId: 'bbbbbbbb-0000-4000-8000-000000000002', origin: 'https://events.example.test' });
    expect(String(cards[0].props.checkinOpens)).toMatch(/^Check-in opens at .*60 minutes before the start\.$/);
  });

  it('says check-in is already open when the event has started', async () => {
    const cards = await cardsFor(eventRow({ id: 'bbbbbbbb-0000-4000-8000-000000000002', organisation_id: 'org-b', status: 'published' }), { published: '1' });
    expect(cards[0].props.checkinOpens).toBe('Check-in is open now.');
  });

  it('does not show on an ordinary visit', async () => {
    expect(await cardsFor(eventRow({ id: 'bbbbbbbb-0000-4000-8000-000000000002', organisation_id: 'org-b', status: 'published' }), {})).toHaveLength(0);
  });

  it('does not show for a draft even with the flag: it would say "live" about an event that is not', async () => {
    expect(await cardsFor(eventRow({ id: 'bbbbbbbb-0000-4000-8000-000000000003', organisation_id: 'org-b', status: 'draft' }), { published: '1' })).toHaveLength(0);
  });
});

// Acceptance walk MAJOR #20: a draft is not running, so nothing about the survey or the post-event feedback applies yet.
describe('/events/[id]/details: a draft', () => {
  beforeEach(() => {
    vi.useFakeTimers({ toFake: ['Date'] });
    vi.setSystemTime(NOW);
    h.staff = staff('organiser_admin', 'org-b');
  });
  afterEach(() => vi.useRealTimers());

  async function treeFor(row: ReturnType<typeof eventRow>) {
    h.tables = { events: [row] };
    const out = await open(row.id as string);
    expect(out.kind).toBe('render');
    return out.kind === 'render' ? out.tree : null;
  }
  const surveyCell = (tree: unknown) =>
    (findAll(tree, ReadinessStrip)[0].props.cells as ReadinessCell[]).find((c) => c.label === 'Survey');
  const later = { start_time: new Date(+NOW + 31 * 86_400_000).toISOString(), end_time: new Date(+NOW + 31 * 86_400_000 + 3 * 3_600_000).toISOString() };

  it('shows no feedback card and a survey cell that says it is not armed', async () => {
    const tree = await treeFor(eventRow({ id: 'bbbbbbbb-0000-4000-8000-000000000003', organisation_id: 'org-b', status: 'draft', ...later }));
    expect(findAll(tree, FeedbackSection)).toHaveLength(0);
    expect(surveyCell(tree)).toMatchObject({ value: 'Not armed', note: 'after you publish' });
  });

  it('a published event keeps the feedback card and an armed survey', async () => {
    const tree = await treeFor(eventRow({ id: 'bbbbbbbb-0000-4000-8000-000000000002', organisation_id: 'org-b', status: 'published', ...later }));
    expect(findAll(tree, FeedbackSection)).toHaveLength(1);
    expect(surveyCell(tree)).toMatchObject({ value: 'Armed' });
  });
});

// UX-R8 (Ivan, 2026-11-22: "auditor is view only at all times"): the send-email controls are an action the server
// refuses unless the role can write the event (emailActions.ts canWriteEvent), so a read-only role must not be shown them.
function hasEmailControls(node: unknown): boolean {
  if (Array.isArray(node)) return node.some(hasEmailControls);
  if (!node || typeof node !== 'object') return false;
  const el = node as { type?: unknown; props?: Record<string, unknown> };
  if (el.type === EmailSendControls) return true;
  return Object.values(el.props ?? {}).some(hasEmailControls);
}

describe('/events/[id]/details: send-email controls on a live event', () => {
  beforeEach(() => {
    vi.useFakeTimers({ toFake: ['Date'] });
    vi.setSystemTime(NOW);
    h.tables = { events: [eventRow({ id: 'bbbbbbbb-0000-4000-8000-000000000004', organisation_id: 'org-b', created_by: 'staff-1', start_time: new Date(+NOW - 600_000).toISOString(), end_time: new Date(+NOW + 7_200_000).toISOString() })] };
  });
  afterEach(() => vi.useRealTimers());

  it.each([['organiser_admin', true], ['auditor', false], ['body_admin', false]])('%s: controls shown = %s', async (role, shown) => {
    h.staff = staff(role as string, 'org-b');
    const out = await open('bbbbbbbb-0000-4000-8000-000000000004');
    expect(out.kind).toBe('render');
    expect(out.kind === 'render' && hasEmailControls(out.tree)).toBe(shown);
  });
});

// Review pick 3A, 2026-11-30: a finished event said the survey was armed and that downloads would come later.
describe('/events/[id]/details: a finished event nobody checked in to', () => {
  const ID = 'bbbbbbbb-0000-4000-8000-000000000005';
  beforeEach(() => {
    vi.useFakeTimers({ toFake: ['Date'] });
    vi.setSystemTime(NOW);
    h.staff = staff('organiser_admin', 'org-b');
  });
  afterEach(() => vi.useRealTimers());

  async function treeFor(over: Record<string, unknown>, statuses: string[]) {
    h.tables = {
      events: [eventRow({ id: ID, organisation_id: 'org-b', created_by: 'staff-1', ...over })],
      registrations: statuses.map((status, i) => ({ id: `r${i}`, event_id: ID, status, full_name: `Person ${i}` })),
    };
    const out = await open(ID);
    expect(out.kind).toBe('render');
    return out.kind === 'render' ? out.tree : null;
  }
  const cell = (tree: unknown, label: string) =>
    (findAll(tree, ReadinessStrip)[0].props.cells as ReadinessCell[]).find((c) => c.label === label);
  const reasons = (tree: unknown) =>
    [EvidenceExportButton, CollegeExportButton, AttendanceExportButton].map((b) => findAll(tree, b)[0].props.disabledReason);

  it('says what happened in the tiles and under the downloads', async () => {
    const tree = await treeFor(ended, ['registered', 'registered']);
    expect(cell(tree, 'Survey')).toMatchObject({ value: '0', note: 'no responses' });
    expect(cell(tree, 'Passes sent')).toMatchObject({ note: '2 not sent' });
    expect(reasons(tree)).toEqual(Array(3).fill('No attendance was recorded.'));
  });

  it('keeps the credit reason when someone did check in', async () => {
    const tree = await treeFor(ended, ['attended']);
    expect(reasons(tree)).toEqual([undefined, undefined, undefined]);
  });

  it('keeps the survey armed until its send time, ten minutes after the end', async () => {
    const at = (minutes: number) => new Date(+NOW + minutes * 60_000).toISOString();
    const justEnded = await treeFor({ start_time: at(-120), end_time: at(-2) }, ['attended']);
    expect(cell(justEnded, 'Survey')).toMatchObject({ value: 'Armed', note: 'fires 10 min after end' });
    const later = await treeFor({ start_time: at(-120), end_time: at(-11) }, ['attended']);
    expect(cell(later, 'Survey')).toMatchObject({ value: '0', note: 'no responses' });
  });

  it('a live event keeps the forward wording', async () => {
    const tree = await treeFor({}, ['registered', 'registered']);
    expect(cell(tree, 'Survey')).toMatchObject({ value: 'Armed', note: 'fires 10 min after end' });
    expect(cell(tree, 'Passes sent')).toMatchObject({ note: '2 outstanding' });
    expect(reasons(tree)).toEqual([undefined, undefined, undefined]);
  });
});

// Option C (Ivan's pick, 2026-12-10): a cancelled event's accreditation card and wizard are closed, even for an admin.
describe('/events/[id]/details: a cancelled event', () => {
  beforeEach(() => {
    vi.useFakeTimers({ toFake: ['Date'] });
    vi.setSystemTime(NOW);
    h.staff = staff('organiser_admin', 'org-b');
  });
  afterEach(() => vi.useRealTimers());

  it.each([
    ['cancelled', true],
    ['published', false],
  ])('%s: card cancelled=%s, wizard open only when not cancelled', async (status, cancelled) => {
    const row = eventRow({ id: 'bbbbbbbb-0000-4000-8000-000000000009', organisation_id: 'org-b', status });
    h.tables = { events: [row] };
    const out = await open(row.id as string);
    expect(out.kind).toBe('render');
    if (out.kind !== 'render') return;
    expect(findAll(out.tree, CpdAccreditationSection)[0].props).toMatchObject({ cancelled });
    expect(findAll(out.tree, MultiBodyAccreditationWizard)[0].props).toMatchObject({ canSetAccreditation: !cancelled });
    // Ivan's pick 1B, 2026-12-10: the toolbar says View, as it does for an event this account may not change.
    expect(findAll(out.tree, 'ActionToolbar')[0].props).toMatchObject({ writable: !cancelled });
    // Ivan's pick 3B, 2026-12-10: a cancelled event will have no analytics, so the "after the event" button goes.
    const bar = findAll(out.tree, 'ActionToolbar')[0] as unknown as { type: (p: unknown) => unknown; props: unknown };
    expect(textOf(bar.type(bar.props)).includes('Analytics (after the event)')).toBe(!cancelled);
  });
});
