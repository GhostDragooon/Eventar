/** @vitest-environment jsdom */
import { afterEach, describe, expect, it, vi } from 'vitest';
import { cleanup, fireEvent, render, screen } from '@testing-library/react';
import { ExportAnalyticsCsv } from './ExportAnalyticsCsv';

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});

describe('ExportAnalyticsCsv', () => {
  // Survey answers are typed by anonymous attendees and opened in Excel by organisers.
  it('keeps a cell that starts like a formula as text', async () => {
    let blob: Blob | undefined;
    URL.createObjectURL = vi.fn((b: Blob) => { blob = b; return 'blob:x'; }) as typeof URL.createObjectURL;
    URL.revokeObjectURL = vi.fn();
    vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(() => {});
    render(
      <ExportAnalyticsCsv
        eventTitle="ZZ"
        funnel={{ registered: 1, attended: 1, responded: 1 }}
        questions={[{ id: 'q1', prompt: 'Why?', distribution: [{ slug: 'x', label: '=HYPERLINK("http://x")', count: 1, pct: 100 }] }]}
      />,
    );
    fireEvent.click(screen.getByRole('button'));
    expect(await blob!.text()).toContain(`"'=HYPERLINK(""http://x"")"`);
  });
});
