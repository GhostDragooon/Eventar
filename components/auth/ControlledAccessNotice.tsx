import { Icon } from '@/components/ui/Icon';
export function ControlledAccessNotice({ contactLabel = 'Contact an administrator' }: { contactLabel?: string }) {
  return (
    <section className="rounded-control border border-outline-variant bg-surface-container p-md">
      <div className="flex items-start gap-sm">
        <Icon name="lock" className="text-primary-ink" />
        <div className="space-y-xs">
          <h2 className="font-title-lg text-title-lg text-on-surface">Organiser access only</h2>
          <p className="font-body-md text-body-md text-on-surface-variant">
            Access is limited to authorised organiser records. Logging in does not grant a new role or change an existing permission.
          </p>
          <p className="font-label-md text-label-md text-primary-ink">{contactLabel}</p>
        </div>
      </div>
    </section>
  );
}
