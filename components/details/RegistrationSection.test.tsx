/** @vitest-environment jsdom */
import { vi } from 'vitest';

// RegistrationCloseEditor is a Client Component whose Server Action import
// pulls in 'server-only' — forbidden in browser/jsdom builds. Stub it out:
// these tests are about RegistrationSection's own rendering, not the editor.
vi.mock('./RegistrationCloseEditor', () => ({
  RegistrationCloseEditor: () => null,
}));

import { afterEach, describe, expect, it } from 'vitest';
import { cleanup, render, screen } from '@testing-library/react';
import { RegistrationSection } from './RegistrationSection';

// Vitest doesn't auto-import RTL's cleanup (project config has `globals` off);
// without this, it.each iterations accumulate in jsdom and getByText finds
// duplicates across cases that share the same copy.
afterEach(cleanup);

const baseProps = {
  eventId: 'e1',
  registered: 0,
  maxAttendees: null,
  registrationCloseAt: null,
  registeredAt: [],
  nowMs: Date.parse('2026-06-01T00:00:00Z'),
  confirmationsSent: 0,
};

describe('RegistrationSection — "Last sign-up" empty copy (open window only)', () => {
  it.each(['registering', 'upcoming'] as const)(
    'shows forward-looking "Awaiting first registration" on %s lifecycle',
    (lifecycle) => {
      const { getByText } = render(<RegistrationSection {...baseProps} lifecycle={lifecycle} />);
      expect(getByText('Awaiting first registration')).toBeInTheDocument();
    },
  );

  it('shows the actual relative time when there IS a sign-up', () => {
    const nowMs = Date.parse('2026-06-01T12:00:00Z');
    const oneHourAgo = new Date(nowMs - 3_600_000).toISOString();
    const { getByText } = render(
      <RegistrationSection
        {...baseProps}
        nowMs={nowMs}
        registered={1}
        registeredAt={[oneHourAgo]}
        lifecycle="registering"
      />,
    );
    expect(getByText('1h ago')).toBeInTheDocument();
  });
});

describe('RegistrationSection — G6 confirmations "sent" wording', () => {
  it('renders the confirmation count with the word "sent" (NOT "delivered")', () => {
    const { getByText, queryByText } = render(
      <RegistrationSection {...baseProps} lifecycle="registering" confirmationsSent={58} />,
    );
    expect(getByText('58 sent')).toBeInTheDocument();
    expect(getByText('Confirmations')).toBeInTheDocument();
    // The G6 wording rule: "delivered" must never appear anywhere on this card.
    expect(queryByText(/delivered/i)).toBeNull();
  });

  it('omits the Confirmations stat on the drafted lifecycle (publish copy only)', () => {
    const { queryByText, getByText, getByRole } = render(
      <RegistrationSection {...baseProps} lifecycle="drafted" confirmationsSent={5} />,
    );
    expect(getByText('Publish this event to open registration.')).toBeInTheDocument();
    expect(getByRole('link', { name: 'Edit event' })).toHaveAttribute('href', expect.stringMatching(/^\/events\/.+\/edit$/));
    expect(queryByText('Confirmations')).toBeNull();
    expect(queryByText('5 sent')).toBeNull();
  });
});

describe('RegistrationSection — one-line stub after the door opens', () => {
  it.each(['live', 'completed', 'cancelled'] as const)(
    'collapses to "closed · N final · M confirmed" on %s lifecycle',
    (lifecycle) => {
      const { getByText, queryByText } = render(
        <RegistrationSection
          {...baseProps}
          lifecycle={lifecycle}
          registered={48}
          confirmationsSent={48}
        />,
      );
      expect(getByText(/closed/)).toBeInTheDocument();
      expect(getByText('48 final · 48 confirmed')).toBeInTheDocument();
      // Full-card stats disappear in the stub.
      expect(queryByText('Last sign-up')).toBeNull();
      expect(queryByText('Confirmations')).toBeNull();
    },
  );

  it('keeps the full card while registering (numbered chip + open meta)', () => {
    const { getByText } = render(
      <RegistrationSection {...baseProps} lifecycle="registering" registered={3} />,
    );
    expect(getByText('01')).toBeInTheDocument();
    expect(getByText(/open/)).toBeInTheDocument();
    expect(getByText('Last sign-up')).toBeInTheDocument();
  });

  it('hides the Edit event link on a draft when this account may not change the event', () => {
    const { rerender } = render(<RegistrationSection {...baseProps} lifecycle="drafted" />);
    expect(screen.getByRole('link', { name: 'Edit event' })).toBeInTheDocument();
    rerender(<RegistrationSection {...baseProps} lifecycle="drafted" canEdit={false} />);
    expect(screen.queryByRole('link', { name: 'Edit event' })).toBeNull();
  });
});

// A16 (Ivan's pick A, 2026-12-06): the capacity bar is a native progress element with a name.
describe('RegistrationSection — capacity bar', () => {
  it('names the bar "Registered capacity" and carries the percentage', () => {
    render(<RegistrationSection {...baseProps} registered={3} maxAttendees={8} lifecycle="registering" />);
    const bar = screen.getByRole('progressbar', { name: 'Registered capacity' });
    expect(bar.tagName).toBe('PROGRESS');
    expect((bar as HTMLProgressElement).value).toBe(38);
    expect((bar as HTMLProgressElement).max).toBe(100);
  });
});
