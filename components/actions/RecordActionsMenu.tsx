'use client';

import { useState } from 'react';
import { Menu } from '@base-ui/react/menu';
import { Button } from '@/components/ui/button';
import { Sheet } from '@/components/ui/Sheet';
import { useIsMobile } from '@/lib/useIsMobile';
import { Icon } from '@/components/ui/Icon';

export type RecordAction = {
  id: string;
  label: string;
  description: string;
  icon: string;
  destructive?: boolean;
  disabled?: boolean;
};

export function RecordActionsMenu({
  actions,
  onAction,
}: {
  actions: readonly RecordAction[];
  onAction: (id: string) => void;
}) {
  const [open, setOpen] = useState(false);
  const mobile = useIsMobile();

  const row = (action: RecordAction) => (
    <>
      <Icon name={action.icon} />
      <span>
        <strong className="block">{action.label}</strong>
        <small className={action.destructive ? 'text-on-error-container' : 'text-on-surface-variant'}>
          {action.description}
        </small>
      </span>
    </>
  );
  const rowClass = (action: RecordAction) =>
    `flex min-h-14 w-full items-start gap-sm rounded-md p-sm text-left hover:bg-surface-container outline-none focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-solid focus-visible:outline-ring disabled:text-disabled-ink ${
      action.destructive ? 'text-error' : 'text-on-surface'
    }`;

  // Phones: a bottom Sheet (out of scope for A9; unchanged).
  if (mobile) {
    return (
      <div className="relative">
        <Button
          type="button"
          variant="ghost"
          size="icon"
          className="size-11"
          aria-label="Record actions"
          aria-haspopup="dialog"
          aria-expanded={open}
          onClick={() => setOpen(!open)}
        >
          <Icon name="more_vert" />
        </Button>
        <Sheet open={open} onOpenChange={setOpen} title="Record actions">
          <div role="menu">
            {actions.map((action) => (
              <button
                // ui-primitive-allow: menu item inside an open RecordActionsMenu
                // sheet, not a standalone action — same convention as
                // WorkspaceSwitcher's listbox options.
                key={action.id}
                type="button"
                role="menuitem"
                disabled={action.disabled}
                onClick={() => {
                  onAction(action.id);
                  setOpen(false);
                }}
                className={rowClass(action)}
              >
                {row(action)}
              </button>
            ))}
          </div>
        </Sheet>
      </div>
    );
  }

  // Desktop: base-ui Menu (A9, Ivan's pick A, 2026-12-07). Escape, outside press, arrow keys and focus return come
  // from the library; the old popup closed only when the trigger was clicked again.
  return (
    <Menu.Root>
      <Menu.Trigger
        render={<Button type="button" variant="ghost" size="icon" className="size-11" aria-label="Record actions" />}
      >
        <Icon name="more_vert" />
      </Menu.Trigger>
      <Menu.Portal>
        <Menu.Positioner align="end" sideOffset={4} className="z-30">
          <Menu.Popup
            aria-label="Record actions"
            className="w-72 origin-top-right animate-overlay-in rounded-control border border-outline-variant bg-popover p-xs shadow-lg outline-none"
          >
            {actions.map((action) => (
              <Menu.Item
                key={action.id}
                disabled={action.disabled}
                onClick={() => onAction(action.id)}
                className={`${rowClass(action)} cursor-default data-[highlighted]:bg-surface-container data-[disabled]:text-disabled-ink`}
              >
                {row(action)}
              </Menu.Item>
            ))}
          </Menu.Popup>
        </Menu.Positioner>
      </Menu.Portal>
    </Menu.Root>
  );
}
