import { describe, it, expect } from 'vitest';
import { readFileSync } from 'node:fs';
import path from 'node:path';
import { FormMapSchema, VALUE_REGISTRY_VERSION, VALUE_SOURCES } from './valueSources';

const SHA = 'a'.repeat(64);

function field(over: Record<string, unknown> = {}) {
  return {
    field_key: 'full_name',
    pdf_field_name: 'FullName',
    page: 1,
    rect: null,
    field_type: 'text',
    required: true,
    condition: null,
    value_source: 'practitioner.full_name',
    ...over,
  };
}
function map(over: Record<string, unknown> = {}, fields: Record<string, unknown>[] = [field()]) {
  return {
    template_sha256: SHA,
    fill_method: 'acroform',
    page_count: 1,
    value_registry_version: 'vr-1',
    fields,
    ...over,
  };
}
const overlayField = (over: Record<string, unknown> = {}) =>
  field({ pdf_field_name: null, rect: { x: 10, y: 10, w: 100, h: 20 }, ...over });

describe('VALUE_SOURCES', () => {
  it('equals the value_source list of the F1-A schema spec, same order', () => {
    const sql = readFileSync(path.join(process.cwd(), 'docs/plans/rag/B9-F1-A-schema-spec.sql'), 'utf8');
    const start = sql.indexOf('value_source   text not null check (value_source in (');
    expect(start).toBeGreaterThan(-1);
    const block = sql.slice(start, sql.indexOf(')),', start));
    const quoted = [...block.matchAll(/'([^']+)'/g)].map((m) => m[1]);
    expect([...VALUE_SOURCES]).toEqual(quoted);
    expect(VALUE_SOURCES).toHaveLength(19);
  });
  it('registry version is vr-1', () => {
    expect(VALUE_REGISTRY_VERSION).toBe('vr-1');
  });
});

describe('FormMapSchema', () => {
  it('accepts an acroform map and an overlay map', () => {
    expect(FormMapSchema.safeParse(map()).success).toBe(true);
    expect(FormMapSchema.safeParse(map({ fill_method: 'overlay' }, [overlayField()])).success).toBe(true);
  });
  it('strips the Python-only keys before a draft map parses; unstripped, they are rejected', () => {
    const draft = {
      ...map(),
      template_filename: 'x.pdf',
      extraction_tool_version: 'e-1',
      fields: [{ ...field(), label_text: 'Name', needs_citation: true }],
    };
    expect(FormMapSchema.safeParse(draft).success).toBe(false);
    const { template_filename: _a, extraction_tool_version: _b, ...top } = draft;
    const stripped = { ...top, fields: draft.fields.map(({ label_text: _l, needs_citation: _n, ...f }) => f) };
    expect(FormMapSchema.safeParse(stripped).success).toBe(true);
  });
  it.each([
    ['upper-case hash', map({ template_sha256: 'A'.repeat(64) })],
    ['short hash', map({ template_sha256: 'a'.repeat(63) })],
    ['bad fill method', map({ fill_method: 'flat' })],
    ['page_count 0', map({ page_count: 0 })],
    ['fractional page_count', map({ page_count: 1.5 })],
    ['wrong registry version', map({ value_registry_version: 'vr-2' })],
    ['no fields', map({}, [])],
    ['bad field_key (upper case)', map({}, [field({ field_key: 'Full' })])],
    ['field_key over 64 chars', map({}, [field({ field_key: 'a'.repeat(65) })])],
    ['page 0', map({}, [field({ page: 0 })])],
    ['negative rect x', map({ fill_method: 'overlay' }, [overlayField({ rect: { x: -1, y: 0, w: 1, h: 1 } })])],
    ['zero rect width', map({ fill_method: 'overlay' }, [overlayField({ rect: { x: 0, y: 0, w: 0, h: 1 } })])],
    ['unknown field_type', map({}, [field({ field_type: 'radio' })])],
    ['unknown value_source', map({}, [field({ value_source: 'ledger.points' })])],
    ['extra key on the map', { ...map(), template_filename: 'x.pdf' }],
    ['extra key on a field', map({}, [field({ extra: 1 })])],
    ['extra key in rect', map({ fill_method: 'overlay' }, [overlayField({ rect: { x: 0, y: 0, w: 1, h: 1, z: 1 } })])],
    ['extra key in condition', map({}, [field(), field({ field_key: 'b', pdf_field_name: 'B', condition: { field_key: 'full_name', equals: 'x', op: 1 } })])],
  ])('rejects %s', (_n, m) => {
    expect(FormMapSchema.safeParse(m).success).toBe(false);
  });
  it('rejects a duplicate field_key', () => {
    expect(FormMapSchema.safeParse(map({}, [field(), field({ pdf_field_name: 'Other' })])).success).toBe(false);
  });
  it('rejects a repeated non-null pdf_field_name but allows two nulls (overlay)', () => {
    expect(FormMapSchema.safeParse(map({}, [field(), field({ field_key: 'b' })])).success).toBe(false);
    expect(
      FormMapSchema.safeParse(
        map({ fill_method: 'overlay' }, [overlayField(), overlayField({ field_key: 'b' })]),
      ).success,
    ).toBe(true);
  });
  it('acroform needs every pdf_field_name; overlay needs every rect', () => {
    expect(FormMapSchema.safeParse(map({}, [field({ pdf_field_name: null, rect: { x: 0, y: 0, w: 1, h: 1 } })])).success).toBe(false);
    expect(FormMapSchema.safeParse(map({ fill_method: 'overlay' }, [overlayField({ rect: null })])).success).toBe(false);
  });
  it('rejects a page above page_count', () => {
    expect(FormMapSchema.safeParse(map({}, [field({ page: 2 })])).success).toBe(false);
  });
  it('a condition must name another existing field, not itself', () => {
    const b = (cond: unknown) => field({ field_key: 'b', pdf_field_name: 'B', condition: cond });
    expect(FormMapSchema.safeParse(map({}, [field(), b({ field_key: 'full_name', equals: 'yes' })])).success).toBe(true);
    expect(FormMapSchema.safeParse(map({}, [field(), b({ field_key: 'nope', equals: 'yes' })])).success).toBe(false);
    expect(FormMapSchema.safeParse(map({}, [field(), b({ field_key: 'b', equals: 'yes' })])).success).toBe(false);
  });
  it('a signature field must be attendee_entered', () => {
    expect(FormMapSchema.safeParse(map({}, [field({ field_type: 'signature' })])).success).toBe(false);
    expect(
      FormMapSchema.safeParse(map({}, [field({ field_type: 'signature', value_source: 'attendee_entered' })])).success,
    ).toBe(true);
  });
});
