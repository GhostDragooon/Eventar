'use client';

import { useState, type ReactNode } from 'react';

// Below the table's own breakpoint the email folds under the name and is cut, so every row is one height.
// A tap on the row, or the keyboard button, shows both in full (Ivan, 2026-11-29, pick 4A). The arrow says so,
// and a mouse click that ends a text selection in the row leaves it as it is, so an email can be copied. A click
// on the arrow itself always opens or closes the row (2026-11-30).
const AT = {
  sm: { hide: 'sm:hidden', cut: 'max-sm:truncate', name: 'max-sm:font-semibold', wrap: 'max-sm:[overflow-wrap:anywhere]', tap: 'max-sm:cursor-pointer' },
  lg: { hide: 'lg:hidden', cut: 'max-lg:truncate', name: 'max-lg:font-semibold', wrap: 'max-lg:[overflow-wrap:anywhere]', tap: 'max-lg:cursor-pointer' },
};

export function PersonRow({
  name,
  email,
  until,
  className = '',
  children,
}: {
  name: string | null;
  email: string;
  until: keyof typeof AT;
  className?: string;
  children: ReactNode;
}) {
  const [open, setOpen] = useState(false);
  const at = AT[until];
  return (
    <tr
      className={`${className} ${at.tap}`}
      onClick={(e) => {
        const s = window.getSelection();
        // detail is 0 for a keyboard press, which must always open the row.
        const onArrow = (e.target as Element).closest('[data-arrow]');
        if (e.detail > 0 && !onArrow && s && !s.isCollapsed && e.currentTarget.contains(s.anchorNode)) return;
        setOpen((o) => !o);
      }}
    >
      <td className="relative px-sm sm:px-md text-body-md text-on-surface">
        <span className={`flex items-center gap-xs ${at.name}`}>
          <span className={`min-w-0 ${open ? at.wrap : at.cut}`}>{name ?? '—'}</span>
          <span data-arrow className={`material-symbols-outlined shrink-0 select-none text-[calc(1.125rem*var(--text-scale))] leading-none ${at.hide}`} aria-hidden="true">
            {open ? 'expand_less' : 'expand_more'}
          </span>
        </span>
        <span className={`block text-on-surface-variant ${at.hide} ${open ? '[overflow-wrap:anywhere]' : 'truncate'}`}>{email}</span>
        <button
          // ui-primitive-allow: invisible keyboard control over a table row; a tap passes through to the row
          type="button"
          aria-expanded={open}
          aria-label={`Show ${name ?? email} in full`}
          className={`pointer-events-none absolute inset-0 ${at.hide} focus-visible:outline focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-primary-ink`}
        />
      </td>
      {children}
    </tr>
  );
}
