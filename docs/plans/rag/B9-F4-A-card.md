# B9-F4-A staff link rule passages to form fields (card, written 2026-12-09 at the S3-E hand-back)

STATUS: NOT STARTED. May start now: Stage 3 is DONE (S3-A to S3-E). Needs Ivan's go. Python only, `services/rag_api/`. No migration, no TypeScript.

## What it does

A staff user has a draft map (B9-F2-A) with fields marked `needs_citation`. For each such field they need the rule passage that states its requirement. Today `cite` takes a `--chunk-id` the user must already know. This card adds retrieval to find it, and records which search found it.

Staff stay the decision makers: nothing is linked automatically (R3.2: values and links are approved by an `eventar_staff` actor). The verbatim and eligibility checks stay in the database (`rag_add_form_field_citation`, `rag_citation_eligible`); this card adds no rule of its own.

## Files

Edit: `src/rag_api/worker/forms.py`, `tests/test_forms_cli.py`, `tests/test_forms_integration.py`, `README.md` (section "Forms"). Create: `docs/plans/rag/B9-F4-A.md` (hand-back).

## Behaviour

1. **`suggest --field-id <uuid> [--query "<words>"]`** (staff token, `RAG_STAFF_JWT`, same exit codes as the other commands):
   - Reads the field through the user's client. The query defaults to the field's `label_text`; `--query` replaces it. 1 to 500 characters, as `/retrieve` requires.
   - Posts to `RAG_API_URL` (default `http://127.0.0.1:8100`) `POST /retrieve` with `use_case: "rule_lookup"`, `document_families: ["body_rule_source"]`, production mode.
   - Prints `query_id` on the first line, then up to 5 numbered passages: `chunk_id`, source title, declared version, `page_start`, `section_path`, and the first 240 characters of the text (a candidate `--quote`; the user may shorten it).
   - A `fail` answer is a normal answer: it prints `no passage: <gate_reason_codes>` and exits 0. An API error, or an API that cannot be reached, exits 3 with the code (exit 4 stays "auth service unavailable", as in the siblings). Nothing is written to the database by the CLI (the API writes the trace).
   - States on stderr: "These are search results, not answers. Read the passage. The database refuses a passage from another body or an unapproved version."
2. **`cite` gains `--retrieval-query-id <uuid>`** (optional). It is passed as `p_retrieval_query_id`, so `form_field_citations.retrieval_query_id` points at the `retrieval_traces` row. Without it behaviour is unchanged.
3. No new SQL function, table or grant.

## Evidence from S3-E that shapes this card (measured, `rag/B9-S3-E.md`)

- OR search: the answer is in the top 5 for 0.75 of passages, top 10 for 0.775, top 20 for 0.90. Print 5, and let `--query` retry with other words. Do not promise the right passage is shown.
- The gate passes almost every query (abstention sensitivity 0.0). A `pass` means "words matched", never "this answers the field". The stderr line above is required, not optional.
- Heading text sits only in parent chunks, so a requirement written as a numbered heading (HKCP 6.1) cannot be found by search. For those fields staff still use `cite --chunk-id` with a chunk id from `show` or the database. Name this in the README.
- The `suggest` result can include passages of another body. `cite` refuses them (`rag_citation_eligible`), so the README shows that error and its fix.

## Tests (written first, seen failing)

- `suggest`: mocked HTTP for pass (5 lines, trace id first), fail (exit 0, reasons printed), API error and API down (exit 3), a blank or 501-character `--query` (exit 1), default query equals the label, no token (exit 2 like the siblings).
- `cite --retrieval-query-id`: the id reaches `p_retrieval_query_id`; a non-UUID exits 1; absent keeps the old call byte for byte.
- One integration test (local stack): register a template, run `suggest` through the real app (FastAPI `TestClient` as the HTTP transport) against a fixture document, `cite` with the returned id, read back `form_field_citations.retrieval_query_id` equal to the trace id. The test cleans every row it creates (prefix `B9F4A`).
- Mutants on: query default, the 240-character cut, the exit code for an API error, the pass-through of the trace id.

## Done when

- `uv run pytest -q` passes (local stack) and `-m "not integration"` passes.
- Dev-lens and user-lens reviews by two separate agents; the user lens follows the README alone.
- Backtest on a real API on port 8100 against the Stage 3 baseline corpus: `suggest` for one HKCP field, `cite`, and the stored `retrieval_query_id` read back from the database equal to the trace.
- Hand-back lists the fields tried, how many had the right passage in the 5 shown, and any that needed `--chunk-id` (the heading case).

## What blocks parts of it (none blocks the code)

1. **Templates and bodies (R3.9 items 1 and 2):** F4 needs a registered draft map to cite into. Only `PTB` has an Allied Health body row; a board without a row has no rules to cite. The local database has the bodies HKAM, HKCP and MCHK and the 4 corpus documents, so HKCP fields can be tried now.
2. **Staff token (F2-A open question):** no staff sign-in route returns a token; real staff use of every database command is blocked until Ivan decides how staff get `RAG_STAFF_JWT`. Local runs use a password-grant fixture user.
3. **Ivan's go** for this card (R3.6: F4 starts when Stage 3 is DONE, and the card is written at the S3-E hand-back; this file is that card).
