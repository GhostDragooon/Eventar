/** @vitest-environment jsdom */
// cpdActions.ts is a Server Action module ('use server') — pulls in
// next/cache, forbidden in jsdom builds. These tests are about the
// section's own rendering given its props, not the action itself.
vi.mock('@/app/events/[id]/details/cpdActions', () => ({
  setEventCpdConfig: vi.fn(),
}));

import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { cleanup, render, screen } from '@testing-library/react';
import { CpdAccreditationSection, durationPrefill } from './CpdAccreditationSection';

afterEach(cleanup);

const bodies = [{ id: 'b1', full_name: 'HK College of Pathologists', short_name: 'HKCP', cycle_config: {} }];

describe('CpdAccreditationSection — multi-body coexistence', () => {
  // Regression test: a prior version passed currentBodyId/currentHours
  // straight through and never disabled the field for multiBodyConfigured,
  // so a stale pre-wizard value stayed live, editable, and submittable while
  // a banner claimed the field "stays empty on purpose" (found live,
  // 2026-08-21 user-lens review).
  it('locks the legacy field and states the value shown is stale, not in effect', () => {
    render(
      <CpdAccreditationSection
        eventId="e1"
        startTime="2026-09-01T00:00:00Z"
        bodies={bodies}
        currentBodyId="b1"
        currentHours={3}
        creditsIssued={0}
        multiBodyConfigured
      />,
    );
    expect(screen.getByLabelText(/accrediting body/i)).toBeDisabled();
    expect(screen.getByLabelText(/cpd hours/i)).toBeDisabled();
    expect(screen.getByRole('button', { name: /save/i })).toBeDisabled();
    expect(screen.queryByText(/stays empty on purpose/i)).toBeNull();
    expect(screen.getByText(/locked/i)).toBeTruthy();
    expect(screen.getByText(/not what is actually in effect/i)).toBeTruthy();
  });

  it('leaves the legacy field enabled when no multi-body config exists', () => {
    render(
      <CpdAccreditationSection
        eventId="e1"
        startTime="2026-09-01T00:00:00Z"
        bodies={bodies}
        currentBodyId="b1"
        currentHours={3}
        creditsIssued={0}
      />,
    );
    expect(screen.getByLabelText(/accrediting body/i)).not.toBeDisabled();
    expect(screen.getByLabelText(/cpd hours/i)).not.toBeDisabled();
  });
});

describe('CpdAccreditationSection — prior-approval advisory suppressed when locked', () => {
  const hkcp = { id: 'b1', full_name: 'HK College of Pathologists', short_name: 'HKCP', jurisdiction: 'HK', cycle_config: { prior_approval: { lead_time_days: 30, accepts_retrospective: false, applies_to: 'local', source: 'test' } } };

  // Found in the 2026-09-17 phase-completion review (user-lens): the banner
  // above already says this body binding is stale/"not what's actually in
  // effect", so a live "Apply to HKCP by DATE" directly under it contradicted
  // its own page — the deadline notice was never gated on `locked` at all.
  it('is suppressed when multiBodyConfigured locks the field', () => {
    render(
      <CpdAccreditationSection
        eventId="e1"
        startTime="2026-12-01T09:00:00Z"
        bodies={[hkcp]}
        currentBodyId="b1"
        currentHours={3}
        creditsIssued={0}
        multiBodyConfigured
      />,
    );
    expect(screen.queryByText(/prior-approval/i)).toBeNull();
  });

  it('is suppressed when issued credits freeze the field', () => {
    render(
      <CpdAccreditationSection
        eventId="e1"
        startTime="2026-12-01T09:00:00Z"
        bodies={[hkcp]}
        currentBodyId="b1"
        currentHours={3}
        creditsIssued={1}
      />,
    );
    expect(screen.queryByText(/prior-approval/i)).toBeNull();
  });

  // The deadline is startTime minus lead_time_days (2026-11-01 here), compared
  // with the real clock. A literal future date is a clock: unpinned, this test
  // flipped from "Apply to" to "has passed" at midnight 2026-11-02. Pin Date
  // on each side of the deadline.
  describe.each([
    ['before the deadline', '2026-10-15T00:00:00Z', /apply to hkcp by/i],
    ['after the deadline', '2026-11-15T00:00:00Z', /deadline for hkcp was.*has passed/i],
  ])('still shows while the field is live and editable, %s', (_label, now, text) => {
    beforeEach(() => {
      vi.useFakeTimers({ toFake: ['Date'] });
      vi.setSystemTime(new Date(now));
    });
    afterEach(() => vi.useRealTimers());

    it('renders the advisory', () => {
      render(
        <CpdAccreditationSection
          eventId="e1"
          startTime="2026-12-01T09:00:00Z"
          bodies={[hkcp]}
          currentBodyId="b1"
          currentHours={3}
          creditsIssued={0}
        />,
      );
      expect(screen.getByText(text)).toBeTruthy();
    });
  });
});

describe('durationPrefill — Decision 8, prefill not derivation', () => {
  it('rounds to the 0.5 step the input itself accepts', () => {
    expect(durationPrefill('2026-09-01T09:00:00Z', '2026-09-01T17:00:00Z')).toBe('8');
    // 7h40m -> 7.5, not 7.666…: an unrounded value fails the input's step
    // and reads as false precision on a credit-bearing number.
    expect(durationPrefill('2026-09-01T09:00:00Z', '2026-09-01T16:40:00Z')).toBe('7.5');
  });

  it('returns blank past 24h, because cpdActions validates max(24)', () => {
    // The ICI Summit case: prefilling a real duration here would hand the
    // organiser a value its own save rejects. Multi-day events get the wizard.
    expect(durationPrefill('2026-09-01T09:00:00Z', '2026-09-02T17:00:00Z')).toBe('');
    // Exactly 24h is still valid input, so it must NOT be blanked.
    expect(durationPrefill('2026-09-01T09:00:00Z', '2026-09-02T09:00:00Z')).toBe('24');
  });

  it('returns blank for missing, unparseable or non-positive durations', () => {
    expect(durationPrefill('2026-09-01T09:00:00Z', null)).toBe('');
    expect(durationPrefill('2026-09-01T09:00:00Z', undefined)).toBe('');
    expect(durationPrefill('2026-09-01T09:00:00Z', 'not-a-date')).toBe('');
    expect(durationPrefill('2026-09-01T09:00:00Z', '2026-09-01T09:00:00Z')).toBe('');
    expect(durationPrefill('2026-09-01T17:00:00Z', '2026-09-01T09:00:00Z')).toBe('');
  });
});

describe('CpdAccreditationSection — hours prefill guards', () => {
  it('prefills an unset field from the event duration', () => {
    render(
      <CpdAccreditationSection
        eventId="e1"
        startTime="2026-09-01T09:00:00Z"
        endTime="2026-09-01T17:00:00Z"
        bodies={bodies}
        currentBodyId={null}
        currentHours={null}
        creditsIssued={0}
      />,
    );
    expect(screen.getByLabelText(/cpd hours/i)).toHaveValue(8);
  });

  it('never overwrites a saved value with a recomputed one', () => {
    // Reopening the page must not silently rewrite a number the organiser
    // chose deliberately — 3 stays 3 even though the event runs 8h.
    render(
      <CpdAccreditationSection
        eventId="e1"
        startTime="2026-09-01T09:00:00Z"
        endTime="2026-09-01T17:00:00Z"
        bodies={bodies}
        currentBodyId="b1"
        currentHours={3}
        creditsIssued={0}
      />,
    );
    expect(screen.getByLabelText(/cpd hours/i)).toHaveValue(3);
  });

  it('leaves the field blank when a wizard config locks it', () => {
    // A plausible number in a disabled field would state an accreditation
    // value that is not real and that no save could establish (42501).
    render(
      <CpdAccreditationSection
        eventId="e1"
        startTime="2026-09-01T09:00:00Z"
        endTime="2026-09-01T17:00:00Z"
        bodies={bodies}
        currentBodyId={null}
        currentHours={null}
        creditsIssued={0}
        multiBodyConfigured
      />,
    );
    const field = screen.getByLabelText(/cpd hours/i);
    expect(field).toBeDisabled();
    expect(field).toHaveValue(null);
  });

  it('leaves the field blank when issued credits freeze it', () => {
    render(
      <CpdAccreditationSection
        eventId="e1"
        startTime="2026-09-01T09:00:00Z"
        endTime="2026-09-01T17:00:00Z"
        bodies={bodies}
        currentBodyId={null}
        currentHours={null}
        creditsIssued={1}
      />,
    );
    const field = screen.getByLabelText(/cpd hours/i);
    expect(field).toBeDisabled();
    expect(field).toHaveValue(null);
  });
});

// set_event_cpd_config admits only organiser_admin and eventar_staff. The card used to
// offer every role a live Save that ended in "Only the event owner can set its
// accreditation", even for the member who owned the event (user-lens 2026-10-09). It is
// now locked like the frozen and multi-body cases, with the reason stated up front.
describe('CpdAccreditationSection — a role that cannot set accreditation', () => {
  const props = {
    eventId: 'e1',
    startTime: '2026-09-01T00:00:00Z',
    endTime: '2026-09-01T03:00:00Z',
    bodies,
    currentBodyId: null,
    currentHours: null,
    creditsIssued: 0,
  };

  it('disables every control, says why, and does not prefill hours it could never save', () => {
    render(<CpdAccreditationSection {...props} canSetAccreditation={false} />);
    expect(screen.getByLabelText(/accrediting body/i)).toBeDisabled();
    expect(screen.getByLabelText(/cpd hours/i)).toBeDisabled();
    expect((screen.getByLabelText(/cpd hours/i) as HTMLInputElement).value).toBe('');
    expect(screen.getByRole('button', { name: /save/i })).toBeDisabled();
    expect(screen.getByText(/your role cannot set accreditation\. an organizer admin can add or change it from this page/i)).toBeTruthy();
    // UX-R6: each disabled control points at that sentence.
    for (const el of [screen.getByLabelText(/accrediting body/i), screen.getByLabelText(/cpd hours/i), screen.getByRole('button', { name: /save/i })]) {
      expect(el).toHaveAttribute('aria-describedby', 'cpd-role-why');
    }
  });

  // Option C (Ivan's pick, 2026-12-10): a cancelled event says so, even to an admin, and not "your role".
  it('a cancelled event locks every control and gives the cancelled reason, for any role', () => {
    for (const canSetAccreditation of [true, false]) {
      const { unmount } = render(<CpdAccreditationSection {...props} canSetAccreditation={canSetAccreditation} cancelled />);
      expect(screen.getByText('This event is cancelled, so its accreditation can no longer be changed.')).toBeTruthy();
      expect(screen.queryByText(/your role cannot set accreditation/i)).toBeNull();
      // Ivan's pick 2C, 2026-12-10: check-in is closed, so the "earn credit when they check in" line goes.
      expect(screen.queryByText(/earn credit automatically/i)).toBeNull();
      expect((screen.getByLabelText(/cpd hours/i) as HTMLInputElement).value).toBe('');
      for (const el of [screen.getByLabelText(/accrediting body/i), screen.getByLabelText(/cpd hours/i), screen.getByRole('button', { name: /save/i })]) {
        expect(el).toBeDisabled();
        expect(el).toHaveAttribute('aria-describedby', 'cpd-role-why');
      }
      unmount();
    }
  });

  // Ivan's pick 3B, 2026-12-10: a cancelled event shows no wizard, so the note pointing at it goes.
  it('a cancelled multi-body event shows the cancelled line, not the wizard note', () => {
    render(<CpdAccreditationSection {...props} multiBodyConfigured cancelled />);
    expect(screen.getByText('This event is cancelled, so its accreditation can no longer be changed.')).toBeTruthy();
    expect(screen.queryByText(/wizard below/i)).toBeNull();
    // Ivan's pick D, 2026-12-10: the locked fields would show the body and hours left from before the wizard,
    // which were never in effect, so they go; the read-only bodies list below the card is the record.
    expect(screen.queryByLabelText(/accrediting body/i)).toBeNull();
    expect(screen.queryByLabelText(/cpd hours/i)).toBeNull();
    expect(screen.queryByRole('button', { name: /save/i })).toBeNull();
  });

  it('is unchanged when the role may set it (default and explicit true)', () => {
    const { unmount } = render(<CpdAccreditationSection {...props} />);
    expect(screen.getByLabelText(/accrediting body/i)).toBeEnabled();
    expect(screen.queryByText(/your role cannot set accreditation/i)).toBeNull();
    unmount();
    render(<CpdAccreditationSection {...props} canSetAccreditation />);
    expect(screen.getByLabelText(/accrediting body/i)).toBeEnabled();
    expect(screen.getByRole('button', { name: /save/i })).toBeEnabled();
  });
});

// Edit page, option A (Ivan's pick, 2026-12-10): the card's button says what it saves, and on the draft edit page it is
// an outline button, so Save changes (the form) and Publish event (the side card) stay the only filled buttons.
describe('CpdAccreditationSection: the save button', () => {
  const base = { eventId: 'e1', startTime: '2026-09-01T00:00:00Z', bodies, currentBodyId: null, currentHours: null, creditsIssued: 0 };
  const filled = (b: HTMLElement) => /(^|\s)bg-primary(\s|$)/.test(b.className);

  it('is named "Save accreditation" and is filled by default', () => {
    render(<CpdAccreditationSection {...base} />);
    expect(filled(screen.getByRole('button', { name: 'Save accreditation' }))).toBe(true);
  });

  it('is an outline button when the page has its own primary save', () => {
    render(<CpdAccreditationSection {...base} secondarySave />);
    expect(filled(screen.getByRole('button', { name: 'Save accreditation' }))).toBe(false);
  });
});
