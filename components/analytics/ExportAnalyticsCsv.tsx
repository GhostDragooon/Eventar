'use client';

import type { Distribution } from '@/lib/analytics/countBySlug';
import { Button } from '@/components/ui/button';
import { csvEscape } from '@/lib/csv';
import { Icon } from '@/components/ui/Icon';

// One-click CSV export of the post-event review: funnel counts + every
// question's distribution. Client-side blob — the numbers are already on the
// page; no extra round-trip.
export function ExportAnalyticsCsv({
  eventTitle,
  funnel,
  questions,
}: {
  eventTitle: string;
  funnel: { registered: number; attended: number; responded: number };
  questions: { id: string; prompt: string; distribution: Distribution[] }[];
}) {
  function download() {
    const lines: string[] = [];
    lines.push(['Section', 'Item', 'Count', 'Percent'].join(','));
    lines.push(['Funnel', 'Registered', String(funnel.registered), ''].join(','));
    lines.push(['Funnel', 'Attended', String(funnel.attended), ''].join(','));
    lines.push(['Funnel', 'Responded', String(funnel.responded), ''].join(','));
    for (const q of questions) {
      for (const d of q.distribution) {
        lines.push([csvEscape(`${q.id} ${q.prompt}`), csvEscape(d.label), String(d.count), `${d.pct}%`].join(','));
      }
    }
    const blob = new Blob([lines.join('\n')], { type: 'text/csv' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `eventar-analytics-${eventTitle.toLowerCase().replace(/[^a-z0-9]+/g, '-').slice(0, 60)}.csv`;
    a.click();
    URL.revokeObjectURL(url);
  }

  return (
    <Button
      type="button"
      onClick={download}
      className="gap-xs font-label-md text-label-md py-sm px-lg shrink-0"
    >
      <Icon name="download" className="text-[calc(1.125rem*var(--text-scale))]" />
      Export CSV
    </Button>
  );
}
