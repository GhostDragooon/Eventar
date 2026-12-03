import { Icon } from '@/components/ui/Icon';
export function EmptyState({
  icon = 'inbox',
  title,
  description,
  action,
  headingLevel = 'h2',
}: {
  icon?: string;
  title: string;
  description: string;
  action?: React.ReactNode;
  /** A page that has no other heading uses h1; inside a page it stays h2. */
  headingLevel?: 'h1' | 'h2';
}) {
  const Heading = headingLevel;
  return (
    <section className="rounded-card border border-dashed border-outline bg-surface-container-low p-xl text-center">
      <Icon name={icon} className="text-[40px] text-on-surface-variant" />
      <Heading className="mt-md font-title-lg text-title-lg text-on-surface">{title}</Heading>
      <p className="mt-xs font-body-md text-body-md text-on-surface-variant">{description}</p>
      {action && <div className="mt-md flex justify-center">{action}</div>}
    </section>
  );
}
