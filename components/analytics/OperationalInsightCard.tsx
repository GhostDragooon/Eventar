import { operationalInsightText, type NarrativeMetrics } from '@/lib/analytics/narrative';
import { Icon } from '@/components/ui/Icon';

export function OperationalInsightCard({ metrics }: { metrics: NarrativeMetrics }) {
  return (
    <div className="mt-lg p-lg bg-surface-container rounded-card border border-outline-variant flex items-start gap-md">
      <Icon name="info" className="text-primary-ink" />
      <div>
        <h3 className="font-title-lg text-on-surface mb-xs">Operational Insight</h3>
        <p className="text-body-md text-on-surface-variant">{operationalInsightText(metrics)}</p>
      </div>
    </div>
  );
}
