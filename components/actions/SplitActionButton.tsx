'use client';

import { useState } from 'react';
import { Menu } from '@base-ui/react/menu';
import { Sheet } from '@/components/ui/Sheet';
import { useIsMobile } from '@/lib/useIsMobile';
import { Tip } from '@/components/ui/tooltip';
import { Icon } from '@/components/ui/Icon';

/**
 * DISPUTED SHAPE — flagged for Ivan, not silently resolved.
 *
 * The source pattern is a joined rectangle (primary action + adjoined caret,
 * sharing one border). The repo's locked shape rule (2026-08-08,
 * components/ui/button.tsx) is "ACTIONS are full-pill" — <Button> cannot
 * render a joined-rectangle pair without breaking that rule. Kept as raw
 * buttons in the source shape rather than forcing either a pill reinterpretation
 * (loses the joined "one control" reading) or silently exempting this file from
 * the shape rule. No live route currently needs a split action, so nothing
 * downstream depends on the resolution yet.
 */

export type SplitAction = { id: string; label: string; disabled?: boolean };

export function SplitActionButton({
  primaryLabel,
  actions,
  onAction,
}: {
  primaryLabel: string;
  actions: readonly SplitAction[];
  onAction: (id: string) => void;
}) {
  const [open, setOpen] = useState(false);
  const mobile = useIsMobile();

  const itemClass =
    'min-h-11 w-full rounded-md px-md text-left text-on-surface hover:bg-surface-container outline-none focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-solid focus-visible:outline-ring disabled:text-disabled-ink';
  const caretClass =
    'grid min-h-11 min-w-11 place-items-center rounded-r-lg border-l border-on-primary bg-primary text-on-primary focus:z-10 outline-none focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-solid focus-visible:outline-ring';

  return (
    <div className="relative inline-flex">
      {/* ui-primitive-allow: joined split-button shape, see file header — disputed against the pill shape rule */}
      <button
        type="button"
        onClick={() => onAction('primary')}
        className="min-h-11 rounded-l-lg bg-primary px-lg text-on-primary focus:z-10 outline-none focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-solid focus-visible:outline-ring"
      >
        {primaryLabel}
      </button>
      {mobile ? (
        <>
          {/* ui-primitive-allow: joined split-button shape, see file header */}
          <Tip label="More actions">
            <button
              type="button"
              aria-label="More actions"
              aria-haspopup="dialog"
              aria-expanded={open}
              onClick={() => setOpen(!open)}
              className={caretClass}
            >
              <Icon name="expand_more" />
            </button>
          </Tip>
          {/* Phones: a bottom Sheet (out of scope for A9; unchanged). */}
          <Sheet open={open} onOpenChange={setOpen} title="More actions">
            <div role="menu">
              {actions.map((action) => (
                // ui-primitive-allow: menu item inside an open sheet, not a standalone action
                <button
                  key={action.id}
                  type="button"
                  role="menuitem"
                  disabled={action.disabled}
                  onClick={() => {
                    onAction(action.id);
                    setOpen(false);
                  }}
                  className={itemClass}
                >
                  {action.label}
                </button>
              ))}
            </div>
          </Sheet>
        </>
      ) : (
        // Desktop: base-ui Menu (A9, Ivan's pick A, 2026-12-07). Escape, outside press, arrow keys and focus return
        // come from the library; the old popup closed only when the caret was clicked again.
        <Menu.Root>
          <Tip label="More actions">
            {/* ui-primitive-allow: joined split-button shape, see file header */}
            <Menu.Trigger aria-label="More actions" className={caretClass}>
              <Icon name="expand_more" />
            </Menu.Trigger>
          </Tip>
          <Menu.Portal>
            <Menu.Positioner align="end" sideOffset={4} className="z-30">
              <Menu.Popup
                aria-label="More actions"
                className="min-w-52 origin-top-right animate-overlay-in rounded-control border border-outline-variant bg-popover p-xs shadow-lg outline-none"
              >
                {actions.map((action) => (
                  <Menu.Item
                    key={action.id}
                    disabled={action.disabled}
                    onClick={() => onAction(action.id)}
                    className={`${itemClass} flex cursor-default items-center data-[highlighted]:bg-surface-container data-[disabled]:text-disabled-ink`}
                  >
                    {action.label}
                  </Menu.Item>
                ))}
              </Menu.Popup>
            </Menu.Positioner>
          </Menu.Portal>
        </Menu.Root>
      )}
    </div>
  );
}
