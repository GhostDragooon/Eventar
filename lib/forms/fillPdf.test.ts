import { describe, it, expect } from 'vitest';
import { createHash } from 'node:crypto';
import {
  PDFArray,
  PDFDict,
  PDFDocument,
  PDFHexString,
  PDFName,
  PDFRawStream,
  PDFSignature,
  PDFString,
  PDFRef,
  PDFTextField,
  decodePDFRawStream,
  degrees,
} from '@cantoo/pdf-lib';
import * as pdfjs from 'pdfjs-dist/legacy/build/pdf.mjs';
import { FILL_ENGINE_VERSION, FormFillError, fillForm } from './fillPdf';
import type { FormMap } from './valueSources';

// ---------- helpers ----------
const sha = (b: Uint8Array) => createHash('sha256').update(b).digest('hex');

type F = {
  key: string;
  pdf?: string | null;
  page?: number;
  rect?: { x: number; y: number; w: number; h: number } | null;
  type?: FormMap['fields'][number]['field_type'];
  cond?: { field_key: string; equals: string } | null;
  source?: FormMap['fields'][number]['value_source'];
};
function mapFor(bytes: Uint8Array, method: 'acroform' | 'overlay', fields: F[], pageCount = 1): FormMap {
  return {
    template_sha256: sha(bytes),
    fill_method: method,
    page_count: pageCount,
    value_registry_version: 'vr-1',
    fields: fields.map((f) => ({
      field_key: f.key,
      pdf_field_name: f.pdf ?? null,
      page: f.page ?? 1,
      rect: f.rect ?? null,
      field_type: f.type ?? 'text',
      required: false,
      condition: f.cond ?? null,
      value_source: f.source ?? (f.type === 'signature' ? 'attendee_entered' : 'attendee_entered'),
    })),
  };
}

async function pageItems(bytes: Uint8Array): Promise<{ s: string; x: number; y: number; h: number; page: number }[]> {
  const pdf = await pdfjs.getDocument({ data: new Uint8Array(bytes), verbosity: 0 }).promise;
  const out: { s: string; x: number; y: number; h: number; page: number }[] = [];
  for (let i = 1; i <= pdf.numPages; i++) {
    const tc = await (await pdf.getPage(i)).getTextContent();
    for (const it of tc.items) {
      if ('str' in it) out.push({ s: it.str, x: it.transform[4], y: it.transform[5], h: it.height, page: i });
    }
  }
  return out;
}
const pageText = async (b: Uint8Array) => (await pageItems(b)).map((i) => i.s).join(' ');

// Every string, hex string and decoded stream of the saved file, as one searchable text.
async function everything(bytes: Uint8Array): Promise<string> {
  const doc = await PDFDocument.load(bytes);
  const parts: string[] = [];
  const walk = (o: unknown): void => {
    if (o instanceof PDFString || o instanceof PDFHexString) parts.push(o.decodeText());
    else if (o instanceof PDFDict) o.entries().forEach(([, v]) => walk(v));
    else if (o instanceof PDFArray) o.asArray().forEach(walk);
    if (o instanceof PDFRawStream) {
      walk(o.dict);
      parts.push(Buffer.from(decodePDFRawStream(o).decode()).toString('latin1'));
    }
  };
  for (const [, o] of doc.context.enumerateIndirectObjects()) walk(o);
  return parts.join('\n');
}
const leaks = (text: string, needle: string) =>
  text.includes(needle) || text.toUpperCase().includes(Buffer.from(needle, 'latin1').toString('hex').toUpperCase());

// References that point at nothing: the sweep must delete only what no live object needs.
async function danglingRefs(bytes: Uint8Array): Promise<number> {
  const doc = await PDFDocument.load(bytes);
  let n = 0;
  const walk = (o: unknown): void => {
    if (o instanceof PDFRef) {
      if (doc.context.lookup(o) === undefined) n++;
    } else if (o instanceof PDFDict) o.entries().forEach(([, v]) => walk(v));
    else if (o instanceof PDFArray) o.asArray().forEach(walk);
    else if (o instanceof PDFRawStream) walk(o.dict);
  };
  for (const [, o] of doc.context.enumerateIndirectObjects()) walk(o);
  return n;
}

async function dictsWithKey(bytes: Uint8Array, keys: string[]): Promise<number> {
  const doc = await PDFDocument.load(bytes);
  let n = 0;
  for (const [, o] of doc.context.enumerateIndirectObjects()) {
    if (o instanceof PDFDict && keys.some((k) => o.has(PDFName.of(k)))) n++;
  }
  return n;
}

function addSignatureField(doc: PDFDocument, name: string) {
  const ctx = doc.context;
  const page = doc.getPage(0);
  const ref = ctx.register(
    ctx.obj({ FT: 'Sig', T: PDFString.of(name), Type: 'Annot', Subtype: 'Widget', Rect: [10, 20, 110, 60], F: 4, P: page.ref }),
  );
  page.node.addAnnot(ref);
  doc.getForm().acroForm.addField(ref);
}

// A fillable template whose fields already hold sample values.
async function acroTemplate(opts: { xfa?: boolean } = {}): Promise<Uint8Array> {
  const doc = await PDFDocument.create();
  const page = doc.addPage([400, 600]);
  const form = doc.getForm();
  const mkText = (name: string, y: number, w = 200, h = 20) => {
    const f = form.createTextField(name);
    f.addToPage(page, { x: 10, y, width: w, height: h });
    return f;
  };
  const name = mkText('Name', 560);
  name.setText('SECRETPRE');
  name.acroField.dict.set(PDFName.of('DV'), PDFString.of('SECRETDV'));
  const org = mkText('Org', 520);
  org.setText('ORGPRE');
  org.acroField.dict.set(PDFName.of('RV'), PDFString.of('SECRETRV'));
  mkText('City', 480).setMaxLength(5);
  const setDa = (f: PDFTextField, size: number) =>
    f.acroField.dict.set(PDFName.of('DA'), PDFString.of(`/Helv ${size} Tf 0 g`));
  setDa(mkText('Narrow', 440, 20), 0);
  setDa(mkText('Sized', 400, 60), 12);
  setDa(mkText('Auto', 360, 60), 0);
  // widget /DA wins over the field's; the field's wins over the form's
  const wdg = mkText('WidgetDa', 340, 60);
  setDa(wdg, 6);
  wdg.acroField.getWidgets()[0].dict.set(PDFName.of('DA'), PDFString.of('/Helv 12 Tf 0 g'));
  const fdef = mkText('FormDa', 320, 60);
  fdef.acroField.dict.delete(PDFName.of('DA'));
  form.acroForm.dict.set(PDFName.of('DA'), PDFString.of('/Helv 12 Tf 0 g'));
  setDa(mkText('FieldBeatsForm', 300, 60), 6);
  const multi = mkText('Multi', 300, 60, 60);
  multi.acroField.getWidgets()[0].dict.set(PDFName.of('Rect'), doc.context.obj([210, 300, 270, 360]));
  multi.enableMultiline();
  setDa(multi, 0);
  const agree = form.createCheckBox('Agree');
  agree.addToPage(page, { x: 10, y: 245, width: 15, height: 15 });
  agree.check();
  const pick = form.createDropdown('Pick');
  pick.addOptions(['one', 'two']);
  pick.addToPage(page, { x: 10, y: 220, width: 100, height: 20 });
  pick.select('two');
  const rad = form.createRadioGroup('Rad');
  rad.addOptionToPage('a', page, { x: 10, y: 180, width: 15, height: 15 });
  rad.addOptionToPage('b', page, { x: 40, y: 180, width: 15, height: 15 });
  rad.select('b');
  mkText('Nested', 140);
  const grp = form.createTextField('grp.name');
  grp.addToPage(page, { x: 210, y: 560, width: 150, height: 20 });
  const lone = form.createTextField('WidgetNoTf');
  lone.addToPage(page, { x: 210, y: 520, width: 60, height: 20 });
  const multiW = form.createTextField('MultiW');
  multiW.enableMultiline();
  multiW.addToPage(page, { x: 210, y: 400, width: 60, height: 60 });
  addSignatureField(doc, 'Sig1');
  // pdf-lib rewrites /DA (auto size 0 becomes a real size) whenever it saves a dirty field, so set the sizes under test
  // in a second pass that saves without touching the fields. XFA needs the same pass: pdf-lib strips it when it touches the form.
  const again = await PDFDocument.load(await doc.save(), { preserveXFA: true });
  const raw = again.getForm();
  const da = (name: string, size: number) =>
    raw.getTextField(name).acroField.dict.set(PDFName.of('DA'), PDFString.of(`/Helv ${size} Tf 0 g`));
  da('Narrow', 0);
  da('Sized', 12);
  da('Auto', 0);
  da('Multi', 0);
  da('WidgetDa', 6);
  raw.getTextField('WidgetDa').acroField.getWidgets()[0].dict.set(PDFName.of('DA'), PDFString.of('/Helv 12 Tf 0 g'));
  raw.getTextField('FormDa').acroField.dict.delete(PDFName.of('DA'));
  da('FieldBeatsForm', 6);
  // widget /DA without a Tf operator falls through to the field's
  da('WidgetNoTf', 12);
  raw.getTextField('WidgetNoTf').acroField.getWidgets()[0].dict.set(PDFName.of('DA'), PDFString.of('0 g'));
  // a multiline field whose widget carries the auto size
  da('MultiW', 0);
  raw.getTextField('MultiW').acroField.getWidgets()[0].dict.set(PDFName.of('DA'), PDFString.of('/Helv 0 Tf 0 g'));
  // values pdf-lib does not clear by itself: an inherited /V, a signature's /V and appearance, a nested form XObject
  const ctx = again.context;
  raw.getTextField('grp.name').acroField.dict.lookup(PDFName.of('Parent'), PDFDict).set(PDFName.of('V'), PDFString.of('PARENTSECRET'));
  const sig = raw.getFields().find((f) => f instanceof PDFSignature)!.acroField;
  sig.dict.set(PDFName.of('V'), ctx.register(ctx.obj({ Type: 'Sig', Name: PDFString.of('SIGNAMESECRET') })));
  const sigAp = ctx.register(ctx.stream('q (SIGAPSECRET) Tj Q'));
  sig.getWidgets()[0].dict.set(PDFName.of('AP'), ctx.obj({ N: sigAp }));
  const inner = ctx.register(ctx.stream('q (NESTEDSECRET) Tj Q', { Type: 'XObject', Subtype: 'Form', BBox: [0, 0, 100, 20] }));
  const outer = ctx.register(
    ctx.stream('q /Fm0 Do Q', { Type: 'XObject', Subtype: 'Form', BBox: [0, 0, 100, 20], Resources: { XObject: { Fm0: inner } } }),
  );
  raw.getTextField('Nested').acroField.getWidgets()[0].dict.set(PDFName.of('AP'), ctx.obj({ N: outer }));
  raw.acroForm.dict.set(PDFName.of('DA'), PDFString.of('/Helv 12 Tf 0 g'));
  if (opts.xfa) {
    raw.acroForm.dict.set(PDFName.of('XFA'), again.context.obj([PDFString.of('x'), PDFString.of('y')]));
  }
  return again.save({ updateFieldAppearances: false });
}
const ACRO_FIELDS: F[] = [
  { key: 'name', pdf: 'Name' },
  { key: 'org', pdf: 'Org' },
  { key: 'agree', pdf: 'Agree', type: 'checkbox' },
  { key: 'sig', pdf: 'Sig1', type: 'signature' },
];

async function overlayTemplate(over: { rotate?: boolean; cropBox?: boolean; withField?: boolean; pages?: number; xobject?: boolean } = {}) {
  const doc = await PDFDocument.create();
  for (let i = 0; i < (over.pages ?? 1); i++) doc.addPage([400, 600]);
  if (over.rotate) doc.getPage(0).setRotation(degrees(90));
  if (over.cropBox) doc.getPage(0).setCropBox(10, 10, 300, 500);
  if (over.xobject) {
    // a static form XObject whose own font is reachable only through the stream's dictionary
    const ctx = doc.context;
    const font = ctx.register(ctx.obj({ Type: 'Font', Subtype: 'Type1', BaseFont: 'Courier' }));
    const fm = ctx.register(
      ctx.stream('BT /F1 9 Tf 0 0 Td (static) Tj ET', {
        Type: 'XObject', Subtype: 'Form', BBox: [0, 0, 100, 20], Resources: { Font: { F1: font } },
      }),
    );
    doc.getPage(0).node.setXObject(PDFName.of('Fm0'), fm);
    doc.getPage(0).node.addContentStream(ctx.register(ctx.stream('q 1 0 0 1 300 500 cm /Fm0 Do Q')));
  }
  if (over.withField) {
    const f = doc.getForm().createTextField('Stray');
    f.addToPage(doc.getPage(0), { x: 1, y: 1, width: 10, height: 10 });
  }
  return doc.save();
}
const R = (x: number, y: number, w: number, h: number) => ({ x, y, w, h });

async function fails(p: Promise<unknown>, code: string) {
  const e = await p.then(
    () => null,
    (x: unknown) => x,
  );
  expect(e).toBeInstanceOf(FormFillError);
  expect((e as FormFillError).code).toBe(code);
  expect((e as FormFillError).message).toBe(code);
}

// ---------- tests ----------
describe('fillForm: acroform', () => {
  it('draft: fills text and checkbox, marks every page, clears pre-typed values, removes signatures, leaks nothing', async () => {
    const tpl = await acroTemplate();
    const map = mapFor(tpl, 'acroform', ACRO_FIELDS);
    const { pdf, unfilled } = await fillForm(tpl, map, { name: 'Ada Lovelace', org: null, agree: 'true', sig: null }, { draft: true });
    expect(unfilled).toEqual([
      { field_key: 'org', reason: 'missing_value' },
      { field_key: 'sig', reason: 'signature_not_filled' },
    ]);

    const form = (await PDFDocument.load(pdf)).getForm();
    expect(form.getTextField('Name').getText()).toBe('Ada Lovelace');
    expect(form.getCheckBox('Agree').isChecked()).toBe(true);
    // pre-typed, with no resolved value: empty
    expect(form.getTextField('Org').getText() ?? '').toBe('');
    expect(form.getDropdown('Pick').getSelected()).toEqual([]);
    expect(form.getRadioGroup('Rad').getSelected()).toBeUndefined();
    expect(form.getFields().some((f) => f instanceof PDFSignature)).toBe(false);
    expect(form.getFields().length).toBeGreaterThan(0); // draft is not flattened
    expect(await dictsWithKey(pdf, ['DV', 'RV'])).toBe(0);
    const all = await everything(pdf);
    for (const secret of ['SECRETPRE', 'SECRETDV', 'ORGPRE', 'SECRETRV']) expect(leaks(all, secret)).toBe(false);
    expect(await pageText(pdf)).toContain('DRAFT: not reviewed');
  });

  it('final: flattens (no field remains, signature included), prints each text value, no draft mark, leaks nothing', async () => {
    const tpl = await acroTemplate();
    const map = mapFor(tpl, 'acroform', ACRO_FIELDS);
    const { pdf } = await fillForm(tpl, map, { name: 'Ada Lovelace', org: 'Queen Mary', agree: 'false', sig: null }, { draft: false });
    expect((await PDFDocument.load(pdf)).getForm().getFields()).toHaveLength(0);
    const text = await pageText(pdf);
    expect(text).toContain('Ada Lovelace');
    expect(text).toContain('Queen Mary');
    expect(text).not.toContain('DRAFT');
    const all = await everything(pdf);
    for (const secret of ['SECRETPRE', 'SECRETDV', 'ORGPRE', 'SECRETRV']) expect(leaks(all, secret)).toBe(false);
  });

  it('an inherited parent /V, a signature\'s own parts and a nested form XObject leave no trace, draft or final', async () => {
    const tpl = await acroTemplate();
    const map = mapFor(tpl, 'acroform', [
      { key: 'grp', pdf: 'grp.name' },
      { key: 'nested', pdf: 'Nested' },
      { key: 'sig', pdf: 'Sig1', type: 'signature' },
    ]);
    for (const draft of [true, false]) {
      const { pdf } = await fillForm(tpl, map, {}, { draft });
      const all = await everything(pdf);
      for (const secret of ['PARENTSECRET', 'SIGNAMESECRET', 'SIGAPSECRET', 'NESTEDSECRET']) {
        expect({ draft, secret, leaked: leaks(all, secret) }).toEqual({ draft, secret, leaked: false });
      }
      expect(await pageText(pdf)).not.toContain('PARENTSECRET');
      if (draft) expect((await PDFDocument.load(pdf)).getForm().getTextField('grp.name').getText() ?? '').toBe('');
    }
  });

  it('leaves no dangling reference in the draft or the final, overlay or acroform', async () => {
    const tpl = await acroTemplate();
    const map = mapFor(tpl, 'acroform', ACRO_FIELDS);
    for (const draft of [true, false]) {
      expect(await danglingRefs((await fillForm(tpl, map, { name: 'Ada', org: 'x', agree: 'true' }, { draft })).pdf)).toBe(0);
    }
    const ov = await overlayTemplate({ xobject: true });
    expect(await danglingRefs((await fillForm(ov, mapFor(ov, 'overlay', [{ key: 'a', rect: R(20, 20, 50, 20) }]), { a: 'x' }, { draft: true })).pdf)).toBe(0);
  });

  it('a widget /DA with no Tf falls through to the field /DA', async () => {
    const tpl = await acroTemplate();
    const map = mapFor(tpl, 'acroform', [{ key: 'w', pdf: 'WidgetNoTf' }]);
    // 60pt box; 'Ada Lovelace' is 72pt wide at the field's 12pt, 36pt at the 6pt default
    expect((await fillForm(tpl, map, { w: 'Ada Lovelace' }, { draft: true })).unfilled).toEqual([{ field_key: 'w', reason: 'too_long' }]);
  });

  it('a pre-typed value survives nowhere when the filled field gets a different value, draft or final', async () => {
    const tpl = await acroTemplate();
    const map = mapFor(tpl, 'acroform', ACRO_FIELDS);
    for (const draft of [true, false]) {
      const { pdf } = await fillForm(tpl, map, { name: 'Ada', org: 'Org', agree: 'true', sig: null }, { draft });
      expect(leaks(await everything(pdf), 'SECRETPRE')).toBe(false);
    }
  });

  it('a checkbox ticks on "true" and stays unticked, counted as filled, on "false"', async () => {
    const tpl = await acroTemplate();
    const map = mapFor(tpl, 'acroform', [{ key: 'agree', pdf: 'Agree', type: 'checkbox' }]);
    const on = await fillForm(tpl, map, { agree: 'true' }, { draft: true });
    const off = await fillForm(tpl, map, { agree: 'false' }, { draft: true });
    expect((await PDFDocument.load(on.pdf)).getForm().getCheckBox('Agree').isChecked()).toBe(true);
    expect((await PDFDocument.load(off.pdf)).getForm().getCheckBox('Agree').isChecked()).toBe(false);
    expect(off.unfilled).toEqual([]);
  });

  it('does not change the bytes it was given', async () => {
    const tpl = await acroTemplate();
    const copy = tpl.slice();
    await fillForm(tpl, mapFor(tpl, 'acroform', ACRO_FIELDS), { name: 'x' }, { draft: false });
    expect(Buffer.from(tpl).equals(Buffer.from(copy))).toBe(true);
  });

  it('too_long: maximum length, narrow field at the default size, and an explicit /DA size', async () => {
    const tpl = await acroTemplate();
    const map = mapFor(tpl, 'acroform', [
      { key: 'city', pdf: 'City' },
      { key: 'narrow', pdf: 'Narrow' },
      { key: 'sized', pdf: 'Sized' },
      { key: 'auto', pdf: 'Auto' },
      { key: 'wdg', pdf: 'WidgetDa' },
      { key: 'fda', pdf: 'FormDa' },
      { key: 'fbf', pdf: 'FieldBeatsForm' },
    ]);
    const { unfilled } = await fillForm(
      tpl,
      map,
      { city: 'abcdef', narrow: 'Ada Lovelace', sized: 'Ada Lovelace', auto: 'Ada Lovelace', wdg: 'Ada Lovelace', fda: 'Ada Lovelace', fbf: 'Ada Lovelace' },
      { draft: true },
    );
    // 'Ada Lovelace' is 36pt wide at 6pt and 72pt at 12pt. City: 6 characters > 5. Narrow (20pt wide, size 0 means 6): too wide.
    // Sized (60pt box, 12pt): too wide. Auto (size 0 means 6): fits. WidgetDa: widget says 12, field says 6: too wide.
    // FormDa: no field /DA, form says 12: too wide. FieldBeatsForm: field says 6, form says 12: fits.
    expect(unfilled).toEqual([
      { field_key: 'city', reason: 'too_long' },
      { field_key: 'narrow', reason: 'too_long' },
      { field_key: 'sized', reason: 'too_long' },
      { field_key: 'wdg', reason: 'too_long' },
      { field_key: 'fda', reason: 'too_long' },
    ]);
    const ok = await fillForm(tpl, map, { city: 'abcde', narrow: 'Hi', sized: 'Ada', auto: 'Ada Lovelace', wdg: 'Ada', fda: 'Ada', fbf: 'Ada Lovelace' }, { draft: true });
    expect(ok.unfilled).toEqual([]);
  });

  it('a multiline field with auto font size prints at a readable size, not at the box height', async () => {
    const tpl = await acroTemplate();
    const map = mapFor(tpl, 'acroform', [{ key: 'multi', pdf: 'Multi' }]);
    const { pdf, unfilled } = await fillForm(tpl, map, { multi: 'Hello world' }, { draft: false });
    expect(unfilled).toEqual([]);
    const hello = (await pageItems(pdf)).filter((i) => i.s.includes('Hello'));
    expect(hello.length).toBeGreaterThan(0);
    expect(Math.max(...hello.map((i) => i.h))).toBeLessThanOrEqual(12);
  });

  it('a multiline field whose widget carries the auto size prints at a readable size too', async () => {
    const tpl = await acroTemplate();
    const map = mapFor(tpl, 'acroform', [{ key: 'm', pdf: 'MultiW' }]);
    const { pdf } = await fillForm(tpl, map, { m: 'Hello world' }, { draft: false });
    const hello = (await pageItems(pdf)).filter((i) => i.s.includes('Hello'));
    expect(hello.length).toBeGreaterThan(0);
    expect(Math.max(...hello.map((i) => i.h))).toBeLessThanOrEqual(12);
  });

  it('the draft mark is centred on the visible page, crop box offset included', async () => {
    const doc = await PDFDocument.create();
    const page = doc.addPage([400, 600]);
    page.setCropBox(20, 40, 300, 500);
    doc.getForm().createTextField('T').addToPage(page, { x: 30, y: 60, width: 100, height: 20 });
    const tpl = await doc.save();
    const { pdf } = await fillForm(tpl, mapFor(tpl, 'acroform', [{ key: 't', pdf: 'T' }]), { t: 'x' }, { draft: true });
    const mark = (await pageItems(pdf)).find((i) => i.s.includes('DRAFT'))!;
    // text 48pt Helvetica, width w, height 0.7 * 48; turned 45 degrees about its bottom-left corner
    const w = (await (await PDFDocument.create()).embedFont('Helvetica')).widthOfTextAtSize('DRAFT: not reviewed', 48);
    const c = Math.SQRT1_2;
    const cx = mark.x + (w / 2) * c - ((48 * 0.7) / 2) * c;
    const cy = mark.y + (w / 2) * c + ((48 * 0.7) / 2) * c;
    expect(cx).toBeCloseTo(20 + 300 / 2, 0);
    expect(cy).toBeCloseTo(40 + 500 / 2, 0);
  });

  // Multi and MultiW are 60 x 60 multiline boxes at the auto size, which prints at 10pt: 58pt of text height, 55.6pt wide
  // per 'aaaaaaaaaa', 11.1pt per line. Five such lines fit, six do not.
  it('multiline: five lines fit, six lines are too_long', async () => {
    const tpl = await acroTemplate();
    const map = mapFor(tpl, 'acroform', [{ key: 'multi', pdf: 'Multi' }]);
    const ten = 'aaaaaaaaaa ';
    expect((await fillForm(tpl, map, { multi: ten.repeat(5) }, { draft: true })).unfilled).toEqual([]);
    expect((await fillForm(tpl, map, { multi: ten.repeat(6) }, { draft: true })).unfilled).toEqual([{ field_key: 'multi', reason: 'too_long' }]);
  });

  it('multiline: a word wider than the box is too_long, on a field and on a widget that carries the auto size', async () => {
    const tpl = await acroTemplate();
    const map = mapFor(tpl, 'acroform', [
      { key: 'multi', pdf: 'Multi' },
      { key: 'm', pdf: 'MultiW' },
    ]);
    const { unfilled } = await fillForm(tpl, map, { multi: 'M'.repeat(200), m: 'M'.repeat(200) }, { draft: true });
    expect(unfilled).toEqual([
      { field_key: 'multi', reason: 'too_long' },
      { field_key: 'm', reason: 'too_long' },
    ]);
  });

  it('multiline: the last line keeps room for its descenders (g, y, p) inside the box', async () => {
    const doc = await PDFDocument.create();
    doc.getForm().createTextField('Tall').addToPage(doc.addPage([400, 600]), { x: 10, y: 10, width: 60, height: 60 });
    doc.getForm().getTextField('Tall').enableMultiline();
    const again = await PDFDocument.load(await doc.save());
    again.getForm().getTextField('Tall').acroField.dict.set(PDFName.of('DA'), PDFString.of('/Helv 10.5 Tf 0 g'));
    // no border, like the real HKCORL form: text is laid out 1pt in from the widget edge
    again.getForm().getTextField('Tall').acroField.getWidgets()[0].dict.set(PDFName.of('BS'), again.context.obj({ W: 0 }));
    const tpl = await again.save();
    const map = mapFor(tpl, 'acroform', [{ key: 'tall', pdf: 'Tall' }]);
    // pdf-lib makes this widget 61pt tall (it adds the default border when the field is placed). At 10.5pt a line is
    // 11.655pt: five lines are 58.3pt of the 59pt of text height, so the last baseline sits 1.7pt above the widget's
    // bottom edge and its 2.2pt descender would be cut off. Four lines leave plenty of room.
    const line = 'aaaaaaa ';
    expect((await fillForm(tpl, map, { tall: line.repeat(4) }, { draft: true })).unfilled).toEqual([]);
    expect((await fillForm(tpl, map, { tall: line.repeat(5) }, { draft: true })).unfilled).toEqual([{ field_key: 'tall', reason: 'too_long' }]);
  });

  it('multiline: an explicit /DA size is the size that is measured, not the 10pt default', async () => {
    const doc = await PDFDocument.create();
    doc.getForm().createTextField('Big').addToPage(doc.addPage([400, 600]), { x: 10, y: 10, width: 60, height: 60 });
    doc.getForm().getTextField('Big').enableMultiline();
    const again = await PDFDocument.load(await doc.save());
    again.getForm().getTextField('Big').acroField.dict.set(PDFName.of('DA'), PDFString.of('/Helv 12 Tf 0 g'));
    const tpl = await again.save();
    const map = mapFor(tpl, 'acroform', [{ key: 'big', pdf: 'Big' }]);
    // five lines of 'aaaaaaa' (one word per line) fit at 10pt: 5 x 11.1 = 55.5 high; at 12pt they are 5 x 13.3 = 66.6 high
    const text = 'aaaaaaa '.repeat(5);
    expect((await fillForm(tpl, map, { big: text }, { draft: true })).unfilled).toEqual([{ field_key: 'big', reason: 'too_long' }]);
  });

  it('field_not_found: unknown name, text field typed as checkbox, checkbox typed as text, dropdown typed as text', async () => {
    const tpl = await acroTemplate();
    const map = mapFor(tpl, 'acroform', [
      { key: 'a', pdf: 'Nope' },
      { key: 'b', pdf: 'Name', type: 'checkbox' },
      { key: 'c', pdf: 'Agree', type: 'text' },
      { key: 'd', pdf: 'Pick', type: 'date' },
      { key: 'e', pdf: 'Org', type: 'number' },
    ]);
    const { unfilled } = await fillForm(tpl, map, { a: 'x', b: 'true', c: 'x', d: 'x', e: '1' }, { draft: true });
    expect(unfilled).toEqual([
      { field_key: 'a', reason: 'field_not_found' },
      { field_key: 'b', reason: 'field_not_found' },
      { field_key: 'c', reason: 'field_not_found' },
      { field_key: 'd', reason: 'field_not_found' },
    ]);
  });
});

describe('fillForm: overlay', () => {
  const rects = {
    name: R(20, 500, 200, 20),
    when: R(20, 460, 100, 20),
    qty: R(20, 420, 60, 20),
    yes: R(20, 380, 16, 16),
    no: R(60, 380, 16, 16),
    long: R(20, 340, 100, 14),
    sig: R(20, 300, 100, 30),
    p2: R(20, 200, 150, 20),
  };
  const fields: F[] = [
    { key: 'name', rect: rects.name },
    { key: 'when', rect: rects.when, type: 'date' },
    { key: 'qty', rect: rects.qty, type: 'number' },
    { key: 'yes', rect: rects.yes, type: 'checkbox' },
    { key: 'no', rect: rects.no, type: 'checkbox' },
    { key: 'long', rect: rects.long },
    { key: 'sig', rect: rects.sig, type: 'signature' },
    { key: 'p2', rect: rects.p2, page: 2 },
  ];

  it('final: text read back inside every filled rectangle equals the expected value (fill_exact_match = 1.0)', async () => {
    const tpl = await overlayTemplate({ pages: 2 });
    const map = mapFor(tpl, 'overlay', fields, 2);
    const values = {
      name: 'Ada\r\nLovelace', // run of line breaks becomes one space
      when: '11/03/2026',
      qty: '42',
      yes: 'true',
      no: 'false',
      long: 'A fairly long organisation name',
      sig: 'ignored',
      p2: '  Page two  ',
    };
    const expected: Record<string, string> = {
      name: 'Ada Lovelace',
      when: '11/03/2026',
      qty: '42',
      yes: 'X',
      no: '',
      long: 'A fairly long organisation name',
      p2: 'Page two',
    };
    const { pdf, unfilled } = await fillForm(tpl, map, values, { draft: false });
    expect(unfilled).toEqual([{ field_key: 'sig', reason: 'signature_not_filled' }]);
    const items = await pageItems(pdf);
    expect(await pageText(pdf)).not.toContain('DRAFT');
    let filled = 0;
    let exact = 0;
    for (const f of fields) {
      if (f.key === 'sig') continue;
      const r = f.rect!;
      const inside = items
        .filter((i) => i.page === (f.page ?? 1) && i.x >= r.x && i.x <= r.x + r.w && i.y >= r.y && i.y <= r.y + r.h)
        .sort((a, b) => a.x - b.x)
        .map((i) => i.s)
        .join('')
        .trim();
      filled++;
      if (inside === expected[f.key]) exact++;
      else expect({ key: f.key, inside }).toEqual({ key: f.key, inside: expected[f.key] });
    }
    expect(exact / filled).toBe(1);
  });

  it('draft: marks every page and prints the values', async () => {
    const tpl = await overlayTemplate({ pages: 2 });
    const { pdf } = await fillForm(tpl, mapFor(tpl, 'overlay', fields, 2), { name: 'Ada' }, { draft: true });
    const items = await pageItems(pdf);
    for (const p of [1, 2]) expect(items.some((i) => i.page === p && i.s.includes('DRAFT: not reviewed'))).toBe(true);
    expect(items.some((i) => i.s === 'Ada')).toBe(true);
  });

  it('shrinks the text down to 6pt before giving up: too_long when 6pt is still too wide or the box is under 6pt tall', async () => {
    const tpl = await overlayTemplate();
    const map = mapFor(tpl, 'overlay', [
      { key: 'fits_small', rect: R(20, 500, 100, 20) },
      { key: 'too_wide', rect: R(20, 460, 100, 20) },
      { key: 'too_short', rect: R(20, 420, 200, 5) }, // under 6pt tall: 6pt text cannot sit in it
      { key: 'short_row', rect: R(20, 340, 200, 8) }, // 0.7 * 8 = 5.6pt < 6, but a real form row: prints at 6pt
      // 24 'x' are 72pt wide at exactly 6pt and 78pt at 6.5pt; the box leaves 74pt: it fits only at 6.0
      { key: 'edge', rect: R(20, 380, 76, 20) },
    ]);
    const { unfilled, pdf } = await fillForm(
      tpl,
      map,
      { fits_small: 'x'.repeat(24), too_wide: 'x'.repeat(60), too_short: 'ok', short_row: 'Education Committee', edge: 'x'.repeat(24) },
      { draft: false },
    );
    expect(unfilled).toEqual([
      { field_key: 'too_wide', reason: 'too_long' },
      { field_key: 'too_short', reason: 'too_long' },
    ]);
    expect(await pageText(pdf)).toContain('x'.repeat(24));
    expect(await pageText(pdf)).toContain('Education Committee');
  });

  it('a field with no value, a condition not met, a Chinese name, or an invalid checkbox value is reported, in the first matching reason', async () => {
    const tpl = await overlayTemplate();
    const map = mapFor(tpl, 'overlay', [
      { key: 'gate', rect: R(20, 560, 100, 20) },
      { key: 'blank', rect: R(20, 520, 100, 20) },
      { key: 'cond', rect: R(20, 480, 100, 20), cond: { field_key: 'gate', equals: 'yes' } },
      { key: 'cond_blank', rect: R(20, 440, 100, 20), cond: { field_key: 'gate', equals: 'yes' } },
      { key: 'zh', rect: R(20, 400, 100, 20) },
      { key: 'box', rect: R(20, 360, 16, 16), type: 'checkbox' },
      { key: 'sig_cond', rect: R(20, 320, 50, 20), type: 'signature', cond: { field_key: 'gate', equals: 'yes' } },
      { key: 'cond_zh', rect: R(20, 280, 100, 20), cond: { field_key: 'gate', equals: 'yes' } },
    ]);
    const { unfilled } = await fillForm(
      tpl,
      map,
      { gate: ' no\n', blank: ' \r\n\t ', cond: 'x', cond_blank: null, zh: '陳大文', box: 'maybe', sig_cond: 'x', cond_zh: '陳' },
      { draft: false },
    );
    expect(unfilled).toEqual([
      { field_key: 'blank', reason: 'missing_value' },
      { field_key: 'cond', reason: 'condition_not_met' },
      { field_key: 'cond_blank', reason: 'condition_not_met' },
      { field_key: 'zh', reason: 'unsupported_characters' },
      { field_key: 'box', reason: 'invalid_value' },
      { field_key: 'sig_cond', reason: 'signature_not_filled' },
      { field_key: 'cond_zh', reason: 'condition_not_met' },
    ]);
  });

  it('a condition is met on the normalised value of the field it names, one level only', async () => {
    const tpl = await overlayTemplate();
    const map = mapFor(tpl, 'overlay', [
      { key: 'gate', rect: R(20, 560, 100, 20) },
      { key: 'child', rect: R(20, 520, 100, 20), cond: { field_key: 'gate', equals: 'yes' } },
      { key: 'grandchild', rect: R(20, 480, 100, 20), cond: { field_key: 'child', equals: 'ok' } },
    ]);
    const { unfilled } = await fillForm(tpl, map, { gate: ' yes\r\n', child: 'ok', grandchild: 'deep' }, { draft: false });
    expect(unfilled).toEqual([]);
  });

  it('reads values through own keys only', async () => {
    const tpl = await overlayTemplate();
    const map = mapFor(tpl, 'overlay', [{ key: 'constructor', rect: R(20, 500, 100, 20) }]);
    const { unfilled } = await fillForm(tpl, map, {}, { draft: false });
    expect(unfilled).toEqual([{ field_key: 'constructor', reason: 'missing_value' }]);
  });
});

describe('fillForm: template checks', () => {
  it('template_mismatch: the bytes do not match the map hash', async () => {
    const tpl = await acroTemplate();
    const map = { ...mapFor(tpl, 'acroform', ACRO_FIELDS), template_sha256: 'b'.repeat(64) };
    await fails(fillForm(tpl, map, {}, { draft: true }), 'template_mismatch');
  });
  it('template_mismatch: the page count differs', async () => {
    const tpl = await acroTemplate();
    await fails(fillForm(tpl, mapFor(tpl, 'acroform', ACRO_FIELDS, 2), {}, { draft: true }), 'template_mismatch');
  });
  it('unreadable_template: not a PDF, and an encrypted PDF', async () => {
    const junk = new TextEncoder().encode('not a pdf at all');
    await fails(fillForm(junk, mapFor(junk, 'acroform', ACRO_FIELDS), {}, { draft: true }), 'unreadable_template');
    const doc = await PDFDocument.create();
    doc.addPage();
    const ctx = doc.context;
    const enc = ctx.register(
      ctx.obj({
        Filter: 'Standard',
        V: 1,
        R: 2,
        O: PDFHexString.of('00'.repeat(32)),
        U: PDFHexString.of('00'.repeat(32)),
        P: -4,
      }),
    );
    ctx.trailerInfo.Encrypt = enc as PDFRef;
    const encrypted = await doc.save();
    await fails(fillForm(encrypted, mapFor(encrypted, 'overlay', [{ key: 'a', rect: R(1, 1, 5, 5) }]), {}, { draft: true }), 'unreadable_template');
  });
  it('unsupported_template: an XFA form', async () => {
    const tpl = await acroTemplate({ xfa: true });
    await fails(fillForm(tpl, mapFor(tpl, 'acroform', ACRO_FIELDS), {}, { draft: true }), 'unsupported_template');
  });
  it.each([
    ['a form field in the template', { withField: true }],
    ['a rotated page', { rotate: true }],
    ['a crop box that does not start at the origin', { cropBox: true }],
  ])('unsupported_template: overlay with %s', async (_n, over) => {
    const tpl = await overlayTemplate(over);
    await fails(fillForm(tpl, mapFor(tpl, 'overlay', [{ key: 'a', rect: R(20, 20, 50, 20) }]), { a: 'x' }, { draft: true }), 'unsupported_template');
  });
  it('unsupported_template: an overlay rectangle outside the page', async () => {
    const tpl = await overlayTemplate();
    for (const rect of [R(380, 20, 50, 20), R(20, 590, 50, 20)]) {
      await fails(fillForm(tpl, mapFor(tpl, 'overlay', [{ key: 'a', rect }]), { a: 'x' }, { draft: true }), 'unsupported_template');
    }
  });
  it('overlay checks only the pages a field uses', async () => {
    const tpl = await overlayTemplate({ pages: 2 });
    const doc = await PDFDocument.load(tpl);
    doc.getPage(1).setRotation(degrees(90));
    const bytes = await doc.save();
    const { unfilled } = await fillForm(bytes, mapFor(bytes, 'overlay', [{ key: 'a', rect: R(20, 20, 50, 20) }], 2), { a: 'x' }, { draft: false });
    expect(unfilled).toEqual([]);
  });
  it('exposes its version', () => {
    expect(FILL_ENGINE_VERSION).toBe('fill-v1');
  });
});
