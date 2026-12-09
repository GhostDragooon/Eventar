# Handoff 2026-12-06: real-form test of the forms pipeline, multiline overflow fix

Prior handoffs: `handoff_20261130-b9-s2a-f1a.md`, `rag/B9-rulings-2-3-5.md`. Session task: Ivan asked to test the pipeline on a real form ("give you a real one and see how you handle"), then "fix defects first". Not a card; no hand-back file besides this one.

## §0 Ivan's action list

**Decide (recommendation first)**
1. **Newlines in a value are flattened to spaces** (`normalise`), so an address loses its line breaks with no signal. Recommend: keep it. One form box holds one value; the caller can join address lines with a comma.
2. **`too_long` names no limit.** The attendee gets a dead end (a 41-character email in the 196pt EMAIL box). Recommend: no engine change; F6 joins `unfilled` to the map rect and tells the attendee "this form box is too small, write this one by hand".
3. **Multiline fields never shrink; single-line and overlay fields shrink to 6pt.** A 41-character email is refused although it fits at about 8pt. Recommend: shrink an auto-size multiline field down to 6pt too (reverses F3-A deviation 1, the fixed 10pt). Not built.
4. **Two of my first findings were wrong and are retracted.** The `others` label comes from the PDF's own tooltip (`/TU`), not from a heuristic. The Python draft map failing the TypeScript `FormMapSchema` is by design: `register` sends the metadata separately and never sends `template_filename`. Nothing to decide; do not re-raise them.
5. **Gold maps (S2-D): skip for now.** A gold map only scores extraction (metrics are `advisory`). Build one when you have all three form kinds and are about to change the extractor. Still open from earlier: the Stage 3 go, R3.9 defaults, "delete them" (267 test bodies).

**Execute (only you), in order**
1. In Word, click **Enable Editing** on the two DOCX forms (HKCP is open in Protected View now), or export both yourself: File, Save As PDF, default names, into `scratch-demo/rag-forms/`. Scripted export failed in Protected View; removing the quarantine flag was denied by the safety classifier and I did not work around it.
2. Close the HKCP document in Word without saving. A lock file `~$CP CME Application Form (30 April 2024).docx` sits in `scratch-demo/rag-forms/` (gitignored) until you do.
3. Optional: `~/Downloads/CMECPD Guidelines 2026-28.pdf` may be the HKCP rule file S2-B needs. I never opened it. Copy it to `scratch-demo/rag-corpus/` if you want that card unblocked.

**Queued for Claude** (all need item 1 above or your go)
1. Flat-form (`overlay`) path on the two real DOCX-to-PDF forms: read grid pictures (`rag_api.forms.grid`), hand-write the `--spec`, `extract --fill-method overlay`, then `fillForm` in overlay mode. Overlay refuses a rotated page or a crop box not at (0,0); a real form may hit that.
2. `register` and approve on the HKCORL map against the LOCAL stack only (never Seoul), then fill from the stored map. Find out where staff change `field_type` and `value_source` after `register`. I did not check; `extract` sets every field to `attendee_entered` and every date blank to `text`.
3. Rulings 1 to 3 above, once decided.

**Other sessions**
- Peers have uncommitted `graphify-out/` and `.claude/skills/` changes. They are not mine; I left them.
- Nothing of mine is uncommitted except this file and `PROJECT_STATE.md` (see Closing).

## What was tested

Real form: `claim_form_for_cmecpd_accreditation_for_fellow_2025_new.pdf` (Hong Kong College of Otorhinolaryngologists, fillable, 1 page, 17 fields). Copies in `scratch-demo/rag-forms/` (gitignored, never commit). HKCORL is not a seeded body (`HKCP`, `MCHK`, `PTB`), so `body_short_name` would be `null`.

- `extract --fill-method acroform`: exit 0, 11 of 17 fields. The six radio groups (five survey rows, one attachment list) are skipped with `unsupported_field`. Labels are the PDF's own tooltips.
- `fillForm` draft and final on the extracted map (after stripping `template_filename`, `extraction_tool_version`, `label_text`, `needs_citation`): values land in the right boxes in the rendered PDF; signature removed and reported; Chinese reported `unsupported_characters`.
- DOCX forms (`HKCP CME Application Form (30 April 2024).docx`, `CME_Form_forFellows_Meetings.docx`, issuer HKCR): both flat, no content controls or form fields. They need a same-base-name PDF before any card can use them.

## What changed

Commit `b046b5e`, pushed to `origin/main` 2026-12-06 on Ivan's "push": `fix(forms): report too_long when a multiline field would clip text`.
- `lib/forms/fillPdf.ts`: new `multilineOverflows()`. Same bounds, wrapping and size pdf-lib uses to draw the field (widget minus border and 1pt padding; auto size is 10pt). Too tall, a word wider than the box, or the last line's descenders below the widget edge give `too_long`. It replaces the `ponytail:` ceiling "multiline overflow is not checked". 8 of the 11 fields on the real form are multiline, so the ceiling's own upgrade trigger fired.
- `lib/forms/fillPdf.test.ts`: the old "not checked (known ceiling)" test is replaced by four tests.
- `docs/plans/rag/B9-F3-A.md`: the stale "overflow is not checked" line now states the new rule and two known gaps.

Known gaps (in the doc line): the form-level `/DA` size is measured but pdf-lib auto-fits it, so a rare text may be refused that would fit; widget `/MK` rotation of 90 or 270 is ignored. Surviving mutant: the 1pt padding (a word up to 1pt too wide is refused) is untested at that boundary.

## Gates and evidence

- Verified by execution: `vitest run lib/forms` 96 of 96; `tsc --noEmit` 0; eslint on the two files clean; the descender test failed on the old check before the fix; five mutants killed (descender term twice, bounds term, width check, 10pt default); real-form fill rerun after the last edit; rendered PNGs viewed.
- Dev lens (everything-claude-code:code-reviewer) and user lens (general-purpose, ran the real form, viewed renders): separate agents. Dev lens: no blocker. User lens found the descender clip (fixed) and items 1 to 3 above (not fixed).
- NOT RUN: `next build`, `test:rls`, full unflagged vitest, pytest (no Python changed, no app code changed).
- Not verified: other widget border widths, forms with several widgets per field, non-Helvetica fonts.

## Next session prompt

"Read `docs/plans/handoff_20261206-b9-real-form-test-overflow-fix.md`. First ask Ivan whether Enable Editing is clicked or the two PDFs are in `scratch-demo/rag-forms/`. If yes, run the flat-form path (Queued item 1). Do not start Stage 3 or S2-D without his go. Local stack only."

Graph notes: repo graph rebuilt at `b046b5e` (12608 to 12617 nodes, INFERRED 225 unchanged). Vault graph: 928 to 929 nodes, 1606 to 1609 edges, INFERRED 144 unchanged; `cluster-only` re-clustered 64 to 60 communities and backed up the curated graph to `graphify-out/2026-12-06/` in the vault. The vault note for the earlier B9 rulings had a stale "uncommitted and not pushed" status line; it now says pushed 2026-12-04. This handoff and `PROJECT_STATE.md` are NOT committed (nobody asked); `scratch-demo/rag-forms/tools/` holds `fill-test.mts` and `hkcorl-map.json` for the next session (gitignored).

Closing: repo graph done (2026-12-06) · vault note done (/Users/ivan/Desktop/Eventar/20 — Roadmap/B9 Real-Form Test — Multiline Overflow Fix (2026-12-06).md) · vault graph done (2026-12-06)
