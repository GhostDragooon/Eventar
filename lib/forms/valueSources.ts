// B9-F3-A: the value-source registry (vr-1) and the strict shape of an approved field map.
// A new source needs a new registry version, a migration that widens the form_fields check
// constraint, and both code lists (this one and the Python one). Docs: R3.4 of the RAG plan.
import { z } from 'zod';

export const VALUE_REGISTRY_VERSION = 'vr-1';

// Same strings, same order, as the value_source check constraint in
// docs/plans/rag/B9-F1-A-schema-spec.sql (a test compares them).
export const VALUE_SOURCES = [
  'attendee_entered',
  'practitioner.full_name',
  'practitioner.first_name',
  'practitioner.last_name',
  'practitioner.salutation',
  'practitioner.email',
  'practitioner.phone',
  'profile.workplace',
  'profile.department',
  'licence.number',
  'licence.type',
  'licence.track',
  'licence.cycle_started_on',
  'event.title',
  'event.start_date',
  'event.end_date',
  'event.venue_name',
  'event.organiser_name',
  'attendance.check_in_date',
] as const;
export type ValueSource = (typeof VALUE_SOURCES)[number];

const RectSchema = z
  .object({ x: z.number().min(0), y: z.number().min(0), w: z.number().gt(0), h: z.number().gt(0) })
  .strict();

const FieldSchema = z
  .object({
    field_key: z.string().regex(/^[a-z0-9_]{1,64}$/),
    pdf_field_name: z.string().nullable(),
    page: z.number().int().min(1),
    rect: RectSchema.nullable(),
    field_type: z.enum(['text', 'date', 'number', 'checkbox', 'signature']),
    required: z.boolean(),
    condition: z.object({ field_key: z.string(), equals: z.string() }).strict().nullable(),
    value_source: z.enum(VALUE_SOURCES),
  })
  .strict();

export const FormMapSchema = z
  .object({
    template_sha256: z.string().regex(/^[0-9a-f]{64}$/),
    fill_method: z.enum(['acroform', 'overlay']),
    page_count: z.number().int().min(1),
    value_registry_version: z.literal(VALUE_REGISTRY_VERSION),
    fields: z.array(FieldSchema).min(1),
  })
  .strict()
  .superRefine((m, ctx) => {
    const issue = (message: string) => ctx.addIssue({ code: 'custom', message });
    const keys = new Set<string>();
    const names = new Set<string>();
    for (const f of m.fields) {
      if (keys.has(f.field_key)) issue('duplicate_field_key');
      keys.add(f.field_key);
      if (f.pdf_field_name !== null) {
        if (names.has(f.pdf_field_name)) issue('duplicate_pdf_field_name');
        names.add(f.pdf_field_name);
      }
      if (m.fill_method === 'acroform' && f.pdf_field_name === null) issue('acroform_needs_pdf_field_name');
      if (m.fill_method === 'overlay' && f.rect === null) issue('overlay_needs_rect');
      if (f.page > m.page_count) issue('page_beyond_page_count');
      if (f.field_type === 'signature' && f.value_source !== 'attendee_entered') issue('signature_must_be_attendee_entered');
    }
    for (const f of m.fields) {
      if (f.condition && (f.condition.field_key === f.field_key || !keys.has(f.condition.field_key))) {
        issue('condition_must_name_another_field');
      }
    }
  });
export type FormMap = z.infer<typeof FormMapSchema>;
