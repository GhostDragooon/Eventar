'use client';

import { useId } from 'react';
import { Input } from '@/components/ui/input';
import { Button } from '@/components/ui/button';
import type { Partner } from '@/app/events/new/schema';
import { PARTNER_MAX, partnerLinkError } from '@/app/events/new/schema';

export type PartnerDraft = { name: string; url: string };

export function emptyPartner(): PartnerDraft {
  return { name: '', url: '' };
}

/**
 * Wave 2 — hosted_by / organized_by repeatable list. Each row: Partner name
 * (required when row is present) + optional URL. A row whose name is empty
 * is treated as "not entered" and dropped from the submit payload — same
 * pattern as the existing AgendaSection topics. Cap at PARTNER_MAX per side
 * so the PE strip stays readable.
 */
type Props = {
  label: string;
  emptyHint: string;
  value: PartnerDraft[];
  onChange: (next: PartnerDraft[]) => void;
  /** Set after a refused save: each link that would be sent and cannot be accepted is marked until it is fixed. */
  showLinkErrors?: boolean;
};

/** Why a row's link cannot be saved. A nameless row is not sent (serializePartners), so its link would be lost. */
const linkError = (p: PartnerDraft) =>
  p.url.trim() === '' ? null
  : p.name.trim() === '' ? 'Add a name for this link, or clear the link.'
  : partnerLinkError(p.url);

/** The first refused link of a list, as the sentence for the form's error banner. */
export function partnerLinkProblem(label: string, rows: PartnerDraft[]): string | null {
  for (const [i, row] of rows.entries()) {
    const why = linkError(row);
    if (why) return `${label} ${i + 1} link: ${why[0]!.toLowerCase()}${why.slice(1)}`;
  }
  return null;
}

export function PartnersSection({ label, emptyHint, value, onChange, showLinkErrors = false }: Props) {
  const id = useId();
  function update(i: number, patch: Partial<PartnerDraft>) {
    onChange(value.map((p, idx) => (idx === i ? { ...p, ...patch } : p)));
  }
  function remove(i: number) {
    onChange(value.filter((_, idx) => idx !== i));
  }
  function add() {
    if (value.length >= PARTNER_MAX) return;
    onChange([...value, emptyPartner()]);
  }

  return (
    <div className="space-y-sm">
      <span className="block font-label-md text-label-md text-on-surface">
        {label}
      </span>

      {value.length === 0 && (
        <p className="font-body-md text-body-md text-on-surface-variant">
          {emptyHint}
        </p>
      )}

      {value.map((p, i) => {
        const why = showLinkErrors ? linkError(p) : null;
        return (
        <div
          key={i}
          className="flex flex-col gap-xs sm:flex-row sm:items-start sm:gap-sm rounded-lg border border-outline-variant bg-surface-container-lowest p-sm"
        >
          <Input
            value={p.name}
            onChange={(e) => update(i, { name: e.target.value })}
            placeholder="Partner name"
            aria-label={`${label} ${i + 1} name`}
            className="sm:flex-1"
          />
          <div className="flex flex-col gap-xs sm:flex-1">
            <Input
              value={p.url}
              onChange={(e) => update(i, { url: e.target.value })}
              placeholder="https://… (optional)"
              inputMode="url"
              aria-label={`${label} ${i + 1} URL`}
              aria-invalid={why ? true : undefined}
              aria-describedby={why ? `${id}-link-${i}` : undefined}
            />
            {why && (
              <p id={`${id}-link-${i}`} className="font-body-md text-body-md text-error">
                {why}
              </p>
            )}
          </div>
          <Button
            type="button"
            variant="ghost"
            size="sm"
            onClick={() => remove(i)}
            aria-label={`Remove ${label} ${i + 1}`}
            className="self-end sm:self-start"
          >
            <span className="material-symbols-outlined text-[calc(1.125rem*var(--text-scale))]" aria-hidden>
              close
            </span>
          </Button>
        </div>
        );
      })}

      {value.length < PARTNER_MAX && (
        <Button type="button" variant="outline" size="sm" onClick={add}>
          <span className="material-symbols-outlined text-[calc(1.125rem*var(--text-scale))] mr-xs" aria-hidden>
            add
          </span>
          Add {label.toLowerCase().replace(/^\w/, () => label[0]!.toLowerCase()).replace(/s$/, '')}
        </Button>
      )}
    </div>
  );
}

/**
 * Drop empty rows and serialize to the schema's `Partner[]` shape that the
 * Zod validator + RPC consume. Called by NewEventForm at submit time.
 */
export function serializePartners(rows: PartnerDraft[]): Partner[] {
  return rows
    .map((r) => ({ name: r.name.trim(), url: r.url.trim() }))
    .filter((r) => r.name !== '')
    .map((r) => (r.url === '' ? { name: r.name } : { name: r.name, url: r.url }));
}
