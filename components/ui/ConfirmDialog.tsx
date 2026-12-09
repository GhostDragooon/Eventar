'use client';

import { useRef, useState } from 'react';
import { Dialog } from '@base-ui/react/dialog';
import { Button } from '@/components/ui/button';
import { cn } from '@/lib/utils';

// Designed confirmation dialog — replaces window.confirm() everywhere.
// Built on base-ui Dialog (A1, Ivan's pick B, 2026-12-07): the focus trap, inert page, scroll lock, Escape and
// focus return come from the library, the same primitive Sheet and the Account menu use. Focus starts on the
// primary action, backdrop click cancels, danger variant for destructive verbs.
export function ConfirmDialog({
  open,
  title,
  body,
  confirmLabel,
  cancelLabel = 'Cancel',
  backdropCancels = true,
  tone = 'primary',
  pending = false,
  confirmDisabled = false,
  onConfirm,
  onCancel,
}: {
  open: boolean;
  title: string;
  body: string;
  confirmLabel: string;
  cancelLabel?: string;
  backdropCancels?: boolean;
  tone?: 'primary' | 'danger';
  pending?: boolean;
  /** The confirm cannot go ahead (the body says why); focus starts on the cancel button instead. */
  confirmDisabled?: boolean;
  onConfirm: () => void;
  onCancel: () => void;
}) {
  const confirmRef = useRef<HTMLButtonElement>(null);
  const cancelRef = useRef<HTMLButtonElement>(null);
  // base-ui keeps the popup mounted for its 200 ms close fade, and callers clear their props on close. Paint the
  // content last shown while open, so the fading dialog does not go blank (review of 52d425c, Ivan's pick A).
  const live = { title, body, confirmLabel, cancelLabel, tone };
  const [kept, setKept] = useState(live);
  if (open && (Object.keys(live) as (keyof typeof live)[]).some((k) => kept[k] !== live[k])) setKept(live);
  const shown = open ? live : kept;

  return (
    <Dialog.Root
      open={open}
      onOpenChange={(next) => {
        if (!next) onCancel();
      }}
      disablePointerDismissal={!backdropCancels}
    >
      <Dialog.Portal>
        {/* Scrim: not a named button (a second "Cancel" in the a11y tree reads as a duplicate); keyboard users have
            Escape and the real Cancel. */}
        <Dialog.Backdrop
          data-scrim
          className="fixed inset-0 z-50 bg-on-surface/60 transition-opacity duration-200 data-[starting-style]:opacity-0 data-[ending-style]:opacity-0 motion-reduce:transition-none"
        />
        <Dialog.Viewport className="fixed inset-0 z-50 grid place-items-center overflow-y-auto overscroll-contain p-md">
          <Dialog.Popup
            // Focus on open only: a caller that re-renders while open (a ticking countdown label) must not pull
            // focus back off the button the user is on.
            initialFocus={confirmDisabled || tone === 'danger' ? cancelRef : confirmRef}
            className="relative w-full max-w-[26.25rem] origin-center rounded-card border border-outline-variant bg-popover p-lg shadow-xl transition-[opacity,scale] duration-200 data-[starting-style]:scale-95 data-[starting-style]:opacity-0 data-[ending-style]:scale-95 data-[ending-style]:opacity-0 motion-reduce:transition-none"
          >
            <Dialog.Title className="mb-xs text-title-lg font-semibold tracking-[-0.01em] text-on-surface">
              {shown.title}
            </Dialog.Title>
            <Dialog.Description className="mb-lg font-body-md text-body-md text-on-surface-variant">
              {shown.body}
            </Dialog.Description>
            <div className="flex justify-end gap-sm">
              <Button ref={cancelRef} type="button" variant="outline" onClick={onCancel} disabled={pending} className="px-lg">
                {shown.cancelLabel}
              </Button>
              <Button
                ref={confirmRef}
                type="button"
                onClick={onConfirm}
                disabled={confirmDisabled}
                pending={pending}
                className={cn('px-lg', shown.tone === 'danger' && 'bg-error text-on-error hover:bg-error/90')}
              >
                {shown.confirmLabel}
              </Button>
            </div>
          </Dialog.Popup>
        </Dialog.Viewport>
      </Dialog.Portal>
    </Dialog.Root>
  );
}
