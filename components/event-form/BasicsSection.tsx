'use client';

import { Input } from '@/components/ui/input';
import { Textarea } from '@/components/ui/textarea';

export type BasicsValue = {
  title: string;
  topic: string;
  description: string;
  capacity: string;  // string because the input may be empty; coerced in submit
};

type Props = {
  value: BasicsValue;
  onChange: (patch: Partial<BasicsValue>) => void;
  /** The three-step form splits the block: the name is an essential, the rest is "About the event". */
  part?: 'name' | 'about';
};

function FieldLabel({ children, required }: { children: React.ReactNode; required?: boolean }) {
  return (
    <span className="block font-label-md text-label-md text-on-surface mb-xs">
      {children}{required && <span className="text-error ml-xs" aria-label="required">*</span>}
    </span>
  );
}

export default function BasicsSection({ value, onChange, part }: Props) {
  return (
    <div className="space-y-md">
      {part !== 'about' && (
        <label className="block">
          <FieldLabel required>Event name</FieldLabel>
          <Input
            value={value.title}
            onChange={(e) => onChange({ title: e.target.value })}
            placeholder="e.g. Annual cardiology update"
            required
          />
        </label>
      )}

      {part !== 'name' && (
        <>
          <label className="block">
            <FieldLabel>Topic tag (optional)</FieldLabel>
            <Input
              value={value.topic}
              onChange={(e) => onChange({ topic: e.target.value })}
              placeholder="e.g. cardiology"
            />
          </label>

          <label className="block">
            <FieldLabel>Description</FieldLabel>
            <Textarea
              value={value.description}
              onChange={(e) => onChange({ description: e.target.value })}
              rows={4}
              placeholder="One paragraph about the event."
            />
          </label>
        </>
      )}
    </div>
  );
}

/**
 * Capacity moved out of BasicsSection into its own section per the D.3b
 * EE-mockup layout. It now sits in the About group of step 1. Same Input
 * binding shape as before — still a string in BasicsValue.capacity so the
 * form's Zod-coercing payload path is unchanged.
 */
export function CapacityField({ value, onChange }: Props) {
  return (
    <label className="block max-w-[17.5rem]">
      <FieldLabel>Max attendees (optional)</FieldLabel>
      <Input
        type="number"
        min={1}
        value={value.capacity}
        onChange={(e) => onChange({ capacity: e.target.value })}
        placeholder="e.g. 50"
      />
    </label>
  );
}

export function basicsSummary(v: BasicsValue): string {
  return `${v.title || '(untitled)'} · ${v.capacity || '—'} max`;
}

export function basicsValid(v: BasicsValue): boolean {
  return v.title.trim().length > 0;
}
