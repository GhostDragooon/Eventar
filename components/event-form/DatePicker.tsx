'use client';

import { useEffect, useRef, useState, type KeyboardEvent as RKeyboardEvent } from 'react';
import { Icon } from '@/components/ui/Icon';

/**
 * Calendar-grid date picker per the New Event Setup mockup.
 *
 * - value is an ISO date string YYYY-MM-DD or empty.
 * - Trigger looks like an input field; clicking opens a popover with
 *   month navigation (prev/next chevrons), day-of-week row, and a
 *   day-cell grid. Selected day = indigo filled circle.
 * - Today gets a subtle ring even when not selected, for orientation.
 * - Days from the prev/next month appear dimmed so the 6-row grid
 *   stays rectangular without empty cells (matches the reference).
 * - Outside-click + Escape close.
 */
export function DatePicker({
  value,
  onChange,
  placeholder = 'Select date',
  invalid = false,
  disabled = false,
  ariaLabel,
  inline = false,
  min,
}: {
  value: string;
  onChange: (iso: string) => void;
  placeholder?: string;
  invalid?: boolean;
  disabled?: boolean;
  ariaLabel?: string;
  inline?: boolean;
  /** Earliest pickable day, YYYY-MM-DD. Earlier days are disabled and the grid cannot go to earlier months. */
  min?: string;
}) {
  const [open, setOpen] = useState(false);
  const [viewMonth, setViewMonth] = useState<Date>(() => {
    if (value) {
      const d = parseIso(value);
      if (d) return new Date(d.getFullYear(), d.getMonth(), 1);
    }
    const t = new Date();
    return new Date(t.getFullYear(), t.getMonth(), 1);
  });
  const rootRef = useRef<HTMLDivElement>(null);
  const triggerRef = useRef<HTMLButtonElement>(null);
  const gridRef = useRef<HTMLDivElement>(null);
  // A5: the day that holds the single tab stop and receives the arrow keys.
  const [focusDay, setFocusDay] = useState<Date | null>(null);
  // A value set from outside the grid takes the tab stop back from the last focused day.
  const [focusValue, setFocusValue] = useState(value);
  if (focusValue !== value) {
    setFocusValue(value);
    setFocusDay(null);
  }

  // Outside-click + Escape — not needed in inline mode.
  useEffect(() => {
    if (inline || !open) return;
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
  }, [open, inline]);

  const today = stripTime(new Date());
  const selected = value ? parseIso(value) : null;
  const minDay = min ? parseIso(min) : null;
  const tooEarly = (d: Date) => minDay !== null && stripTime(d) < minDay;
  const atMin = minDay !== null && viewMonth.getFullYear() * 12 + viewMonth.getMonth() <= minDay.getFullYear() * 12 + minDay.getMonth();

  const monthLabel = viewMonth.toLocaleDateString('en-GB', {
    month: 'long',
    year: 'numeric',
  });
  const cells = monthCells(viewMonth);

  // Open via a handler (not an effect) so re-anchoring the view to the
  // value's month isn't a synchronous setState inside useEffect.
  function openPicker() {
    if (value) {
      const d = parseIso(value);
      if (d) setViewMonth(new Date(d.getFullYear(), d.getMonth(), 1));
    }
    setOpen(true);
    const base = value ? parseIso(value) : null;
    setFocusDay(base ?? stripTime(new Date()));
    requestAnimationFrame(() => gridRef.current?.querySelector<HTMLElement>('[tabindex="0"]')?.focus());
  }
  function moveFocus(next: Date) {
    if (minDay && tooEarly(next)) next = minDay;
    setFocusDay(next);
    if (next.getMonth() !== viewMonth.getMonth() || next.getFullYear() !== viewMonth.getFullYear()) {
      setViewMonth(new Date(next.getFullYear(), next.getMonth(), 1));
    }
    requestAnimationFrame(() => gridRef.current?.querySelector<HTMLElement>('[tabindex="0"]')?.focus());
  }
  function onGridKey(e: RKeyboardEvent, cell: Date) {
    const add = (days: number) => { const d = new Date(cell); d.setDate(d.getDate() + days); return d; };
    const addMonth = (m: number) => { const d = new Date(cell.getFullYear(), cell.getMonth() + m, 1, 12); const last = new Date(d.getFullYear(), d.getMonth() + 1, 0).getDate(); d.setDate(Math.min(cell.getDate(), last)); return d; };
    const map: Record<string, () => Date> = {
      ArrowLeft: () => add(-1), ArrowRight: () => add(1), ArrowUp: () => add(-7), ArrowDown: () => add(7),
      Home: () => add(-cell.getDay()), End: () => add(6 - cell.getDay()),
      PageUp: () => addMonth(-1), PageDown: () => addMonth(1),
    };
    const fn = map[e.key];
    if (!fn) return;
    e.preventDefault();
    moveFocus(fn());
  }
  function goPrev() {
    setViewMonth(m => new Date(m.getFullYear(), m.getMonth() - 1, 1));
  }
  function goNext() {
    setViewMonth(m => new Date(m.getFullYear(), m.getMonth() + 1, 1));
  }
  function pick(date: Date) {
    onChange(toIso(date));
    if (!inline) { setOpen(false); triggerRef.current?.focus(); }
  }

  const showCalendar = inline || open;

  return (
    <div ref={rootRef} className="relative">
      {!inline && (
        <button
          ref={triggerRef}
          type="button"
          disabled={disabled}
          aria-haspopup="dialog"
          aria-expanded={open}
          aria-label={ariaLabel && selected ? `${ariaLabel}, ${formatDateLong(selected)}` : ariaLabel}
          data-invalid={invalid || undefined}
          onClick={() => !disabled && (open ? setOpen(false) : openPicker())}
          className={
            'w-full flex items-center justify-between rounded-lg border px-md py-sm transition-colors text-left ' +
            'outline-none focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-solid focus-visible:outline-ring ' +
            (invalid
              ? 'border-error bg-error-container focus-visible:outline-error!'
              : 'border-outline bg-surface-container-lowest') +
            (disabled ? ' border-disabled-line! bg-disabled-fill! text-disabled-ink! cursor-not-allowed' : ' cursor-pointer')
          }
        >
          <span className={selected === null ? 'font-body-md text-body-md text-outline' : 'font-body-md text-body-md text-on-surface'}>
            {selected === null ? placeholder : formatDateLong(selected)}
          </span>
          <Icon name="calendar_month" className="text-[calc(1.125rem*var(--text-scale))] text-on-surface-variant" />
        </button>
      )}

      {showCalendar && (
        <div
          role={inline ? 'group' : 'dialog'}
          aria-label={inline ? (ariaLabel ?? 'Choose date') : 'Choose date'}
          className={
            inline
              ? 'w-full max-w-[24.5rem] bg-surface-container-lowest border border-outline-variant rounded-2xl p-md max-sm:p-2'
              : 'mt-xs w-full max-w-[24.5rem] bg-surface-container-lowest border border-outline-variant rounded-2xl p-md max-sm:p-2'
          }
        >
          <div className="flex items-center justify-between mb-md">
            <span className="font-headline-sm text-title-lg text-on-surface max-sm:whitespace-nowrap max-sm:pl-2">{monthLabel}</span>
            <div className="flex gap-xs">
              <button
                type="button"
                onClick={goPrev}
                disabled={atMin}
                aria-label="Previous month"
                className="w-11 h-11 rounded-full hover:bg-surface-container-high transition-colors flex items-center justify-center text-on-surface-variant disabled:text-disabled-ink disabled:cursor-not-allowed disabled:hover:bg-transparent"
              >
                <Icon name="chevron_left" className="text-[calc(1.25rem*var(--text-scale))]" />
              </button>
              <button
                type="button"
                onClick={goNext}
                aria-label="Next month"
                className="w-11 h-11 rounded-full hover:bg-surface-container-high transition-colors flex items-center justify-center text-on-surface-variant"
              >
                <Icon name="chevron_right" className="text-[calc(1.25rem*var(--text-scale))]" />
              </button>
            </div>
          </div>

          <div className="grid grid-cols-7 gap-sm mb-xs max-sm:gap-0" aria-hidden>
            {['Su', 'Mo', 'Tu', 'We', 'Th', 'Fr', 'Sa'].map(d => (
              <div key={d} className="font-label-md text-label-md text-on-surface-variant text-center">
                {d}
              </div>
            ))}
          </div>
          <div ref={gridRef} role="group" aria-label={monthLabel} className="grid grid-cols-7 gap-sm max-sm:gap-0">
            {cells.map((cell, i) => {
              const isOtherMonth = cell.getMonth() !== viewMonth.getMonth();
              const isSelected = selected && sameDay(cell, selected);
              const isToday = sameDay(cell, today);
              const raw = focusDay ?? selected ?? today;
              const anchor = minDay && tooEarly(raw) ? minDay : raw;
              const tabStop = anchor.getMonth() === viewMonth.getMonth() && anchor.getFullYear() === viewMonth.getFullYear() ? sameDay(cell, anchor) : (!isOtherMonth && (minDay && sameMonth(minDay, viewMonth) ? sameDay(cell, minDay) : cell.getDate() === 1));
              return (
                <button
                  key={i}
                  type="button"
                  onClick={() => pick(cell)}
                  tabIndex={tabStop ? 0 : -1}
                  disabled={tooEarly(cell)}
                  onKeyDown={(e) => onGridKey(e, cell)}
                  onFocus={() => { if (!sameDay(cell, focusDay ?? new Date(0))) setFocusDay(cell); }}
                  className={
                    'w-full max-w-11 h-11 mx-auto rounded-full flex items-center justify-center font-body-lg text-body-lg transition-colors ' +
                    (isSelected
                      ? 'bg-primary text-on-primary font-semibold'
                      : tooEarly(cell)
                      ? 'text-disabled-ink cursor-not-allowed'
                      : isToday
                      ? 'ring-1 ring-primary text-on-surface hover:bg-surface-container-high'
                      : isOtherMonth
                      ? 'text-outline-variant hover:bg-surface-container-high'
                      : 'text-on-surface hover:bg-surface-container-high')
                  }
                  aria-pressed={isSelected || undefined}
                  aria-label={dayLabel(cell)}
                >
                  {cell.getDate()}
                </button>
              );
            })}
          </div>
        </div>
      )}

      {/* Inline mode has no dialog-close to carry the announcement, so the
          selection needs its own live region. */}
      {inline && (
        <span role="status" aria-live="polite" className="sr-only">
          {selected ? `Selected date: ${formatDateLong(selected)}` : ''}
        </span>
      )}
    </div>
  );
}

/* Date helpers (pure) */

function parseIso(s: string): Date | null {
  // Parse local-date ISO YYYY-MM-DD as a local-noon Date to dodge TZ
  // edge cases at midnight near DST.
  const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(s);
  if (!m) return null;
  const [, y, mo, d] = m;
  return new Date(Number(y), Number(mo) - 1, Number(d), 12, 0, 0);
}

function toIso(d: Date): string {
  const y = d.getFullYear();
  const m = String(d.getMonth() + 1).padStart(2, '0');
  const day = String(d.getDate()).padStart(2, '0');
  return `${y}-${m}-${day}`;
}

function stripTime(d: Date): Date {
  return new Date(d.getFullYear(), d.getMonth(), d.getDate(), 12, 0, 0);
}

function sameMonth(a: Date, b: Date): boolean {
  return a.getFullYear() === b.getFullYear() && a.getMonth() === b.getMonth();
}

function sameDay(a: Date, b: Date): boolean {
  return a.getFullYear() === b.getFullYear()
      && a.getMonth()    === b.getMonth()
      && a.getDate()     === b.getDate();
}

function formatDateLong(d: Date): string {
  return d.toLocaleDateString('en-GB', {
    weekday: 'short',
    day: 'numeric',
    month: 'short',
    year: 'numeric',
  });
}

// "Wednesday 2 December 2026": built from single parts, because the full en-GB pattern differs between ICU builds
// (Node adds a comma after the weekday), and the server and the browser must render the same label.
export function dayLabel(d: Date): string {
  const weekday = d.toLocaleDateString('en-GB', { weekday: 'long' });
  const month = d.toLocaleDateString('en-GB', { month: 'long' });
  return `${weekday} ${d.getDate()} ${month} ${d.getFullYear()}`;
}

/**
 * Returns 42 Date cells for a 6-row, 7-col grid covering the given month
 * plus the leading days from the previous month and trailing days from the
 * next month — matches the reference's filled rectangular grid.
 */
function monthCells(viewMonth: Date): Date[] {
  const firstOfMonth = new Date(viewMonth.getFullYear(), viewMonth.getMonth(), 1);
  // getDay(): 0=Sunday, 6=Saturday — matches the SU-first header order.
  const lead = firstOfMonth.getDay();
  const start = new Date(firstOfMonth);
  start.setDate(start.getDate() - lead);
  return Array.from({ length: 42 }, (_, i) => {
    const d = new Date(start);
    d.setDate(d.getDate() + i);
    return d;
  });
}
