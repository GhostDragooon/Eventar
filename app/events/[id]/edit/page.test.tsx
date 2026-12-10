import { isValidElement, type ReactElement, type ReactNode } from 'react';
import { vi } from 'vitest';

vi.mock('server-only', () => ({}));
vi.mock('next/navigation', () => ({ redirect: vi.fn(), notFound: vi.fn() }));

type Role = 'organiser_admin' | 'organiser_member' | 'body_admin' | 'auditor' | 'eventar_staff';
let mockRole: Role = 'organiser_member';
let mockStaffId = 'staff-1';
// The role predicates and canManageEvent stay REAL: this file proves the page asks them
// and hands the answer to the Publish card, the wiring the component tests cannot see.
vi.mock('@/lib/auth', async (importOriginal) => ({
  ...(await importOriginal<typeof import('@/lib/auth')>()),
  requireStaff: vi.fn(async () => ({
    id: mockStaffId,
    email: 'organizer@example.com',
    role: mockRole,
    full_name: 'Org Aniser',
    organisation_id: 'org-1',
  })),
}));

const eventRow = {
  id: 'event-1',
  title: 'Clinical Skills Day',
  topic: null,
  start_time: '2026-10-05T01:00:00.000Z',
  end_time: '2026-10-05T04:00:00.000Z',
  timezone: 'Asia/Hong_Kong',
  venue_name: 'Queen Mary Hospital',
  venue_address: null,
  city: 'Hong Kong',
  region: null,
  country: 'China',
  latitude: 22.27,
  longitude: 114.13,
  description: null,
  status: 'draft',
  max_attendees: null as number | null,
  created_by: 'staff-1',
  organisation_id: 'org-1',
  registration_open_at: null,
  registration_close_at: null as string | null,
};

// A chainable stand-in for the query builder. Every method returns the chain; awaiting
// it resolves to an empty result; maybeSingle() on `events` returns the draft above.
function fakeClient() {
  const chain = (table: string): unknown =>
    new Proxy(function () {}, {
      get(_t, prop) {
        if (prop === 'then') return (resolve: (v: unknown) => void) => resolve({ data: [], count: 0, error: null });
        if (prop === 'maybeSingle') return async () => ({ data: table === 'events' ? eventRow : null, error: null });
        return () => chain(table);
      },
      apply: () => chain(table),
    });
  return { from: (table: string) => chain(table) };
}
vi.mock('@/lib/supabase/server', () => ({ supabaseServer: async () => fakeClient() }));
vi.mock('@/lib/supabase/admin', () => ({ supabaseAdmin: () => fakeClient() }));
vi.mock('@/lib/cpd/authorisedBodies', () => ({ listAuthorisedBodies: vi.fn(async () => ({ bodies: [], unavailable: false })) }));
vi.mock('./actions', () => ({ publishEvent: vi.fn(), getEventQrPng: vi.fn(), exportRegistrantsCsv: vi.fn() }));
vi.mock('./updateAction', () => ({ updateEvent: vi.fn() }));

import { afterEach, describe, expect, it } from 'vitest';
import PublishDraftButton from './PublishDraftButton';
import DownloadQrButton from '@/components/DownloadQrButton';
import ExportRegistrantsButton from '@/components/ExportRegistrantsButton';
import { StatusPill as LifecyclePill } from '@/components/lifecycle/StatusPill';
import { DraftSavedBanner } from '@/components/event-form/DraftSavedBanner';
import { Breadcrumbs } from '@/components/navigation/Breadcrumbs';
import { CpdAccreditationSection } from '@/components/details/CpdAccreditationSection';
import { MultiBodyAccreditationWizard } from '@/components/details/MultiBodyAccreditationWizard';
import StaffEventEditPage, { generateMetadata } from './page';
import { NOT_EVENT_WRITER, eventWriteRefusal } from '@/lib/lifecycle/eventLifecycle';

// The page is an async server component; calling it yields the element tree without
// rendering anything, so the Publish card's props can be read straight off it.
function findAll(node: ReactNode, type: unknown, found: ReactElement[] = []): ReactElement[] {
  if (Array.isArray(node)) node.forEach((n) => findAll(n, type, found));
  else if (isValidElement(node)) {
    if (node.type === type) found.push(node);
    findAll((node.props as { children?: ReactNode }).children, type, found);
  }
  return found;
}

async function draftTree(role: Role, saved?: string) {
  mockRole = role;
  return StaffEventEditPage({ params: Promise.resolve({ id: 'event-1' }), searchParams: Promise.resolve(saved ? { saved } : {}) });
}

// The card that wraps the Publish control: the nearest element carrying a `title` and a
// `body` whose subtree contains PublishDraftButton.
function publishCardOf(tree: ReactNode): { title: string; body: string } {
  const holders: ReactElement[] = [];
  (function walk(node: ReactNode) {
    if (Array.isArray(node)) return node.forEach(walk);
    if (!isValidElement(node)) return;
    const props = node.props as { title?: unknown; body?: unknown; children?: ReactNode };
    if (typeof props.title === 'string' && typeof props.body === 'string' && findAll(props.children, PublishDraftButton).length > 0) {
      holders.push(node);
    }
    walk(props.children);
  })(tree);
  const card = holders.at(-1);
  expect(card, 'a card wraps the Publish control').toBeDefined();
  return card!.props as { title: string; body: string };
}

// P2a: body_admin and auditor were offered a Publish button on a draft and ended on a
// crash page. The card is told per role whether to show the button or the reason.
describe('draft edit page hands the Publish card what this role may do', () => {
  it.each([
    ['organiser_admin', true],
    ['organiser_member', true],
    ['eventar_staff', true],
  ] as const)('%s: canPublish %s', async (role, canPublish) => {
    const cards = findAll(await draftTree(role), PublishDraftButton);
    expect(cards, 'exactly one Publish card on a draft').toHaveLength(1);
    expect(cards[0].props).toMatchObject({ eventId: 'event-1', canPublish });
  });
});

// The card sits OUTSIDE the form, so it publishes the SAVED version (said in its body);
// and a published event is read-only until P9b (said by PublishDraftButton, above the
// button). Both are said BEFORE the one-way step (user-lens 2026-10-02: an unsaved title
// fix went live with the old title, and the page that followed offered "ask an admin"
// even to an admin).
describe('the Publish card is honest before the one-way step', () => {
  it.each(['organiser_admin', 'organiser_member', 'eventar_staff'] as const)('%s is told it publishes the last saved version', async (role) => {
    const card = publishCardOf(await draftTree(role));
    expect(card.title).toBe('Ready to publish?');
    expect(card.body).toMatch(/version you last saved/i);
    // The one-way warning itself lives in PublishDraftButton, at reading size.
    expect(card.body).not.toMatch(/cannot be edited after publishing/i);
  });

  it('uses no em-dash in the card copy (D14)', async () => {
    for (const role of ['organiser_admin', 'organiser_member'] as const) {
      const card = publishCardOf(await draftTree(role));
      expect(`${card.title}${card.body}`).not.toContain('\u2014');
    }
  });
});

// Q51 (Ivan, 2026-11-07): body_admin and auditor are read-only, and a member edits only its own events. They get the
// reason and no form, no Publish card, no accreditation card.
describe('draft edit page for an account that may not change this event', () => {
  afterEach(() => { mockStaffId = 'staff-1'; });
  it.each([['body_admin', 'staff-1'], ['auditor', 'staff-1'], ['organiser_member', 'staff-2']] as const)('%s (%s): the reason, read-only view, no live controls', async (role, id) => {
    mockStaffId = id;
    const tree = await draftTree(role);
    expect(findAll(tree, PublishDraftButton)).toHaveLength(0);
    // The read-only view still shows the accreditation, with no live Save (user-lens 2026-11-07: "View").
    const cpd = findAll(tree, CpdAccreditationSection);
    expect(cpd.every((c) => (c.props as { canSetAccreditation: boolean }).canSetAccreditation === false)).toBe(true);
    expect(textOf(tree)).toContain(eventWriteRefusal(role));
    // A body_admin who created an old draft itself is not told 'only the organiser who created this event'.
    if (role !== 'organiser_member') expect(textOf(tree)).not.toContain(NOT_EVENT_WRITER);
  });

  // UX-R1: the crumb names the page as it is for this role.
  it.each([['body_admin', 'View'], ['auditor', 'View'], ['organiser_admin', 'Edit']] as const)('%s: breadcrumb ends in %s', async (role, label) => {
    const crumbs = findAll(await draftTree(role), Breadcrumbs);
    const items = (crumbs[0].props as { items: { label: string }[] }).items;
    expect(items[items.length - 1].label).toBe(label);
  });
});

// set_event_cpd_config admits only organiser_admin and eventar_staff; the accreditation
// card used to offer every role a live Save that ended in a refusal blaming the owner.
describe('draft edit page hands the accreditation card what this role may do', () => {
  it.each([
    ['organiser_admin', true],
    ['organiser_member', false],
    ['eventar_staff', true],
  ] as const)('%s: canSetAccreditation %s', async (role, canSet) => {
    const cards = findAll(await draftTree(role), CpdAccreditationSection);
    expect(cards, 'exactly one accreditation card').toHaveLength(1);
    expect(cards[0].props).toMatchObject({ canSetAccreditation: canSet });
  });
});

// UX-03: the confirm needs the event's own facts, and c1's banner needs to know the page was reached by Save draft.
describe('draft edit page feeds the confirm and the saved banner', () => {
  it('hands the Publish card the event title, start, timezone and registration open time', async () => {
    const [card] = findAll(await draftTree('organiser_admin'), PublishDraftButton);
    expect(card.props).toMatchObject({
      title: 'Clinical Skills Day',
      startIso: '2026-10-05T01:00:00.000Z',
      timezone: 'Asia/Hong_Kong',
      registrationOpenIso: null,
    });
  });

  it.each([
    [undefined, false],
    ['1', true],
    ['0', false],
  ] as const)('?saved=%s: savedOnLoad %s', async (saved, expected) => {
    const banners = findAll(await draftTree('organiser_admin', saved), DraftSavedBanner);
    expect(banners, 'one saved banner on a draft').toHaveLength(1);
    expect(banners[0].props).toMatchObject({ eventId: 'event-1', savedOnLoad: expected, canPublish: true });
  });

});

// RV-FINAL F60: a published event said "Need a change? Ask an admin" although no one can edit details or the agenda.
// The copy now says so and names only what exists: accreditation on this page, the registration close date on the
// Event Manager page, cancel and create on the Events page.
function textOf(node: ReactNode): string {
  if (Array.isArray(node)) return node.map(textOf).join('');
  if (typeof node === 'string' || typeof node === 'number') return String(node);
  if (isValidElement(node)) return textOf((node.props as { children?: ReactNode }).children);
  return '';
}
function hrefsOf(node: ReactNode, found: string[] = []): string[] {
  if (Array.isArray(node)) node.forEach((n) => hrefsOf(n, found));
  else if (isValidElement(node)) {
    const props = node.props as { href?: unknown; children?: ReactNode };
    if (typeof props.href === 'string') found.push(props.href);
    hrefsOf(props.children, found);
  }
  return found;
}

describe('a published or cancelled event says what is locked and what can still be done', () => {
  const original = eventRow.status;
  afterEach(() => {
    eventRow.status = original;
  });

  it('published: details locked, no "ask an admin", names the real next steps with working links', async () => {
    eventRow.status = 'published';
    const tree = await draftTree('organiser_admin');
    const text = textOf(tree).replace(/\s+/g, ' ');
    expect(text).toContain('Details are locked after publishing.');
    // B10 (Ivan's pick, 2026-12-10): one short line, then the two places that still change something.
    expect(text).toContain('Registration close date: Event Manager');
    expect(text).toContain('Cancel the event: Events');
    expect(text).not.toContain('change accreditation above');
    expect(text).not.toMatch(/ask an admin|isn.t available yet/i);
    expect(hrefsOf(tree)).toEqual(expect.arrayContaining(['/events/event-1/details', '/dashboard']));
  });

  // User-lens 2026-11-07: a member was told it could change the accreditation, next to "Your role can't set it".
  it('published, organiser_member creator: not told it can change the accreditation', async () => {
    eventRow.status = 'published';
    const text = textOf(await draftTree('organiser_member')).replace(/\s+/g, ' ');
    expect(text).toContain('Details are locked after publishing');
    expect(text).not.toContain('change accreditation above');
    expect(text).toContain('Registration close date: Event Manager');
  });

  it('cancelled: does not offer to cancel again or to change registration', async () => {
    eventRow.status = 'cancelled';
    const tree = await draftTree('organiser_admin');
    const text = textOf(tree).replace(/\s+/g, ' ');
    // Option C (Ivan's pick, 2026-12-10): the line names the real reason, and the accreditation card and the
    // multi-body wizard are closed even for an admin.
    expect(text).toContain('This event is cancelled. Its details can no longer be changed.');
    expect(text).not.toContain('Details are locked after publishing');
    // Ivan's pick 2B, 2026-12-10: the line sits under the title, once, so the reason comes before the read-only cards.
    expect(textOf(findAll(tree, 'header')[0])).toContain('This event is cancelled. Its details can no longer be changed.');
    expect(text.split('This event is cancelled. Its details').length - 1).toBe(1);
    expect(findAll(tree, CpdAccreditationSection)[0].props).toMatchObject({ cancelled: true });
    expect(findAll(tree, MultiBodyAccreditationWizard)[0].props).toMatchObject({ canSetAccreditation: false });
    // Ivan's pick 1B, 2026-12-10: nothing on the page can change, so the crumb says View.
    const items = (findAll(tree, Breadcrumbs)[0].props as { items: { label: string }[] }).items;
    expect(items[items.length - 1].label).toBe('View');
    expect(text).not.toMatch(/create a new event/i);
    expect(text).not.toMatch(/cancel the event|registration close date/i);
  });
});

// B10 (Ivan's pick A, 2026-12-10): the six link cards, four of which repeated their own link, became one list of
// 44px rows with one filled action. The state line and the export reason stay: they carry state, not paraphrase.
describe('published event: one action list', () => {
  const original = eventRow.status;
  afterEach(() => {
    eventRow.status = original;
  });

  function panelOf(tree: ReactNode): ReactElement {
    const asides = findAll(tree, 'aside');
    expect(asides, 'one action panel').toHaveLength(1);
    return asides[0];
  }
  // Links and the two download buttons, in reading order.
  function actionsOf(node: ReactNode, found: string[] = []): string[] {
    if (Array.isArray(node)) node.forEach((n) => actionsOf(n, found));
    else if (isValidElement(node)) {
      const props = node.props as { href?: unknown; children?: ReactNode };
      if (node.type === DownloadQrButton) found.push('download-qr');
      else if (node.type === ExportRegistrantsButton) found.push('export');
      else if (typeof props.href === 'string') found.push(props.href);
      actionsOf(props.children, found);
    }
    return found;
  }

  it('lists the actions in one card, check-in first', async () => {
    eventRow.status = 'published';
    const panel = panelOf(await draftTree('organiser_admin'));
    expect(actionsOf(panel)).toEqual([
      '/events/event-1/checkin',
      '/events/event-1/details',
      '/events/event-1',
      '/events/event-1/analytics',
      'download-qr',
      '/events/event-1/poster',
      'export',
    ]);
    const text = textOf(panel);
    expect(text).not.toContain('Live and accepting registrations.');
    expect(text).not.toMatch(/Tablet-friendly|Registration progress|post-event survey|Anyone who scans/);
  });

  it('fills only Open check-in; every row is at least 44px', async () => {
    eventRow.status = 'published';
    const panel = panelOf(await draftTree('organiser_admin'));
    const rows: string[] = [];
    (function walk(n: ReactNode) {
      if (Array.isArray(n)) return n.forEach(walk);
      if (!isValidElement(n)) return;
      const props = n.props as { className?: unknown; href?: unknown; children?: ReactNode };
      if (typeof props.className === 'string' && (typeof props.href === 'string' || n.type === DownloadQrButton || n.type === ExportRegistrantsButton)) {
        rows.push(props.className);
      }
      walk(props.children);
    })(panel);
    expect(rows).toHaveLength(7);
    expect(rows.every((c) => /\bmin-h-11\b/.test(c))).toBe(true);
    expect(rows.filter((c) => /\bbg-primary\b/.test(c))).toHaveLength(1);
    expect(rows[0]).toMatch(/\bbg-primary\b/);
  });

  it.each([
    ['2099-01-01T01:00:00.000Z', '2099-01-01T04:00:00.000Z', true, 'Available once the event ends.'],
    ['2026-10-05T01:00:00.000Z', '2026-10-05T04:00:00.000Z', false, 'Registration closed (event ended).'],
  ])('keeps the export reason and ties it to the button (start %s)', async (start, end, disabled, reasonText) => {
    const times = { start: eventRow.start_time, end: eventRow.end_time };
    eventRow.status = 'published';
    eventRow.start_time = start;
    eventRow.end_time = end;
    try {
      const panel = panelOf(await draftTree('organiser_admin'));
      const [exp] = findAll(panel, ExportRegistrantsButton);
      const props = exp.props as { disabled?: boolean; describedBy?: string };
      expect(props.disabled).toBe(disabled);
      const reason = findAll(panel, 'p').find((p) => (p.props as { id?: string }).id === props.describedBy);
      expect(reason, 'a reason line with the id the button points at').toBeDefined();
      expect(textOf(reason)).toBe(reasonText);
    } finally {
      eventRow.start_time = times.start;
      eventRow.end_time = times.end;
    }
  });

  // The first line follows computeLifecycle, as the details page and the Events list do (Ivan's pick B, 2026-12-10).
  // It used to read only "full or not", so an ended or live event said "Live and accepting registrations.".
  const minutesFromNow = (m: number) => new Date(Date.now() + m * 60_000).toISOString();
  it.each([
    ['registering', '2099-01-01T01:00:00.000Z', '2099-01-01T04:00:00.000Z', null, null, 'Registering'],
    ['full', '2099-01-01T01:00:00.000Z', '2099-01-01T04:00:00.000Z', null, 0, 'At capacity'],
    ['closed by date', '2099-01-01T01:00:00.000Z', '2099-01-01T04:00:00.000Z', '2026-01-01T00:00:00.000Z', null, 'Upcoming'],
    ['live', minutesFromNow(-10), minutesFromNow(360), null, null, 'Live'],
    ['ended', '2026-10-05T01:00:00.000Z', '2026-10-05T04:00:00.000Z', null, null, 'Completed'],
  ] as const)('shows the lifecycle chip when %s', async (_state, start, end, closeAt, max, chip) => {
    const saved = { ...eventRow };
    Object.assign(eventRow, { status: 'published', start_time: start, end_time: end, registration_close_at: closeAt, max_attendees: max });
    try {
      const panel = panelOf(await draftTree('organiser_admin'));
      const [pill] = findAll(panel, LifecyclePill);
      expect(pill, 'the shared lifecycle chip').toBeDefined();
      const rendered = (LifecyclePill as (p: unknown) => ReactElement)(pill.props);
      expect(textOf(rendered)).toBe(chip);
      expect(textOf(panel)).not.toContain('accepting registrations');
    } finally {
      Object.assign(eventRow, saved);
    }
  });

  it('names capacity in the export reason when the event has one', async () => {
    const saved = { ...eventRow };
    Object.assign(eventRow, { status: 'published', start_time: '2099-01-01T01:00:00.000Z', end_time: '2099-01-01T04:00:00.000Z', max_attendees: 50 });
    try {
      const panel = panelOf(await draftTree('organiser_admin'));
      const reason = findAll(panel, 'p').find((p) => (p.props as { id?: string }).id === 'export-reason');
      expect(textOf(reason)).toBe('Available once the event ends or reaches capacity.');
    } finally {
      Object.assign(eventRow, saved);
    }
  });
});

// Two Save buttons on one screen: the accreditation card's own, and the form's at the bottom. Without the line the
// organiser cannot tell which one saves what (walk finding #27).
// The header pill printed the stored status ("published" for an event that had ended). It now shows the lifecycle
// chip the panel and the details page show, so the two never disagree (Ivan's pick B, 2026-12-10).
describe('the header shows the lifecycle chip', () => {
  it.each([
    ['draft', '2099-01-01T01:00:00.000Z', '2099-01-01T04:00:00.000Z', 'Draft'],
    ['published', '2099-01-01T01:00:00.000Z', '2099-01-01T04:00:00.000Z', 'Registering'],
    ['published', '2026-10-05T01:00:00.000Z', '2026-10-05T04:00:00.000Z', 'Completed'],
    ['cancelled', '2026-10-05T01:00:00.000Z', '2026-10-05T04:00:00.000Z', 'Cancelled'],
    ['completed', '2026-10-05T01:00:00.000Z', '2026-10-05T04:00:00.000Z', 'Completed'],
    // The query mock counts 0 registrations, so a capacity of 0 is full.
    ['full', '2099-01-01T01:00:00.000Z', '2099-01-01T04:00:00.000Z', 'At capacity'],
  ] as const)('%s event, %s to %s, reads %s', async (status, start, end, chip) => {
    const saved = { ...eventRow };
    const full = status === 'full';
    Object.assign(eventRow, { status: full ? 'published' : status, start_time: start, end_time: end, max_attendees: full ? 0 : null });
    try {
      const [header] = findAll(await draftTree('organiser_admin'), 'header');
      const [pill] = findAll(header, LifecyclePill);
      expect(pill, 'the shared lifecycle chip in the header').toBeDefined();
      expect(textOf((LifecyclePill as (p: unknown) => ReactElement)(pill.props))).toBe(chip);
    } finally {
      Object.assign(eventRow, saved);
    }
  });
});

describe('draft edit page says what the accreditation Save covers', () => {
  function textOf(node: ReactNode): string {
    if (Array.isArray(node)) return node.map(textOf).join(' ');
    if (typeof node === 'string') return node;
    return isValidElement(node) ? textOf((node.props as { children?: ReactNode }).children) : '';
  }
  const line = /Saves accreditation only\. Use Save changes at the bottom for the rest of the event\./;

  it.each(['organiser_admin', 'eventar_staff'] as const)('%s: the line sits with the accreditation card', async (role) => {
    expect(textOf(await draftTree(role))).toMatch(line);
  });

  it.each(['organiser_member', 'body_admin', 'auditor'] as const)('%s: no line, the card has no live Save for this role', async (role) => {
    expect(textOf(await draftTree(role))).not.toMatch(line);
  });
});

// Ivan's pick 1B, 2026-12-10: the browser tab says what the breadcrumb says, so the tab and a screen reader agree with the page.
describe('the tab title follows the breadcrumb', () => {
  afterEach(() => { eventRow.status = 'draft'; });
  it.each([
    ['organiser_admin', 'draft', 'Edit event'],
    ['organiser_admin', 'published', 'Edit event'],
    ['organiser_admin', 'cancelled', 'View event'],
    ['auditor', 'draft', 'View event'],
  ] as const)('%s on a %s event: %s', async (role, status, title) => {
    mockRole = role;
    eventRow.status = status;
    const meta = await generateMetadata({ params: Promise.resolve({ id: 'event-1' }) });
    expect(meta.title).toBe(title);
    expect(meta.robots).toEqual({ index: false, follow: false });
  });
});
