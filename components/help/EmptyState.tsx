import { Icon } from '@/components/ui/Icon';
export function EmptyState({
  icon = 'inbox',
  title,
  description,
  action,
}: {
  icon?: string;
  title: string;
  description: string;
  action?: React.ReactNode;
}) {
  return (
    <section className="rounded-card border border-dashed border-outline bg-surface-container-low p-xl text-center">
      <Icon name={icon} className="text-[40px] text-on-surface-variant" />
      <h2 className="mt-md font-title-lg text-title-lg text-on-surface">{title}</h2>
      <p className="mt-xs font-body-md text-body-md text-on-surface-variant">{description}</p>
      {action && <div className="mt-md flex justify-center">{action}</div>}
    </section>
  );
}
