/** @vitest-environment jsdom */
import { vi } from 'vitest';

vi.mock('./exportEvidenceActions', () => ({ exportEventEvidence: vi.fn() }));
vi.mock('./exportCollegeActions', () => ({ exportCollegePackage: vi.fn() }));
vi.mock('./exportAttendanceActions', () => ({ exportAttendanceEvidence: vi.fn() }));

import { afterEach, describe, expect, it } from 'vitest';
import { cleanup, render, screen } from '@testing-library/react';
import { AttendanceExportButton } from './AttendanceExportButton';
import { CollegeExportButton } from './CollegeExportButton';
import { EvidenceExportButton } from './EvidenceExportButton';

afterEach(cleanup);

// Ivan 2026-11-27, pick 4B: short labels, so the buttons fit a 320px phone.
describe('event export buttons', () => {
  it('say the page\u2019s reason when disabled, in place of the default', () => {
    render(
      <>
        <EvidenceExportButton eventId="e" disabled disabledReason="No attendance was recorded." />
        <CollegeExportButton eventId="e" disabled disabledReason="No attendance was recorded." />
        <AttendanceExportButton eventId="e" disabled disabledReason="No attendance was recorded." />
      </>,
    );
    expect(screen.getAllByText('No attendance was recorded.')).toHaveLength(3);
    expect(screen.queryByText(/Available once/)).toBeNull();
  });

  it('name the file they download, without the word Export', () => {
    render(
      <>
        <EvidenceExportButton eventId="e" />
        <CollegeExportButton eventId="e" />
        <AttendanceExportButton eventId="e" />
      </>,
    );
    // The leading "download" is the icon's ligature text, hidden from assistive technology.
    expect(screen.getAllByRole('button').map((b) => b.textContent?.replace(/^download/, ''))).toEqual([
      'Evidence (JSON + CSV)',
      'College package (CSV)',
      'Attendance (CSV)',
    ]);
  });
});
