'use client';

import { Button } from '@/components/ui/button';
import { Icon } from '@/components/ui/Icon';

export default function PrintPosterButton() {
  return (
    <Button
      type="button"
      variant="outline"
      onClick={() => window.print()}
      className="gap-xs px-md py-sm text-base font-semibold"
    >
      <Icon name="print" className="text-[calc(1.125rem*var(--text-scale))]" />
      Print poster
    </Button>
  );
}
