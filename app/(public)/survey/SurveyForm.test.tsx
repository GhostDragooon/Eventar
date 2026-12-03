/** @vitest-environment jsdom */
import { vi } from 'vitest';

// The Server Action import pulls in 'server-only' — forbidden in jsdom builds.
// These tests are about the form's rendering + payload shape, not the action.
const { mockSubmitSurvey } = vi.hoisted(() => ({
  mockSubmitSurvey: vi.fn(async () => ({ ok: true as const })),
}));
vi.mock('./actions', () => ({ submitSurvey: mockSubmitSurvey }));

import { afterEach, beforeEach, describe, expect, it } from 'vitest';
import { cleanup, fireEvent, render, waitFor } from '@testing-library/react';
import SurveyForm from './SurveyForm';

// Vitest doesn't auto-import RTL's cleanup (project config has `globals` off);
// without this, renders accumulate in jsdom across tests.
afterEach(cleanup);

const blockId = '22222222-3333-4444-8555-666666666666';

const baseProps = {
  code: 'WK-ABCDEF',
  eventTitle: 'Oncology Summit',
  eventStartTime: '2026-06-15T09:00:00Z',
  eventTimezone: 'Europe/Vilnius',
  eventVenueName: 'Office HQ',
  firstName: 'Ivan',
  sessionOptions: [
    { value: blockId, label: 'Biomarkers in Practice · Dr. Lee' },
    { value: '33333333-4444-4555-8666-777777777777', label: 'Opening Keynote' },
  ],
};

beforeEach(() => {
  mockSubmitSurvey.mockClear();
});

describe('SurveyForm — Q2 session single-select (G1)', () => {
  it('renders the schedule options plus the General fallback, and no textarea', () => {
    const { getByLabelText, queryByRole, container } = render(<SurveyForm {...baseProps} />);

    expect(getByLabelText('Biomarkers in Practice · Dr. Lee')).toBeInTheDocument();
    expect(getByLabelText('Opening Keynote')).toBeInTheDocument();
    expect(getByLabelText('General sessions / overall')).toBeInTheDocument();
    expect(queryByRole('textbox')).toBeNull();
    expect(container.querySelector('textarea')).toBeNull();
  });

  it('renders only the General fallback when the event has no schedule', () => {
    const { container } = render(<SurveyForm {...baseProps} sessionOptions={[]} />);

    const q2Radios = container.querySelectorAll('input[name="valuable_session"]');
    expect(q2Radios).toHaveLength(1);
    expect((q2Radios[0] as HTMLInputElement).value).toBe('general');
  });

  it('submits the selected block uuid as valuable_session', async () => {
    const { getByLabelText, getByRole } = render(<SurveyForm {...baseProps} />);

    fireEvent.click(getByLabelText('Biomarkers in Practice · Dr. Lee'));
    fireEvent.click(getByRole('button', { name: 'Submit' }));

    await waitFor(() => expect(mockSubmitSurvey).toHaveBeenCalledTimes(1));
    expect(mockSubmitSurvey).toHaveBeenCalledWith(
      'WK-ABCDEF',
      expect.objectContaining({ valuable_session: blockId }),
    );
  });

  it("submits 'general' when the fallback is selected", async () => {
    const { getByLabelText, getByRole } = render(<SurveyForm {...baseProps} />);

    fireEvent.click(getByLabelText('General sessions / overall'));
    fireEvent.click(getByRole('button', { name: 'Submit' }));

    await waitFor(() => expect(mockSubmitSurvey).toHaveBeenCalledTimes(1));
    expect(mockSubmitSurvey).toHaveBeenCalledWith(
      'WK-ABCDEF',
      expect.objectContaining({ valuable_session: 'general' }),
    );
  });

  it('omits valuable_session when nothing is selected', async () => {
    const { getByRole } = render(<SurveyForm {...baseProps} />);

    fireEvent.click(getByRole('button', { name: 'Submit' }));

    await waitFor(() => expect(mockSubmitSurvey).toHaveBeenCalledTimes(1));
    expect(mockSubmitSurvey).toHaveBeenCalledWith(
      'WK-ABCDEF',
      expect.objectContaining({ valuable_session: undefined }),
    );
  });
});

describe('SurveyForm — intro line (Design Session Log §SV, supersedes patterns §12)', () => {
  it('greets personally ("Thanks for joining, {name}") with the five-questions / ~2-minutes promise', () => {
    const { getByText } = render(<SurveyForm {...baseProps} />);

    expect(
      getByText('Thanks for joining, Ivan. Five questions, about 2 minutes.'),
    ).toBeInTheDocument();
  });
});

describe('SurveyForm — F.3 restyle (hints + footer)', () => {
  it('shows pick-one tags on Q1–Q4 and a pick-any tag on Q5', () => {
    const { getAllByText } = render(<SurveyForm {...baseProps} />);
    expect(getAllByText('Pick one')).toHaveLength(4);
    expect(getAllByText('Pick any')).toHaveLength(1);
  });

  it('selected pills use the green instructional treatment, not solid dark', () => {
    const { getByText } = render(<SurveyForm {...baseProps} />);
    const label = getByText('Scientific Presentations').closest('label')!;
    fireEvent.click(label);
    expect(label.className).toContain('border-[color:var(--success)]');
    expect(label.className).not.toContain('bg-primary ');
  });
});
