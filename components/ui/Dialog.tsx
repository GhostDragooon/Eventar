'use client';

import { useRef, type ReactNode } from 'react';
import { Dialog as BaseDialog } from '@base-ui/react/dialog';
import { cn } from '@/lib/utils';
import { Icon } from '@/components/ui/Icon';

/**
 * General content dialog.
 *
 * ConfirmDialog is deliberately NOT this: it is a locked confirm/cancel pair
 * with its own copy contract. This is for dialogs that carry arbitrary content
 * (a form, a scanner, a detail view) and need a title, an optional description
 * and a close affordance.
 *
 * Built on base-ui Dialog (A2, Ivan's pick B, 2026-12-07), like ConfirmDialog
 * and Sheet: the focus trap, inert page, scroll lock, Escape and focus return
 * come from the library.
 *   - the scrim is never a named button (a second "Close" in the a11y tree
 *     reads as a duplicate);
 *   - focus moves to the first field, else the close button;
 *   - the open transition is dropped under prefers-reduced-motion.
 */
export function Dialog({
  open,
  onOpenChange,
  title,
  description,
  children,
  footer,
  labelledById,
  describedById,
  className,
  icon,
  iconTone = 'primary',
}: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  title: string;
  description?: ReactNode;
  children?: ReactNode;
  footer?: ReactNode;
  /** Override the generated id when a caller needs to reference the title. */
  labelledById?: string;
  /** id of the element holding the content a screen reader should hear with the title. */
  describedById?: string;
  className?: string;
  /** material-symbols-outlined glyph name shown left of the title. */
  icon?: string;
  iconTone?: 'primary' | 'error';
}) {
  const panelRef = useRef<HTMLDivElement>(null);
  const closeRef = useRef<HTMLButtonElement>(null);

  return (
    <BaseDialog.Root open={open} onOpenChange={(next) => onOpenChange(next)}>
      <BaseDialog.Portal>
        <BaseDialog.Backdrop
          data-scrim
          className="fixed inset-0 z-50 bg-on-surface/60 transition-opacity duration-250 data-[starting-style]:opacity-0 data-[ending-style]:opacity-0 motion-reduce:transition-none"
        />
        <BaseDialog.Viewport className="fixed inset-0 z-50 grid place-items-center overscroll-contain p-md">
          <BaseDialog.Popup
            ref={panelRef}
            aria-describedby={describedById}
            // Prefer the first field over the close button: for a form dialog the operator's next action is
            // typing, not dismissing.
            initialFocus={() =>
              panelRef.current?.querySelector<HTMLElement>('input:not([disabled]), textarea:not([disabled])') ??
              closeRef.current ??
              true
            }
            className={cn(
              'relative max-h-[calc(100dvh-2rem)] w-full max-w-md overflow-auto rounded-card border border-outline-variant bg-popover p-lg shadow-xl',
              'transition-[opacity,scale] duration-250 ease-[cubic-bezier(0.32,0.72,0,1)] data-[starting-style]:scale-[0.97] data-[starting-style]:opacity-0 data-[ending-style]:opacity-0 motion-reduce:transition-none',
              className,
            )}
          >
            <button
              ref={closeRef}
              type="button"
              onClick={() => onOpenChange(false)}
              aria-label={`Close ${title}`}
              className="absolute right-md top-md grid size-11 place-items-center rounded-full text-on-surface-variant hover:bg-surface-container-high outline-none focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-solid focus-visible:outline-ring"
            >
              <Icon name="close" />
            </button>

            <div className="flex items-start gap-md pr-11">
              {icon && (
                <span
                  aria-hidden
                  className={cn(
                    'grid size-11 shrink-0 place-items-center rounded-full',
                    iconTone === 'error'
                      ? 'bg-error-container text-on-error-container'
                      : 'bg-primary-container text-on-primary-container',
                  )}
                >
                  <Icon name={icon} className="text-[calc(1.5rem*var(--text-scale))]" />
                </span>
              )}
              <div className="min-w-0 flex-1">
                <BaseDialog.Title id={labelledById} className="font-headline-sm text-headline-sm text-on-surface">
                  {title}
                </BaseDialog.Title>
                {description && (
                  <div className="mt-xs font-body-md text-body-md text-on-surface-variant">{description}</div>
                )}
              </div>
            </div>

            {children && <div className="mt-lg">{children}</div>}
            {footer && <div className="mt-lg flex justify-end gap-sm">{footer}</div>}
          </BaseDialog.Popup>
        </BaseDialog.Viewport>
      </BaseDialog.Portal>
    </BaseDialog.Root>
  );
}
