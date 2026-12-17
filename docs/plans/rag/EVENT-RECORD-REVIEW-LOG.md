# Event record v1: review log (2026-12-17)

Dev and user reviews ran once on `454d843a..eb9c6c07`. Fixed in the same change: whole-line list proof, exact-punctuation string proof, one speaker row per normalised name with first qualifications kept and a clash named, `record_fits_form` check (more days or speakers than the form holds), whitespace and control-character values refused (schema and `_value`), `retrace` re-reads every proposal span at run time.

## Logged, not fixed (no wrong value reaches the form)

1. Holdout `verified: false`: a 34-character-plus email wraps in the Email cell and its last character lands on page 2, so the render check cannot find the whole line. The value is read back correctly. Needs a character capacity per single-line field (measured by a render probe) or a wrap-tolerant render check. Decision for Ivan.
2. Capacity counts lines only. No character capacity, so a long title, email or objective line fails the render check with `[]` and "pages 3 against 2".
3. `measure_lines` counts the label paragraph: E01 capacity is 3 (render-proven: 3 objectives give 2 pages), but the fill adds a paragraph, so the form grows from 3 to 4 paragraphs.
4. An eligible session without a speaker leaves D-rows blank without a review entry; its hours still count.
5. Organiser-entered email and phone have no format check.
6. An invalid record writes a blank `filled.UNVERIFIED.docx`; the reason is only in `report.json` `dossier_keys.record`. stdout shows check names, not reasons or a next step.
7. Proposal reasons name the dossier key, not the record path, and give no action. A proposal `doc` must equal the `--source` basename and the error does not say so.
8. With `attachments: "none"`, H01/H02 also appear in `form_fields` flags as `dossier_value_missing`. With a list of attachments the engine ticks nothing and says nothing.
9. A year outside the rules still writes `filled.UNVERIFIED.docx` with the fields filled.
10. Day shows start..end while hours are the sum of eligible sessions (a non-eligible block between them). By design, tested.
11. Speakers are numbered in record order, not by date and time. An inverted span (`quote_start > quote_end`) gets a misleading reason. A mapping path to a non-fact raises `KeyError`.


## Update 2026-12-17

- Holdout email render false alarm and `measure_lines` counting the label paragraph: resolved by the position check and E01 capacity 2.
- E01 is `growable`: over capacity it fills only when the placement and pixel checks pass with one measured growth offset; otherwise it is refused (`growth_rejected: ...`) and re-rendered blank for review. J01/J02 are anchors and must stay on their page.
- Word render (docx2pdf 0.1.8) not run: Word stalls at 0/1 with no PDF, likely on a macOS dialog. Needs a person to clear it, then `placement` CLI on the Word blank render into a separate cell map.
