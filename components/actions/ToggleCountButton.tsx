'use client';

import { Button } from '@/components/ui/button';
import { cn } from '@/lib/utils';
import { Icon } from '@/components/ui/Icon';

export function ToggleCountButton({
  label,
  pressed,
  count,
  onChange,
}: {
  label: string;
  pressed: boolean;
  count: number;
  onChange: (pressed: boolean) => void;
}) {
  return (
    <Button
      type="button"
      variant={pressed ? 'default' : 'outline'}
      aria-pressed={pressed}
      onClick={() => onChange(!pressed)}
      className="gap-xs px-md"
    >
      <Icon name="bookmark" className={cn(pressed && 'fill-current')} />
      {label} <span className="ml-xs">{count}</span>
    </Button>
  );
}
