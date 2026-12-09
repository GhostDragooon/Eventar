// B9-F3-A: fill a PDF template from an approved field map and resolved values. Plain code, no
// network, nothing logged; an error carries a code and never a value (no PII in messages).
import { createHash } from 'node:crypto';
import {
  PDFCheckBox,
  PDFDict,
  PDFDocument,
  PDFDropdown,
  PDFHexString,
  PDFName,
  PDFOptionList,
  PDFRadioGroup,
  PDFArray,
  PDFRef,
  PDFStream,
  PDFSignature,
  PDFString,
  PDFTextField,
  StandardFonts,
  degrees,
  grayscale,
  layoutMultilineText,
  type PDFField,
  type PDFFont,
  type PDFObject,
  type PDFPage,
  type PDFWidgetAnnotation,
  type TextAlignment,
} from '@cantoo/pdf-lib';
import type { FormMap } from './valueSources';

export const FILL_ENGINE_VERSION = 'fill-v1';

export type UnfilledReason =
  | 'missing_value'
  | 'condition_not_met'
  | 'unsupported_characters'
  | 'field_not_found'
  | 'too_long'
  | 'invalid_value'
  | 'signature_not_filled';

export class FormFillError extends Error {
  constructor(readonly code: 'template_mismatch' | 'unreadable_template' | 'unsupported_template') {
    super(code);
  }
}

type Rect = { x: number; y: number; w: number; h: number };
const AUTO_SIZE = 6; // /DA size 0 or absent means "auto"; 6pt is the smallest size this engine prints
const MULTILINE_SIZE = 10; // ponytail: fixed size for an auto-size multiline field; fit it to the box when a template needs it
const WATERMARK = 'DRAFT: not reviewed';

const normalise = (v: string | null | undefined): string | null =>
  v == null ? null : v.replace(/[\r\n\t]+/g, ' ').trim();

// Delete every object nothing points to. A cleared field, a removed signature and a replaced appearance all leave
// the old objects (sample text, signature dictionary, nested form XObjects) in the context, and save() writes them.
function sweepUnreachable(doc: PDFDocument): void {
  const ctx = doc.context;
  const seen = new Set<string>();
  const stack: (PDFObject | undefined)[] = [ctx.trailerInfo.Root, ctx.trailerInfo.Info];
  while (stack.length) {
    const o = stack.pop();
    if (o instanceof PDFRef) {
      if (!seen.has(o.tag)) {
        seen.add(o.tag);
        stack.push(ctx.lookup(o));
      }
    } else if (o instanceof PDFDict) o.entries().forEach(([, v]) => stack.push(v));
    else if (o instanceof PDFArray) stack.push(...o.asArray());
    else if (o instanceof PDFStream) stack.push(o.dict);
  }
  for (const [ref] of [...ctx.enumerateIndirectObjects()]) if (!seen.has(ref.tag)) ctx.delete(ref);
}

// /DV and /RV can sit on the field or on a parent of it. A parent's /V is inherited by the field below it, and
// clearing the field does not remove it (the library removes only the field's own /V).
function dropDefaults(field: PDFField): void {
  let dict: PDFDict | undefined = field.acroField.dict;
  for (let i = 0; dict && i < 32; i++) {
    dict.delete(PDFName.of('DV'));
    dict.delete(PDFName.of('RV'));
    if (i > 0) dict.delete(PDFName.of('V'));
    dict = dict.lookupMaybe(PDFName.of('Parent'), PDFDict);
  }
}

// The size before Tf in the widget's /DA, else the field's, else the form's (the first one that has a Tf); 0 means auto.
function daFontSize(field: PDFTextField, formDa: string | undefined, widgetDa: string | undefined): number {
  for (const da of [widgetDa, field.acroField.getDefaultAppearance(), formDa]) {
    const m = da && /([\d.]+)\s+Tf/.exec(da);
    if (m) return Number(m[1]);
  }
  return 0;
}

// True when pdf-lib would draw `text` outside the widget: it lays the text out in the widget minus its border and 1pt
// of padding, wraps on spaces only, and keeps a word wider than the box on one line. The last line's descenders count:
// they hang below its baseline and the widget clips them at its bottom edge. Widget /MK rotation is ignored.
function multilineOverflows(text: string, font: PDFFont, size: number, alignment: TextAlignment, widget: PDFWidgetAnnotation): boolean {
  const inset = (widget.getBorderStyle()?.getWidth() ?? 0) + 1;
  const { width, height } = widget.getRectangle();
  const bounds = { x: inset, y: inset, width: width - inset * 2, height: height - inset * 2 };
  const { lines, lineHeight } = layoutMultilineText(text, { alignment, fontSize: size, font, bounds });
  const descent = font.heightAtSize(size) - font.heightAtSize(size, { descender: false });
  return lines.length * lineHeight + descent > height - inset || lines.some((l) => l.width > bounds.width);
}

function stampDraft(page: PDFPage, font: PDFFont): void {
  const size = 48;
  const w = font.widthOfTextAtSize(WATERMARK, size);
  const h = size * 0.7;
  const box = page.getCropBox();
  const c = Math.SQRT1_2; // cos 45deg = sin 45deg
  // Rotation turns about the text's bottom-left corner, so start from the point that puts the middle at the page centre.
  page.drawText(WATERMARK, {
    x: box.x + box.width / 2 - (w / 2) * c + (h / 2) * c,
    y: box.y + box.height / 2 - (w / 2) * c - (h / 2) * c,
    size,
    font,
    color: grayscale(0.5),
    opacity: 0.3,
    rotate: degrees(45),
  });
}

/**
 * Fills the template from the resolved `values`.
 *
 * - It does NOT check approval. The F6 caller must build `map` and `bodyId` on the server from one approved
 *   `form_templates` row, never from client input, and must parse a stored map with `FormMapSchema` first.
 * - `draft: true` is the review copy (a DRAFT mark on every page, fields stay editable): never hand it over as the
 *   final. `draft: false` only after the attendee approved the values on screen. Both outputs are for that attendee only.
 * - `unfilled` lists every field left blank and why, in map order. It does not say whether the field was `required`
 *   (join on the map), and a signature field is always listed (`signature_not_filled`): the final PDF is signed on paper
 *   or with an image, and every signature field is removed from it.
 * - In acroform mode every field of the template that holds a value is cleared, mapped or not (R3.9 item 11): a
 *   read-only printed text, a dropdown or a radio group that is not in the map comes out blank and is not reported.
 * - A `FormFillError` carries only a code. Other library errors may escape as plain `Error`s, and pdf-lib itself can
 *   `console.error` while removing a signature field; neither carries an attendee value.
 */
export async function fillForm(
  templateBytes: Uint8Array,
  map: FormMap,
  values: Record<string, string | null>,
  opts: { draft: boolean },
): Promise<{ pdf: Uint8Array; unfilled: { field_key: string; reason: UnfilledReason }[] }> {
  if (createHash('sha256').update(templateBytes).digest('hex') !== map.template_sha256) {
    throw new FormFillError('template_mismatch');
  }
  let doc: PDFDocument;
  try {
    doc = await PDFDocument.load(templateBytes); // an encrypted file throws here
  } catch {
    throw new FormFillError('unreadable_template');
  }
  if (doc.getPageCount() !== map.page_count) throw new FormFillError('template_mismatch');

  // Keep this check before any getForm(): pdf-lib strips XFA the first time the form is touched.
  const acro = doc.catalog.lookupMaybe(PDFName.of('AcroForm'), PDFDict);
  if (acro?.has(PDFName.of('XFA'))) throw new FormFillError('unsupported_template');

  const overlay = map.fill_method === 'overlay';
  if (overlay) {
    if (acro && doc.getForm().getFields().length > 0) throw new FormFillError('unsupported_template');
    // ponytail: no crop-box or rotation transform; add one when a real template needs it.
    for (const p of new Set(map.fields.map((f) => f.page))) {
      const page = doc.getPage(p - 1);
      const box = page.getCropBox();
      if (page.getRotation().angle % 360 !== 0 || box.x !== 0 || box.y !== 0) throw new FormFillError('unsupported_template');
    }
    for (const f of map.fields) {
      const box = doc.getPage(f.page - 1).getCropBox();
      const r = f.rect;
      if (r && (r.x + r.w > box.width || r.y + r.h > box.height)) throw new FormFillError('unsupported_template');
    }
  }

  const font = await doc.embedFont(StandardFonts.Helvetica);
  const charset = new Set(font.getCharacterSet());
  const form = doc.getForm();

  if (!overlay) {
    // No selected or typed value in the template may survive into a submission.
    for (const field of form.getFields()) {
      if (field instanceof PDFSignature) {
        form.removeField(field);
        continue;
      }
      if (field instanceof PDFTextField) field.setText(undefined);
      else if (field instanceof PDFDropdown || field instanceof PDFOptionList || field instanceof PDFRadioGroup) field.clear();
      else if (field instanceof PDFCheckBox) field.uncheck();
      dropDefaults(field);
    }
  }

  const formDa = acro?.lookupMaybe(PDFName.of('DA'), PDFString, PDFHexString)?.decodeText();
  const byName = new Map(form.getFields().map((f) => [f.getName(), f]));
  const valueOf = (key: string) => (Object.hasOwn(values, key) ? normalise(values[key]) : null);
  const unfilled: { field_key: string; reason: UnfilledReason }[] = [];

  for (const f of map.fields) {
    const skip = (reason: UnfilledReason) => void unfilled.push({ field_key: f.field_key, reason });
    if (f.field_type === 'signature') {
      skip('signature_not_filled');
      continue;
    }
    if (f.condition && valueOf(f.condition.field_key) !== f.condition.equals) {
      skip('condition_not_met');
      continue;
    }
    const text = valueOf(f.field_key);
    if (!text) {
      skip('missing_value');
      continue;
    }
    if ([...text].some((ch) => !charset.has(ch.codePointAt(0)!))) {
      skip('unsupported_characters');
      continue;
    }
    const checkbox = f.field_type === 'checkbox';
    let field: PDFField | undefined;
    if (!overlay) {
      field = byName.get(f.pdf_field_name ?? '');
      if (!(checkbox ? field instanceof PDFCheckBox : field instanceof PDFTextField)) {
        skip('field_not_found');
        continue;
      }
    }
    if (checkbox && text !== 'true' && text !== 'false') {
      skip('invalid_value');
      continue;
    }

    if (field instanceof PDFCheckBox) {
      if (text === 'true') field.check();
    } else if (field instanceof PDFTextField) {
      const max = field.getMaxLength();
      const multiline = field.isMultiline();
      const tooBig = field.acroField.getWidgets().some((w) => {
        const size = daFontSize(field, formDa, w.getDefaultAppearance());
        return multiline
          ? multilineOverflows(text, font, size || MULTILINE_SIZE, field.getAlignment(), w)
          : font.widthOfTextAtSize(text, size || AUTO_SIZE) > w.getRectangle().width - 2;
      });
      if ((max !== undefined && text.length > max) || tooBig) {
        skip('too_long');
        continue;
      }
      // Auto size on a multiline field makes pdf-lib print one huge, clipped word: give it a fixed size, on the field
      // and on every widget that carries its own /DA.
      if (multiline && field.acroField.getWidgets().every((w) => daFontSize(field, formDa, w.getDefaultAppearance()) === 0)) {
        const fix = (dict: PDFDict, da: string) => dict.set(PDFName.of('DA'), PDFString.of(da.replace(/[\d.]+(\s+Tf)/, `${MULTILINE_SIZE}$1`)));
        fix(field.acroField.dict, field.acroField.getDefaultAppearance() ?? formDa ?? '/Helv 0 Tf 0 g');
        for (const w of field.acroField.getWidgets()) {
          const own = w.getDefaultAppearance();
          if (own) fix(w.dict, own);
        }
      }
      field.setText(text);
    } else {
      const r = f.rect as Rect;
      const page = doc.getPage(f.page - 1);
      if (checkbox) {
        if (text === 'true') {
          const size = Math.min(r.w, r.h) * 0.8;
          page.drawText('X', {
            x: r.x + (r.w - font.widthOfTextAtSize('X', size)) / 2,
            y: r.y + (r.h - size * 0.7) / 2,
            size,
            font,
          });
        }
      } else {
        // A box at least AUTO_SIZE tall prints at AUTO_SIZE or more: a real form row is often 7 to 9pt, and h * 0.7 alone
        // would put every value in it below the floor and refuse it.
        let size = Math.max(AUTO_SIZE, Math.min(10, r.h * 0.7));
        while (font.widthOfTextAtSize(text, size) > r.w - 2 && size - 0.5 >= AUTO_SIZE) size -= 0.5;
        if (r.h < AUTO_SIZE || font.widthOfTextAtSize(text, size) > r.w - 2) {
          skip('too_long');
          continue;
        }
        page.drawText(text, { x: r.x + 1, y: r.y + (r.h - size * 0.7) / 2, size, font });
      }
    }
  }

  if (!overlay) form.updateFieldAppearances(font);
  if (opts.draft) for (const page of doc.getPages()) stampDraft(page, font);
  else if (!overlay) form.flatten();

  sweepUnreachable(doc);
  return { pdf: await doc.save(), unfilled };
}
