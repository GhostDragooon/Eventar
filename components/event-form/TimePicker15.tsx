'use client';

import { useEffect, useId, useRef, useState } from 'react';
import { Sheet } from '@/components/ui/Sheet';
import { useIsMobile } from '@/lib/useIsMobile';
import { Icon } from '@/components/ui/Icon';

/**
 * 15-minute increment time picker.
 *
 * - `value` is minutes-since-midnight (0..1439), multiple of 15, or null.
 * - The trigger looks like a styled input field; clicking opens a vertical
 *   list of 96 slots (00:00 → 23:45) per the New Event Setup mockup.
 * - On open, the list auto-scrolls to the current selection (or to 09:00
 *   if no selection — a saner default than midnight for a workshop form).
 * - Keyboard:
 *     ↓/↑   move highlight
 *     Enter commit
 *     Esc   close
 * - Outside-click + Esc both close.
 *
 * Time is displayed in 12-hour `08:30 AM` format to match the mockup.
 * The value the parent receives is always 24-hour minutes for math.
 */
export function TimePicker15({
  value,
  onChange,
  placeholder = 'Select time',
  invalid = false,
  disabled = false,
  ariaLabel,
  disabledReason,
}: {
  value: number | null;
  onChange: (minutes: number) => void;
  placeholder?: string;
  invalid?: boolean;
  disabled?: boolean;
  ariaLabel?: string;
  /** Why the picker is disabled: read after its name while it is, so the name stays the label. */
  disabledReason?: string;
}) {
  const [open, setOpen] = useState(false);
  // Highlight (keyboard focus) — distinct from `value` (committed selection).
  // Initialised to the committed value or 09:00 on open.
  const [highlight, setHighlight] = useState<number>(value ?? 9 * 60);
  const rootRef = useRef<HTMLDivElement>(null);
  const listRef = useRef<HTMLUListElement>(null);
  const triggerRef = useRef<HTMLButtonElement>(null);
  const uid = useId();
  const mobile = useIsMobile();

  // Close on outside click + Escape. Below the md breakpoint the list is a Sheet in a portal and Drawer owns dismissal.
  useEffect(() => {
    if (!open || mobile) return;
    function onDocClick(e: MouseEvent) {
      if (!rootRef.current?.contains(e.target as Node)) setOpen(false);
    }
    function onKey(e: KeyboardEvent) {
      if (e.key === 'Escape') { setOpen(false); triggerRef.current?.focus(); }
    }
    document.addEventListener('mousedown', onDocClick);
    document.addEventListener('keydown', onKey);
    return () => {
      document.removeEventListener('mousedown', onDocClick);
      document.removeEventListener('keydown', onKey);
    };
  }, [open, mobile]);

  // On open, center the current slot WITHIN the list only — scrolling the
  // inner <ul>'s scrollTop directly (not scrollIntoView, which would also
  // nudge the page now that the panel renders inline). No setState here —
  // the highlight reset lives in openPicker() (avoids set-state-in-effect).
  useEffect(() => {
    if (!open) return;
    requestAnimationFrame(() => {
      const list = listRef.current;
      const idx = ((value ?? 9 * 60) / 15) | 0;
      const el = list?.querySelector<HTMLElement>(`[data-idx="${idx}"]`);
      if (list && el) {
        list.scrollTop = el.offsetTop - list.clientHeight / 2 + el.clientHeight / 2;
      }
      // A4: focus moves into the list, so the arrow keys work straight after Enter.
      list?.focus({ preventScroll: true });
    });
  }, [open, value]);

  // Keep the highlighted slot in view while arrowing (inner list only, never the page).
  useEffect(() => {
    if (!open) return;
    const list = listRef.current;
    const el = list?.querySelector<HTMLElement>(`[data-idx="${(highlight / 15) | 0}"]`);
    if (!list || !el) return;
    if (el.offsetTop < list.scrollTop) list.scrollTop = el.offsetTop;
    else if (el.offsetTop + el.offsetHeight > list.scrollTop + list.clientHeight) list.scrollTop = el.offsetTop + el.offsetHeight - list.clientHeight;
  }, [highlight, open]);

  // Open via a handler (not an effect) so the highlight reset isn't a
  // synchronous setState inside useEffect.
  function openPicker() {
    setHighlight(value ?? 9 * 60);
    setOpen(true);
  }
  function commit(minutes: number) {
    onChange(minutes);
    setOpen(false);
    triggerRef.current?.focus();
  }
  function onTriggerKey(e: React.KeyboardEvent) {
    if (e.key === 'Enter' || e.key === ' ' || e.key === 'ArrowDown') {
      e.preventDefault();
      openPicker();
    }
  }
  function onListKey(e: React.KeyboardEvent) {
    if (e.key === 'ArrowDown') {
      e.preventDefault();
      setHighlight(h => Math.min(23 * 60 + 45, h + 15));
    } else if (e.key === 'ArrowUp') {
      e.preventDefault();
      setHighlight(h => Math.max(0, h - 15));
    } else if (e.key === 'Home') {
      e.preventDefault();
      setHighlight(0);
    } else if (e.key === 'End') {
      e.preventDefault();
      setHighlight(23 * 60 + 45);
    } else if (e.key === 'PageDown') {
      e.preventDefault();
      setHighlight(h => Math.min(23 * 60 + 45, h + 60));
    } else if (e.key === 'PageUp') {
      e.preventDefault();
      setHighlight(h => Math.max(0, h - 60));
    } else if (e.key === 'Enter') {
      e.preventDefault();
      commit(highlight);
    } else if (e.key === 'Tab') {
      setOpen(false);
    }
  }

  const list = (
    <ul
          ref={listRef}
          role="listbox"
          tabIndex={-1}
          aria-label={ariaLabel ?? 'Time'}
          aria-activedescendant={`${uid}-${highlight}`}
          onKeyDown={onListKey}
          className={`relative overflow-y-auto py-sm outline-none focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-solid focus-visible:outline-ring ${mobile ? 'max-h-[60dvh]' : 'max-h-[15rem]'}`}
        >
          {Array.from({ length: 96 }, (_, i) => i * 15).map(min => {
            const isSelected = value === min;
            const isHighlight = highlight === min;
            return (
              <li
                key={min}
                id={`${uid}-${min}`}
                data-idx={min / 15}
                role="option"
                aria-selected={isSelected}
                onClick={() => commit(min)}
                onMouseEnter={() => setHighlight(min)}
                className={
                  'mx-sm my-[0.125rem] rounded-full px-md py-sm cursor-pointer transition-colors text-center font-body-lg text-body-lg ' +
                  (isSelected
                    ? 'bg-primary text-on-primary font-semibold'
                    : isHighlight
                    ? 'bg-surface-container-high text-on-surface'
                    : 'text-on-surface')
                }
              >
                {formatMinutes12h(min)}
              </li>
            );
          })}
        </ul>
  );

  return (
    <div ref={rootRef} className="relative">
      <button
        ref={triggerRef}
        type="button"
        disabled={disabled}
        aria-haspopup={mobile ? 'dialog' : 'listbox'}
        aria-expanded={open}
        // aria-label replaces the visible text, so the chosen time is added to it.
        aria-label={ariaLabel && value !== null ? `${ariaLabel}, ${formatMinutes12h(value)}` : ariaLabel}
        aria-describedby={disabled && disabledReason ? `${uid}-why` : undefined}
        data-invalid={invalid || undefined}
        onClick={() => !disabled && (open ? setOpen(false) : openPicker())}
        onKeyDown={onTriggerKey}
        className={
          'w-full flex items-center justify-between rounded-lg border px-md py-sm transition-colors text-left ' +
          'outline-none focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-solid focus-visible:outline-ring ' +
          (invalid
            ? 'border-error bg-error-container focus-visible:outline-error!'
            : 'border-outline bg-surface-container-lowest') +
          (disabled ? ' border-disabled-line! bg-disabled-fill! text-disabled-ink! cursor-not-allowed' : ' cursor-pointer')
        }
      >
        <span className={value === null ? 'font-body-md text-body-md text-outline' : 'font-body-md text-body-md text-on-surface'}>
          {value === null ? placeholder : formatMinutes12h(value)}
        </span>
        <Icon name="schedule" className="text-[calc(1.125rem*var(--text-scale))] text-on-surface-variant" />
      </button>
      {disabled && disabledReason && <span id={`${uid}-why`} className="sr-only">{disabledReason}</span>}

      {open && !mobile && (
        <div className="mt-xs bg-surface-container-lowest border border-outline-variant rounded-2xl overflow-hidden">
          {list}
        </div>
      )}
      {mobile && (
        <Sheet open={open} onOpenChange={setOpen} title={ariaLabel ?? 'Select time'}>
          {list}
        </Sheet>
      )}
    </div>
  );
}

export function formatMinutes12h(min: number): string {
  const h24 = Math.floor(min / 60);
  const m = min % 60;
  const ampm = h24 < 12 ? 'AM' : 'PM';
  const h12 = h24 % 12 === 0 ? 12 : h24 % 12;
  return `${String(h12).padStart(2, '0')}:${String(m).padStart(2, '0')} ${ampm}`;
}

export function formatMinutes24h(min: number): string {
  const h = Math.floor(min / 60);
  const m = min % 60;
  return `${String(h).padStart(2, '0')}:${String(m).padStart(2, '0')}`;
}

export function formatDurationMinutes(min: number): string {
  const h = Math.floor(min / 60);
  const m = min % 60;
  if (h === 0) return `${m}m`;
  if (m === 0) return `${h}h`;
  return `${h}h ${m}m`;
}
