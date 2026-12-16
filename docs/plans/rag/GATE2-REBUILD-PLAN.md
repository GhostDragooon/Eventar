# Gate 2 rebuild plan: table chunks and known limits

Status 2026-12-17. Nothing here is built. The rebuild and scoring wait for Ivan's sign-off on the changed case rows.
This file holds no corpus text (the repo remote is public). Cases and anchors stay in scratch.

## Table chunk shape (proposal, not built)

One child chunk per table row. The `chunks` table already has the columns: `content_type = 'table'`, `is_table = true`, `location jsonb`.

| Field | Value |
|---|---|
| `content_type`, `is_table` | `'table'`, `true` |
| `page_start`, `page_end` | pages of the row (a chain row on a continuation page uses that page) |
| `location.table_id` | canonical table id, for example `OPS-p10-11` |
| `location.rows`, `location.cols` | inclusive row and column span of the chunk; the same coordinates as a case's `cell_range` |
| `location.cells` | every cell that overlaps the row: `{r, c, rs, cs, text_len}`; a merged cell that starts above the row adds `spans_from_row` |
| `text` | canonical cell text of those cells, reading order, one space between cells, source characters kept (dashes included) |
| `text_for_embedding` | column header and cell text for each cell; steers retrieval only and never reaches `text` or any returned evidence |
| `section_path`, `parse_element_ids` | heading chain above the table; the table element |

Match rule between a case anchor and a chunk: same `table_id`, and the chunk's `rows` lie inside the anchor's `rows`, and the anchor's cells overlap the chunk's `cells`. Quote scoring is unchanged: the quote must sit whole inside `text`.

Open design point (Ivan decides): a merged cell that spans several rows is repeated in the `text` of each row it spans. This keeps the answer retrievable from any row. The cost is duplicate text across up to 9 chunks of one table. The alternative is one chunk per merged block.

## Known limits

1. **Unreviewed tables are held, not repaired.** Without a reviewed canonical extraction the engine holds every table it cannot verify: pdfplumber and Docling must agree cell for cell on every page of a chain (`parsers/tables.py`, `route.tables_agree`). A held table is cut from the text path, stays out of the index, and records `table_held_for_review`. The engine does not guess a repair. Repair is Gate 4.
2. **Dash variants compare equal in the agreement check only** (hyphen, en dash, em dash). Canonical text keeps the source character.
3. **`key_states_answer` is a heuristic.** It flags a missing key, a key that is only the row label across columns, and a key that restates the question. It cannot see a key that names the topic in other words, and for a one-column range it cannot tell a label from an answer.
4. Stored tune runs in `harness_out` were scored against the draft before the 15 quote restores (hash in `evaluation/eval_set_manifest.json`). They are not comparable with a rescore on the current case set.
