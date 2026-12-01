/** @vitest-environment jsdom */
import { vi } from 'vitest';

vi.mock('./emailActions', () => ({ sendReminderForEvent: vi.fn(), sendSurveyInviteForEvent: vi.fn() }));

import { afterEach, describe, expect, it } from 'vitest';
import { cleanup, render, screen } from '@testing-library/react';
import { EmailSendControls } from './EmailSendControls';

afterEach(cleanup);

// Review pick 3A, 2026-11-30: the survey goes to checked-in people, so with none there is nothing to send.
describe('EmailSendControls — the survey button', () => {
  const controls = (attendedCount: number) =>
    render(<EmailSendControls eventId="e" showReminder={false} showSurvey registeredCount={2} attendedCount={attendedCount} />);
  const button = () => screen.getByRole('button', { name: /send survey invites/i });

  it('is off with the reason when no one checked in', () => {
    controls(0);
    expect(button()).toBeDisabled();
    expect(button()).toHaveAccessibleDescription('No one checked in, so there is no survey to send.');
  });

  it('is on, with no reason line, when someone checked in', () => {
    controls(1);
    expect(button()).toBeEnabled();
    expect(screen.queryByText(/No one checked in/)).toBeNull();
  });
});
