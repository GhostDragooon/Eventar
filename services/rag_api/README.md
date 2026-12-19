# rag-api

Staff-only retrieval service (B9). Routes: `/health`, `/whoami`, the document and ingestion routes, and `POST /retrieve` (Stage 3, sections below). Synchronous, HTTP-only to Supabase.

## Prerequisites

- `uv` and the Supabase CLI. Python 3.12 to 3.14: uv uses an installed one.
- The local stack running: `supabase start` from the repo root.

## Dependency groups

The API itself needs only the default install (`uv sync --frozen`). The tests, the form fill (`make e2e-hkcp`) and the workers need groups, and without them test collection stops with `ModuleNotFoundError` (pdfplumber, docx, lxml, hypothesis):

| Need | Command |
|---|---|
| Everything (tests, e2e, ingest worker, embeddings) | `uv sync --frozen --group corpus --group embed --group forms-tools --group parse --group verify` (`dev` is on by default) |
| `make e2e-hkcp` | `corpus`, `forms-tools`, `parse` (the Makefile passes them) |
| Embeddings (`worker.embed`, an assigned index) | `embed` |

## Run

    cd services/rag_api && uv sync --frozen
    _e="$(supabase status -o env)"; g(){ printf '%s\n' "$_e" | sed -n "s/^$1=\"\(.*\)\"\$/\1/p"; }
    export SUPABASE_URL="$(g API_URL)" SUPABASE_ANON_KEY="$(g ANON_KEY)" SUPABASE_SERVICE_ROLE_KEY="$(g SERVICE_ROLE_KEY)"
    : "${SUPABASE_URL:?local stack not running}" "${SUPABASE_ANON_KEY:?local stack not running}" "${SUPABASE_SERVICE_ROLE_KEY:?local stack not running}"
    uv run uvicorn rag_api.main:app --app-dir src --port 8000

The service never reads `.env.local`. All three variables are required and the service refuses to start without them.

- `SUPABASE_URL`: must be `http://127.0.0.1:54321` (not `localhost`). Any other host needs `RAG_ENV=production` and https.
- `SUPABASE_ANON_KEY`: acts as the signed-in user (row-level security applies).
- `SUPABASE_SERVICE_ROLE_KEY`: bypasses row-level security. Only the worker-side client uses it.

## Tests

- Unit only: `uv run --frozen --group corpus --group forms-tools --group parse --group verify pytest -q -m "not integration"`.
- Full run: export the three variables as above, then `uv run --frozen --group corpus --group embed --group forms-tools --group parse --group verify pytest -q`. The integration tests need the stack, make their own staff row and look up the HKCP body by short name (nothing to prepare by hand on a fresh `supabase db reset`), write `b9s1b-*`, `b9f2a-*`, `B9S3C-*` and `B9S3D-*` fixtures and delete them.
- Skips without the stack (15, all integration, none hidden by a code path): `test_ingest_integration.py` (4), `test_forms_integration.py` (2), `test_two_org_isolation.py` (1), `test_event_source.py` (3) need the three variables; `test_snapshot.py` (5) needs them and the private HKCP form (`forms-private/`). Two more skip when `scratch-demo/rag-eval-v1/contract_hkcp_v1.json` or `dossier_test_v1.json` (private) is absent: `test_fill_docx.py`, `test_schemas.py` (1 each). `EVENTAR_PRIVATE_INPUTS=... SUITE=1 scripts/reproduce.sh <out>` runs the whole suite on a disposable stack with the private inputs, where they run.
- A full run refuses any stack but the local one: with a real key, `SUPABASE_URL` must be `http://127.0.0.1:54321` and `RAG_ENV` unset or `local` (pytest exits 4, no test runs).
- Global assignments: a full run stops at start if a `global_authority` assignment is open and its index id is not in `RAG_TEST_DECLARED_ASSIGNMENTS` (comma-separated). A declared one is closed for each integration module and reassigned after, so other sessions get lexical-only answers meanwhile. The run also stops if an earlier run was killed after closing one; the message gives the `indexes assign` command for each.

## Endpoints

| Call | Status | Body | Meaning and action |
|---|---|---|---|
| `GET /health` | 200 | `{"status":"ok","version":...}` | The process is alive. |
| `GET /whoami` | 200 | `staff_id`, `role`, `organisation_id` | Valid token, one active staff row. |
| `GET /whoami` | 401 | `{"error":"AUTH_FAILED"}` | Header missing or token invalid. Sign in again. Carries `WWW-Authenticate: Bearer`. |
| `GET /whoami` | 403 | `{"error":"NOT_AUTHORISED"}` | Token is valid but the address is not staff in exactly one organisation. Ask an admin. |
| `GET /whoami` | 503 | `{"error":"AUTH_UNAVAILABLE"}` | Signing keys or staff lookup could not be reached. Check the Supabase stack, then retry. |

`/health` reports liveness only, not whether Supabase is reachable. `/docs`, `/redoc` and `/openapi.json` are off on purpose (404).

## Documents and ingestion (Stage 3)

Staff register an official PDF, approve it, queue it, and run the worker, which parses and chunks it. Every call needs `Authorization: Bearer <token>` of a signed-in staff user (how to get one: the `RAG_STAFF_JWT` paragraph in "Forms" below). Every call except `GET /processing_jobs/{id}` needs the `eventar_staff` role (403 `NOT_AUTHORISED` otherwise). Error bodies are `{"error":"<CODE>"}`.

Order:
1. **Register** the file. The body is the raw PDF, not a form upload:

       curl -sS -X POST "http://127.0.0.1:8000/documents?filename=HKCP_Guide.pdf&body_short_name=HKCP&family=body_rule_source&declared_version=2026-2028" \
         -H "Authorization: Bearer $RAG_STAFF_JWT" -H "Content-Type: application/pdf" --data-binary @HKCP_Guide.pdf

   `effective_from=YYYY-MM-DD` is optional. `family` is `body_rule_source` or `accreditation_letter`. Keep `document_version_id`. 201 = new version; 200 = this file and label were already registered (same ids; the filename and date are not updated).
2. **Approve:** `POST /document_versions/<version id>/approve` with JSON `{"approval_basis":"<why>"}`.
3. **Queue:** `POST /documents/<version id>/processing_jobs`. 202 with `job_id` and `status_url`.
4. **Run the worker** (same three variables as the service, and the same `RAG_STORE_DIR`):

       PYTHONPATH=src uv run python -m rag_api.worker.ingest --once --version <version id>

   Without `--once` it loops, polling every 5 s. Each pass prints one JSON line on stderr: `{"code":"no_job"}`, or `{"job_id":…,"status":…,"error_code":…}` when a job ends. Exit 0: a claim was attempted (read the line); 1: bad arguments or missing variables; 3: database error at claim (run `supabase status`, start the stack, retry).
5. **Check:** `GET /processing_jobs/<job id>`. `indexed` means searchable.

Files: the API stores each PDF as `<RAG_STORE_DIR>/<sha256>.pdf`. The default is `<repo>/scratch-demo/rag-store/` (gitignored). The API and the worker must see the same folder.

Re-running and fixing:
- Queuing again with no `Idempotency-Key` header returns the same job, whatever its state. A 202 with a finished status means the job already ran. For a failed or cancelled job use `POST /processing_jobs/<id>/retry`. To process an `indexed` version again, send a new `Idempotency-Key` header.
- `POST /processing_jobs/<id>/cancel`: a queued job is cancelled at once; a running one stops at its next step.
- Retry and cancel on a job in the wrong state give 409 `JOB_STATE`: GET the job to see its state. 409 `JOB_ALREADY_ACTIVE`: another job for this version is queued or running.
- A job that failed with a retriable code goes back to `queued` with `next_attempt_at` in the future; a `--once` run before then prints `no_job`.
- Lost a version id? Register the same file and label again (200 returns it).

| Route error | Causes |
|---|---|
| 400 `INVALID_FILE` | Body empty, not a PDF (`%PDF-`), over 25 MiB (refused before the token check when `Content-Length` says so), or sent as a form upload (`curl -F`): use `--data-binary`. |
| 400 `INVALID_REQUEST` | Missing parameter, filename not ending `.pdf`, blank version label, bad date or family, malformed id, blank `approval_basis`, an `Idempotency-Key` already used for another version. |
| 400 `UNKNOWN_BODY` | `body_short_name` matches no body, or more than one. It is exact and case-sensitive. |
| 404 `NOT_FOUND` | No such version or job (or not visible to you). |
| 409 `FAMILY_MISMATCH`, `BODY_MISMATCH` | This file is already registered with another family or body. Check the file. |
| 409 `VERSION_MISMATCH` | This label is already registered with another `effective_from`. Use another label or stop and tell Ivan. |
| 409 `NOT_APPROVED` | Approve the version first. |
| 500 `STORE_ERROR` | The file could not be written to `RAG_STORE_DIR` (disk full, no permission, or a damaged stored copy). Check the folder; tell Ivan. |
| 503 `DB_UNAVAILABLE`, 500 `DATABASE_ERROR` | Database unreachable, or an error the API does not map. Check the stack; retry once; then tell Ivan. |

| Job `error_code` | Meaning | Action |
|---|---|---|
| `SOURCE_MISSING` | The worker cannot find the stored file. | Check that the API and worker use the same `RAG_STORE_DIR`; register the same file again; retry. |
| `SOURCE_HASH_MISMATCH` | The stored file changed. | Register the original file again; retry. |
| `PARSE_ERROR` | pypdf cannot read the file, or it is encrypted. | Get an unprotected copy from the publisher. Retrying the same file fails the same way. |
| `QC_NO_TEXT`, `QC_OCR_REQUIRED` | No text, or more than half the pages are empty (a scan). | No OCR path yet: stop and tell Ivan. |
| `QC_CHUNK_INVARIANT` | Chunking broke its own check. | A bug: tell Ivan with the job id. |
| `QC_COVERAGE_GAP` | Some parsed text is in no child chunk, so it could never be searched or cited. The detail names how many elements and the first one's ordinal (`parsed_elements.ordinal`); no text is recorded. The only allowed exception is a heading whose text is carried in a child's section path, listed with reason `heading_in_section_path` in `parse_runs.quality_results.skipped_blocks`. | The detail names the parse run. The failed run is rejected and its elements and chunks are deleted, but `parse_runs.quality_results` keeps `coverage_gaps` (every uncovered ordinal) and `skipped_blocks`. To read those elements, parse the same file locally: `PYTHONPATH=src uv run python -c "from rag_api.parsers.pdf import parse_pdf; import sys; e = parse_pdf(open(sys.argv[1], 'rb').read()).elements; [print(o, e[o].element_type, e[o].text) for o in map(int, sys.argv[2:])]" <file.pdf> <ordinal> ...`. Tell Ivan: usually the parser took body text or a table cell for a heading. The version is not activated. |
| `DB_UNAVAILABLE` | The database dropped mid-job. | Requeued automatically; run the worker again after `next_attempt_at`. |
| `INTERNAL_ERROR` | Any other failure. The worker's stderr line names the exception type. | Tell Ivan with the job id and that line. |
| `LEASE_EXPIRED` | A worker stopped mid-job. | Requeued automatically; run the worker again. |

## Retrieval (Stages 3 and 4)

`POST /retrieve` searches the indexed documents you can read and returns passages only when the gate passes. Roles: `eventar_staff` and `body_admin` (a `body_admin` sees the global documents of bodies in their own organisation). Get a token first (it expires after about an hour; sign in again when you see `AUTH_FAILED`):

    RAG_STAFF_JWT=$(curl -sS "$SUPABASE_URL/auth/v1/token?grant_type=password" -H "apikey: $SUPABASE_ANON_KEY" \
      -H "Content-Type: application/json" -d '{"email":"<staff email>","password":"<password>"}' | python3 -c 'import json,sys; print(json.load(sys.stdin)["access_token"])')
    export RAG_STAFF_JWT

Then ask. The script calls port 8100 by default; the Run command above uses 8000, so set `RAG_API_URL=http://127.0.0.1:8000` or start uvicorn with `--port 8100`:

    scripts/rag/query.sh "journal reading" [use_case]

The script always sends `document_families: ["body_rule_source"]` and production mode (call the route directly for `accreditation_letter` or evaluation mode). It prints the JSON. Exit 1: `RAG_STAFF_JWT` or the query is missing, or the API cannot be reached. An HTTP error (including an expired token) still exits 0 and prints `{"error":…}`.

**Any word may match.** The search joins your words with OR and ranks passages that hold more of them higher, so a sentence works: `How many points does journal reading earn?` finds the journal passage. Quotes and minus signs in the query are ignored, and common words in a sentence can pull in other passages: keep it short and read the results. The search does not correct spelling: a misspelt word is skipped, and a query made only of misspelt words gives `fail` like a missing document.

**Hybrid retrieval (Stage 4).** When an embedding index is assigned to the requested families (for your organisation, or for every organisation), the API also searches by meaning and merges the two result lists (reciprocal rank fusion, k = 60). `pipeline_versions.embedding_index` then names the index and `retriever` reads `hybrid-rrf-v1`. With no assignment the search is word-only, as before: `embedding_index` is null and `retriever` reads `fts-v1`. An API that serves an assigned real index must run with the embedding packages, `uv run --group embed …`, after `embed fetch` (section Embedding indexes); otherwise every request for those families answers 503 `EMBEDDER_UNAVAILABLE`, never a silent word-only answer.

`pass` means the words matched an approved, current passage and its text matches its stored hash. It does not mean the passage answers your question: read it. `pipeline_versions.gate` names the gate version. The scope and span checks are always on. Two settings: `RAG_RERANKER=minilm` turns on the local reranker over the fused top 20, and `RAG_RERANK_MIN_SCORE` (a raw reranker logit, for example `2.85`) makes a weaker best passage fail with `LOW_CONFIDENCE`. The service refuses to start with the reranker on and no minimum set. `pipeline_versions.reranker` shows whether the reranker ran; `pipeline_versions.gate` ends in `rerank-min-score` when the reranker is on.

Request (JSON; unknown fields are refused with 400 `INVALID_REQUEST`):
- `query`: 1 to 500 characters after trimming, no NUL character. Any word may match (see above).
- `use_case`: `rule_lookup`, `source_location`, `version_comparison` or `pack_authoring_support`.
- `document_families`: a non-empty list without repeats of `body_rule_source` and `accreditation_letter`.
- `client_context`: optional `{"rule_pack_version_id": uuid, "relevant_date": "YYYY-MM-DD"}`. Accepted but not used yet: Stage 3 always answers for the current versions.
- `response_mode`: `production` (default, 5 results) or `evaluation` (up to 100 results, the whole fused candidate pool that a Stage 7 reranker would read, plus `lexical_ranks`, `vector_ranks`, `fused_ranks`, `stored_text_matches` and each result's `source_sha256`; `eventar_staff` only). Each ranks map gives chunk id to its 1-based position in that list; `vector_ranks` and `fused_ranks` are `{}` on the word-only path.
- `evaluation_embedding_index_id`: optional uuid, `evaluation` mode only (400 `INVALID_REQUEST` otherwise). Uses that index for the request, whatever is assigned. The index must be `evaluating`, `approved` or `active`.

Response (HTTP 200): `query_id`, `status` (`pass` or `fail`), `gate_reason_codes`, `resolved_scope`, `results` (empty on `fail`) and `pipeline_versions`. Each result carries the passage `text`, its `content_sha256`, the version (`declared_version`, `effective_from`, `effective_to`) and `source_location` (`page_start`, `page_end`, `section_path`). Every call that reaches the gate writes one row to `retrieval_traces` (HTTP errors write none; the query is stored redacted: emails, HKID numbers and numbers of 6 or more digits are replaced).

| `gate_reason_codes` | Meaning | Action |
|---|---|---|
| `NO_ACTIVE_INDEX` | No indexed document of these families is visible to you. | Ingest one (section above), or check your role and organisation with `/whoami`. |
| `NO_ELIGIBLE_SOURCE` | No passage matched any word (lexical-only path; also for a misspelling), or only unapproved or withdrawn versions matched. | Check the spelling; try other words; check that the version is approved. |
| `SUPERSEDED_ONLY` | Only superseded versions matched. | Register and ingest the current version. |
| `CROSS_ORG_CANDIDATE` | Any matching passage, even a weak one, belongs to another organisation's private document. Nothing is returned. Common words make this more likely. | Use rarer words; tell Ivan with the `query_id` if it keeps happening. |
| `LOW_CONFIDENCE` | Matches had no rank above 0, or the best reranker score is below `RAG_RERANK_MIN_SCORE`. | Rephrase. If valid questions keep failing, tell Ivan: the minimum may be too high. |
| `OUT_OF_SCOPE` | The query names an organisation outside the corpus, or a year no source of the named body covers (`src/rag_api/scope_v1.json`). With no body named, a year is checked against every source. The response does not say which name or year was rejected. | Ask about a body and period the corpus holds. Adding a body or year range is a corpus change: tell Ivan. |
| `KEY_NOT_IN_SPAN` | A clause number or four-digit year in the query appears in none of the top 5 passages. A range such as 2025-26 checks the first year only when written that short. | Drop the number or year to see what the source says. |
| `MISSING_SOURCE_LOCATION`, `EVIDENCE_REQUIREMENT_UNMET` | A matched passage has no page, or its version has no label. | A data problem: tell Ivan with the `query_id`. |
| `UNAPPROVED_SOURCE` | A version changed state between the search and the read. | Retry once. |
| `OCR_REQUIRED` | The matched version is flagged as a scan. | No OCR path yet: tell Ivan. |
| `EVIDENCE_TEXT_MISMATCH` | A stored passage no longer matches its hash or offsets. | Integrity problem: stop and tell Ivan with the `query_id`. |
| `SCOPE_UNRESOLVED` | Your staff row has no organisation. | Should not happen; tell Ivan. |
| `MIXED_INDEXES` | The requested families are served by different embedding indexes, or only some of them have one. | Ask for one family at a time. |

| HTTP error | Causes |
|---|---|
| 400 `INVALID_REQUEST` | A field above is missing, out of range, repeated or unknown. |
| 401 `AUTH_FAILED` | Token missing or invalid. |
| 403 `NOT_AUTHORISED` | Not active staff, or `evaluation` mode without `eventar_staff`. |
| 400 `INDEX_NOT_USABLE` | `evaluation_embedding_index_id` names no index, or one that is not `evaluating`, `approved` or `active`. |
| 500 `INDEX_MISCONFIGURED` | The assigned index row has an invalid storage table. Tell Ivan. |
| 503 `EMBEDDER_UNAVAILABLE` | An index is assigned but its model cannot load: the API runs without `--group embed`, or the weights are not fetched. |
| 503 `TRACE_UNAVAILABLE` | The trace could not be written, so no answer is returned. Check the stack; retry. |
| 503 `DB_UNAVAILABLE`, 500 `DATABASE_ERROR` | Database unreachable, or an error the API does not map. Check the stack; retry once; then tell Ivan. |

### Embedding indexes (Stage 4)

Command lines, run from `services/rag_api` with the staff sign-in of the Forms section (`eventar_staff` only):

    PYTHONPATH=src uv run --group embed python -m rag_api.worker.embed <fetch|build|check> --index <uuid> [--version <uuid>]
    PYTHONPATH=src uv run python -m rag_api.worker.indexes list
    PYTHONPATH=src uv run python -m rag_api.worker.indexes status --index <uuid> --to <status> [--yes]
    PYTHONPATH=src uv run python -m rag_api.worker.indexes assign --index <uuid> --family <family> [--organisation <uuid>]
    PYTHONPATH=src uv run python -m rag_api.worker.indexes close --family <family> [--organisation <uuid>]

- Index ids come from the migrations, not from a command: run `indexes list` and copy the id.
- `fetch` is the only command that uses the network. It downloads the pinned weights into the Hugging Face cache (`~/.cache/huggingface`): about 2.3 GB for bge-m3, 1.2 GB for Qwen3, 2.3 GB for Arctic-L v2, 1.1 GB for e5-large-instruct and 1.2 GB for Harrier-OSS-v1 0.6B. The API and `build` then load them offline. `fetch`, `build` and `check` of a real index need `--group embed`.
- `list` prints one line per index (`id name status model`), then the open assignments (`scope family organisation index since`). Which index serves a family: the open assignment in `list`, or `pipeline_versions.embedding_index` in any answer.
- `status` moves an index one step along `draft` → `building` → `evaluating` → `approved` → `active` → `retired`; `failed` is reachable from `building` or `evaluating`, and `approved` may also go straight to `retired`. `failed` and `retired` cannot be undone and need `--yes`. `approved` means cleared to serve but never assigned; `assign` makes it `active`, and it stays `active` after `close`. An index with an open assignment cannot be retired: `close` first. `build` moves `draft` to `evaluating` only when run without `--version`.
- `assign` serves a family from an `approved` or `active` index: for one organisation with `--organisation`, otherwise for every organisation (`global_authority`). It prints `assigned <index> to <scope> <family>; previous <index or none>`. To roll back, `assign` the previous index. The mock index (`mock-hash-1024`) is for tests and is refused without `--organisation`.
- `close` ends the open assignment and prints `closed <scope> <family>; now lexical only`.
- `build` first counts every chunk to embed with the model's own tokenizer. If any is longer than the model reads (e5-large-instruct: 512 tokens), it exits 1, names up to five chunk ids with their token counts, embeds nothing and leaves the index status unchanged. Only chunks still to embed are counted; vectors stored before this check (2026-12-11) were checked once by hand: 0 over the limit. Re-chunk those versions smaller, or use a model that reads longer input.
- A version ingested after `build` has no vectors until `embed build` runs again; `embed check` reports it as missing, and its passages still come back through the word search.
- Exit codes (both commands): 0 ok; 1 invalid input; 2 not signed in, not `eventar_staff`, or not allowed; 3 other database error; 4 auth service down; 5 wrong state (a transition the index does not allow, or nothing open to close; the line names the database's reason, for example `database error: 22023: index still has an open assignment`); 6 `check` found missing or changed vectors; 7 embedder unavailable or download failed (for `build`: also no cached prompt config for the model); 8 index or version not found; 9 internal error; 10 `build` only: the cached prompt config differs from the pinned fixture (`PINNED_PROMPTS`), nothing embedded.

## Evaluation (Stages 3 and 4)

Measures retrieval against the 24 development cases. Run from `services/rag_api`, with the three Supabase variables exported (Run, above) and `RAG_STAFF_JWT` of an `eventar_staff` user (Retrieval, above). The token lasts about an hour: get a fresh one before you start. Local runs only: create a password fixture user with an `eventar_staff` staff row (skill `eventar-fixture-leak-cleanup` gives the create and teardown order). After the run, delete its `retrieval_traces`, staff row, organisation and auth user, in that order.

1. **Start the API on port 8100.** The tools call 8100 by default (the Run command above uses 8000: use `--port 8100`, or set `RAG_API_URL`): `PYTHONPATH=src uv run uvicorn rag_api.main:app --port 8100`. For `--embedding-index`, or when an index is assigned, start it with `uv run --group embed` after `embed fetch` (section Embedding indexes); without the group every case answers 503 `EMBEDDER_UNAVAILABLE`.
2. **Ingest the corpus:** `PYTHONPATH=src uv run python -m evaluation.tools.ingest_corpus`. It reads `<repo>/scratch-demo/rag-corpus/` (gitignored; the files and where they came from are in `docs/plans/rag/B9-S2-B.md`) and `evaluation/corpus_manifest.json`. It prints one line per file: `<file> <job status> <child chunks>`, for example `HKCP_….pdf indexed 30`. A DOCX prints `skipped (DOCX until Stage 5)`. It runs the worker inside the tool, so the API and the tool must share `RAG_STORE_DIR`. When a job fails for a reason that may pass, it waits 70 seconds between rounds, up to 5 rounds, and says so. Exit 1: a file is missing, differs from the manifest sha256, or does not end `indexed`; a private document is readable by the token. Safe to run again: nothing is registered or approved twice.
3. **Load the cases:** `PYTHONPATH=src uv run python -m evaluation.tools.load_cases --partition development`. It writes the `evaluation_cases` table with the service-role key (local stack only). `unresolved <case id> <sha> <why>` is a warning (exit 0): `source not indexed` means that file is not ingested (a DOCX until Stage 5); `quote in no child chunk` means the text is in a parent chunk only or is split across chunks. The last line is `<n> cases loaded, <m> unresolved`.
4. **Run the evaluation:** `PYTHONPATH=src uv run python -m evaluation.runner --partition development --pipeline live`. Each case writes one `retrieval_traces` row. It prints the report path (default `scratch-demo/rag-eval/`). Exit 1: no token, a wrong or expired token, the API unreachable, a private document readable or appearing during the run, or a blocking metric below 1.0 (the failing cases are listed on stderr). `--validate-only` prints the number of valid cases. `--embedding-index <uuid>` (with `--pipeline live` only) runs every case on that index and records it as `pipeline_versions.requested_embedding_index_id`; the run sends one `warm up` request first and stops if the API changes `embedding_index` mid-run.

Report keys: `metrics` (each at k = 1, 3, 5, 10, 20 and 100, or one number; 100 is the whole fused pool, the Stage 7 reranker's input; metrics without k read the top 20); `counts` (the same keys, each value `[count, denominator]`; the denominator is the answerable cases for recall, precision and reciprocal rank, whose counts are sums of per-case fractions; the results in the top 20 of every pass case for citation match and source location; all cases for false pass rate; the unanswerable or answerable cases for abstention sensitivity or specificity); `per_stratum_counts` (the same for `per_stratum`); `blocking_failures`; `per_stratum` (passage recall at k = 5 over the answerable cases of each stratum; `null` when the stratum has no answerable case); `per_case[].gate_reason_codes` (the gate's codes, table in Retrieval); `pipeline_versions` (`pipeline: live` plus the API's own labels from the first answer, empty ones dropped). A `pass` from the gate is not a correct answer: read `passage_recall_at_k` and `false_pass_rate`. Passage recall scores each answerable case as found passages divided by expected passages (a case with 2 passages and 1 found scores 0.5), then averages over answerable cases; unanswerable cases are not in its denominator.

## Forms

Staff turn an official form PDF into a reviewed field map. All commands run from `services/rag_api`. `extract` needs nothing. Every other command needs the three variables above and a staff sign-in: an `eventar_staff` user's session. Sign in once with the `login` command (next paragraph); the commands then use the saved session. If `RAG_STAFF_JWT` is set (an access token), it is used instead: that is for scripts and tests. Automated runs, such as `evaluation.runner --pipeline live`, read only `RAG_STAFF_JWT`.

**Sign in.** This is a developer and operator tool: it needs a terminal. It does not make the forms commands usable by staff who do not work in one; that needs a web screen. A *session* is your saved sign-in.

Run the three `export` lines from Run first, in the same terminal (after one `uv sync`). All three variables must be set, even though login does not use the service-role key; without them every command stops with a message that names the missing variable.

    PYTHONPATH=src uv run python -m rag_api.worker.login login --email you@example.org
    PYTHONPATH=src uv run python -m rag_api.worker.login logout

1. `login` emails a sign-in link to that address. An address with no account gets nothing and no error, and no account is ever created: if no email arrives within a few minutes (check spam), press Ctrl-C and check the address you typed.
2. **Do not click the link.** Copy its address and paste it at the `Link address:` prompt. The pasted text is not shown on screen. The address looks like `http://…/auth/v1/verify?token=…&type=magiclink&redirect_to=…`: it contains `token=` and `type=magiclink`. If your mail app rewrites links (the address does not contain those words), open the email's plain-text view or source and copy the address from there. The link works once: a click, a second paste, or a mail filter that opens links in advance uses it up, and you must run `login` again. If it says "already used" every time and you never clicked it, your mail system is opening it: ask a developer.
3. `login` checks that you are an active `eventar_staff` member. If not, it says so, saves nothing and ends the sign-in it just created on the server.
4. The session is saved in `~/.config/eventar/staff-session.json` (or the path in `EVENTAR_STAFF_SESSION_FILE`), readable only by you, and renews itself while you use the commands. No token or link is printed. Anyone who can read that file is signed in as you: do not copy it, and run `logout` on a shared machine. `logout` ends the session on the server (it renews an expired sign-in first) and deletes the file; if the service cannot be reached it says so and still deletes the file; because the session is the same in every terminal, it signs you out of all of them. A second `login` in another terminal replaces the saved session. The file must stay readable by you alone: if its permissions are wider, the commands refuse it and tell you to delete it.
5. Exit 2 `the link is invalid, expired or already used`: run `login` again. Exit 2 `the saved sign-in has expired or was ended`: run `login` again (it was ended, for example by `logout` in another terminal or by an admin). Exit 2 `not authorised: the account for this address is not an active eventar_staff member`: wrong address, or a different role; nothing was saved. Exit 3 `too many requests`: wait a minute. Exit 4: the sign-in service is down; ask a developer.
6. For developers, hosted projects (Stage 8): the email text and the link life are set in the Supabase dashboard, not in this repo. Before real staff use it, check that the sign-in email still carries the link address as `...verify?token=<hash>&type=magiclink` and that the email rate limit allows a few requests an hour.

    PYTHONPATH=src uv run python -m rag_api.worker.forms extract --pdf form.pdf --fill-method acroform --out map.json
    PYTHONPATH=src uv run python -m rag_api.worker.forms register --map map.json --pdf form.pdf --body HKCP --declared-version "2026 edition"
    PYTHONPATH=src uv run python -m rag_api.worker.forms approve-document --template-id <id> --basis "<why>"
    PYTHONPATH=src uv run python -m rag_api.worker.forms show --template-id <id>
    PYTHONPATH=src uv run python -m rag_api.worker.forms review --item field --id <field id> --decision approved
    PYTHONPATH=src uv run python -m rag_api.worker.forms approve --template-id <id>

Also: `unlink`, `retire` and `withdraw-document` (each needs `--template-id` and `--reason`), and `cite --field-id <id> --chunk-id <id> --quote "<exact text>"` (adds a staff citation to a field of a draft map; prints the citation id; then `review --item citation --id <id> --decision approved`), and `suggest --field-id <id>` (finds passages to cite). `--help` lists every option. `--body` is the exact, case-sensitive short name of the accrediting body.

- Order: `extract`, edit the map, `register` (prints the template id; keep it), `approve-document`, for each field with `needs_citation` true: `suggest`, read the passages, `cite --retrieval-query-id` (then `review --item citation`), `review` once per field (copy each field `id` from `show`; field ids change with every `register`), `approve` (prints a hash; nothing else to do with it).
- `approve-document`, `withdraw-document`, `review`, `unlink` and `retire` print nothing on stdout when they work: exit 0 is success. `unlink`, `retire` and `withdraw-document` also print one JSON line on stderr that names the files and versions they touched.
- `extract` writes a draft map and overwrites `--out`, so never point it at a map you edited. Every field starts as `attendee_entered`, `needs_citation` true, no condition.
- **Edit the draft before `register`.** Set `field_type` to `date` or `number` where it applies (allowed: `text`, `date`, `number`, `checkbox`, `signature`). Set `value_source` to what fills the field: `attendee_entered`, `practitioner.full_name`, `practitioner.first_name`, `practitioner.last_name`, `practitioner.salutation`, `practitioner.email`, `practitioner.phone`, `profile.workplace`, `profile.department`, `licence.number`, `licence.type`, `licence.track`, `licence.cycle_started_on`, `event.title`, `event.start_date`, `event.end_date`, `event.venue_name`, `event.organiser_name`, `attendance.check_in_date`. A `signature` field must stay `attendee_entered`. `approve` refuses a map while a field with `needs_citation` true has no approved citation. `cite` adds one: the chunk id and the exact quote come from the source passage; `suggest` finds candidates (see the `suggest` bullet below). Set `needs_citation` to `false` only for a field that needs no rule behind it (a name, a date of the event). The quote must appear word for word in the chunk (`quote is not verbatim in the chunk` otherwise); the refusal does not name the field.
- **`cite`:** the quote is 240 characters or fewer and must appear word for word in the chunk (spaces and punctuation too). Put it in single quotes; write an inner single quote as `'\''`. `cite` works only on a draft map: after `register`, use the new field ids from `show`. 
- **`suggest` finds the passage to cite.** `suggest --field-id <id> [--query "<words>"]` searches the rule documents. It needs the API running: start it with `uvicorn rag_api.main:app --port 8100` (the Run section uses 8000; set `RAG_API_URL` to match if you use another port). It uses the same staff sign-in as the other commands. The words default to the field's label; `--query` replaces them. Plain `http` is accepted only for `127.0.0.1` or `localhost`.
  - **Output.** First line: the *search id*, the `query_id` of the search (it is recorded in `retrieval_traces`). Then up to 5 numbered *candidates*, each: `<n>. <chunk id>` (the uuid after the number), the document title, version, page and section, and a quote line. The quote line is the passage line that holds the most of your words (whole words, ignoring punctuation and words such as "the" and "of"), already in single quotes: paste it straight after `--quote`. The double quotes you may see inside it are part of the text. If no line holds your words it says `first line (no line holds your words)`: that is usually a heading, so do not cite it. A long line is cut at 240 characters, possibly mid-sentence: shorten it to a whole sentence, copied exactly.
  - **The quote line is a copy aid, not the rule.** Read the whole passage and find the sentence that states the requirement.
  - **These are search results, not answers.** The search matches any of your words, so a passage that appears does not state the rule. In a measured run (24 questions) the right passage was among the first 5 for about three in four. Do not stop at the first hit.
  - **Check the document title against the form's body** (the `--body` you gave `register`). `suggest` searches every body's rules; `cite` refuses another body's passage, but only after you chose it.
  - **`no passage: <CODE>`** (exit 0) means nothing was found: a wrong word, a misspelling, or a requirement that only a heading states. Try other words with `--query`. The codes are in the table in Retrieval. For `CROSS_ORG_CANDIDATE` or `EVIDENCE_TEXT_MISMATCH`, stop and give Ivan the search id. Never cite a field by guessing.
  - **`retrieve failed: HTTP 503 EMBEDDER_UNAVAILABLE`** means an embedding index is assigned and the API runs without the `embed` group: restart it with `uv run --group embed` (section Embedding indexes).
  - **Errors.** Exit 2: token invalid, expired or not allowed (`HTTP 401` or `403`): sign in again, or ask an admin. Exit 4: the auth service is down. Exit 3: the API is not reachable (start it), or answered another error (the message names the HTTP status and code).
  - **Then cite.** `cite --field-id <id> --chunk-id <chunk id> --quote '<quote line>' --retrieval-query-id <search id>`, then `review --item citation --id <citation id> --decision approved`. The search id records which search found the passage; leave the flag out when you found the chunk another way. A message about `--retrieval-query-id` means the search id is wrong: copy the first line of `suggest` again.
  - **The database still decides.** `chunk is not an eligible source` means the passage belongs to another accrediting body or an unapproved or superseded document version: search again with the right body's words, or ask Ivan. `quote is not verbatim in the chunk` means the quote was changed: copy it exactly.
  - **A requirement written as a numbered heading** (for example a clause titled "6.1 Cycle length") cannot be found: heading text is not in the search index yet, so `suggest` finds the body text under it or nothing. Only Ivan can give you the chunk id for such a field. Do not set `needs_citation` to `false` to get past it.
- **A warning on stderr means a field is missing from the map.** `unsupported_field`: radio group, push button, choice list or a field with no name or type; `no_rect`: the field has no usable rectangle; `repeated_widget`: a second box of the same field was ignored. Add the field by hand or stop. Exit 0 with a warning is not a complete map.
- **No fillable fields** (`no_acroform_use_overlay`): use `--fill-method overlay --spec spec.json`. The spec is a JSON list of fields with these keys: `field_key` (lower-case letters, digits, `_`), `pdf_field_name` (`null`), `page` (from 1), `rect` (`{"x","y","w","h"}` in PDF points, origin bottom-left, `w` and `h` above 0), `label_text`, `field_type`, `required` (true or false), `condition` (`null`), `value_source`, `needs_citation`. Nothing checks that a rectangle lies inside the page: read the numbers off the grid and check them.
- **Grid pictures** read rectangles off a page for an overlay spec (needs the extra group):

      PYTHONPATH=src uv run --group forms-tools python -m rag_api.forms.grid --pdf form.pdf --out grids/

  Writes `page-<n>.png`, 144 dpi, a line every 36 points. Labels are in points from the lower-left corner of the crop box, which is the page corner on most forms. The fill engine accepts overlay forms only when the crop box starts at 0,0 and the page is not rotated. If grid prints `page_rotated`, stop and tell Ivan. Fillable boxes are not drawn on the picture: it helps only for overlay forms.
- Exit codes: 0 ok; 1 invalid input (the message says what to fix); 2 not authorised (token invalid or expired: sign in again; role missing: ask an admin); 3 database or function error (the message is the database's own; read it); 4 auth service unavailable (check the local Supabase stack, retry).

### Revised forms

- A publisher's revised PDF is a new document. Register it with `--supersedes <template id of the old form>`. Without the flag the two forms are not linked, and both can hold an approved map.
- Before `register --supersedes`, run `show --template-id <old>` and check `source_filename` and `declared_version`.
- `register --supersedes` prints one JSON line `superseded_form` on stderr. `approved_template_ids` lists the maps of the old form that stay in use until the new map is approved. Keep it with your records.
- Record, for every `register` run: the PDF, its `--out` map file, the body short name, the declared version, the printed template id and the `--supersedes` id. `show` prints the approved template ids of that PDF's document, its revision links (the other form's file, version and approved template ids) and the version's effective dates. No command exports a map or lists every template id. In `show`: `approved_template_ids` are the approved maps of this PDF's file (none: nothing is in use); `links` lists revision links, `replaces` meaning this form replaces that one and `replaced_by` the reverse, with that other form's approved template ids (empty: it has none); `effective_from` null means no date is set.
- **Two versions of one PDF file** (the same file bytes registered under two `--declared-version` texts, for example a version with a start date and a later one). Worked example: (1) `register ... --declared-version "2026 v1" --effective-from 2026-01-01`, `approve-document`, `review`, `approve`; (2) `register ... --declared-version "2026 v2" --effective-from 2026-06-01`, then the same three commands; (3) `show` the first template: its `map_status` is now `superseded`. That is expected: only the newest dated version keeps the approved map. Approve the older date first; approving the older one after the newer fails with `a newer document version already has an approved map`. A date in the future fails with `template document version is superseded, withdrawn or out of effect`: use the date the form takes effect.
- **`two versions of this document cannot be ordered`** means the version named in the message and this one have no date or the same date. `register --effective-from` fills in a missing date on an existing version (run it again with the same `--declared-version`); it never changes a date that is set (`already registered with effective_from`): then stop and tell Ivan. Retiring a map does not remove the problem; a version whose PDF was withdrawn with `withdraw-document` no longer counts.
- Every procedure below ends with `show` on each form: check which template is `approved`.
- **A forgotten flag:** run `register` again with it. This also creates one more draft map of the new form. Approve only the newest draft (the last id `register` printed). If you already approved an unlinked draft, use "A wrong link" below.
- **A wrong link:** (1) `unlink --template-id <the id that was passed to --supersedes> --reason <why>`; check the `unlinked` line names the two files you meant; (2) `register` the new PDF with `--supersedes <correct old template id>`; (3) restore the wrongly replaced form (below); (4) approve a draft of the new form.
- **A link in the wrong direction:** (1) `unlink` as above; (2) `register` the NEWER PDF with `--supersedes <template id of the OLDER form>`; (3) review and approve a draft of the newer form. The older form stays in use until step 3.
- **Restore a retired map** (run `unlink` first if a newer form replaced it): (1) `register` the same PDF and map with exactly the `declared_version` of the map that was approved; (2) re-add the citations, review every field and citation; (3) `approve`. Citations are not copied: before `retire`, run `show` and keep each citation's `chunk_id` and `quote` (a replaced map shows as `superseded`, a retired one too); after step (1), re-add each with `cite`, then `review` it. If a citation is refused (`chunk is not an eligible source`, `not verbatim`, `template map is not a draft` or `field not found`: the field id belongs to another `register`), stop and tell Ivan. A restore means doing the review again from the register step, not an undo. If `approve` says `a newer revision of this form already has an approved map`, `unlink` is still missing (the map it names can be retired). If it says `template document version is not approved`, check that your version text matches exactly and register again with the exact text; if it already matches, stop and tell Ivan. Never run `approve-document` during a restore. On any other `approve` error, stop and tell Ivan. Never use another `declared_version` to get past a refusal.
- **A withdrawn revision** (the publisher withdraws the new PDF, so the old form must be in use). Before any change, run `show` on every template id you recorded for both PDFs. The old form NEEDS A RESTORE if none of its ids is `approved`. Stop, change nothing and tell Ivan if one of these is true: a later revision of the withdrawn form exists (check your records of every `register --supersedes` run); both PDFs are versions of one document; you may be missing a template id of the withdrawn PDF; the old form needs a restore and a citation of its retired map is no longer in `show` output or is refused; the old form needs a restore and you lack its PDF, map file or body short name. Then:
  1. `retire` the template of the withdrawn PDF that is `approved`, after checking its `source_filename` and `declared_version`. If none is approved, skip this step.
  2. `unlink --template-id <the old form's id that was passed to --supersedes> --reason <why>`. Never before step 1: `unlink` accepts that order, and both forms can end up approved; if you did, run step 1 now. If `unlink` says `the form has no revision to unlink` and the id is the old form's, there is no link to remove.
  3. Only if the old form needs a restore, restore it (above). The restore can still be refused (for example, a date rule); then no form is approved: tell Ivan at once.
  4. Finish only when `show` says no template of the withdrawn PDF is `approved` and one template of the old form is `approved`. After `withdraw-document` (step 5), `show` on the withdrawn PDF says `document_review_status: "withdrawn"`; `pending` means it was never approved.
  5. `withdraw-document --template-id <a template of the withdrawn PDF> --reason <why>`. It withdraws that `declared_version` of the PDF, which stops a new map of it being approved (`template document version is not approved`). Always run `retire` for its approved map first (step 1): `withdraw-document` leaves the map approved and prints a line saying so. Never run `approve-document`, `approve` or `register --supersedes` for the withdrawn PDF again, except `approve-document` on the same template to undo a `withdraw-document` run by mistake (run `show` first: check `source_filename` and `declared_version` before you withdraw).
- **Withdraw a PDF that replaces nothing** (the publisher withdraws a form and no older form takes over): (1) `show` the template; check `source_filename`, `declared_version` and `map_status`; (2) `retire` its approved map; (3) `withdraw-document --template-id <id> --reason <why>`; (4) `show` again: `map_status` is `superseded` and `document_review_status` is `withdrawn`. If another version of the same file is approved, it stays in use.
- **`retire` cannot be undone.** Before it, run `show` and check `source_filename`, `declared_version` and that `map_status` is `approved` (`template map is not approved` means it is a draft or already retired). A map retired by mistake is restored like any retired map: keep its citations from `show` first.
- **A middle edition that arrives late** (E1 replaced by E3, then E2 appears): (1) `unlink` with E1's id; (2) `register` E2 with `--supersedes <E1 template>`; (3) `register` E3 again with `--supersedes <E2 template>`. Approve nothing until step 3 succeeds. The E2 draft and the extra E3 draft are not for approval.
- Never register an altered copy of a PDF to get past a refusal.

## Gate 3: official-form fill end to end (offline)

    make e2e-hkcp PY=<python with the service dependencies>

Reads a source text (`tests/data/hkcp_test_dossier_source.txt`, invented), asks the local model (Ollama, `llama3.2:3b`, this machine only) which line states each dossier key and which words of it, checks every copy is verbatim in the source, fills the ORIGINAL DOCX, then checks: rule evidence against the source PDFs, determinism, only contracted fields touched, values read back, values traced to source spans, and a render by the pinned LibreOffice (`PIN` in `forms/e2e.py`). Exit 0 only when all pass (`verified` in `report.json`). `complete` is separate: it is false while a required field the engine may fill is blank (`blank_required_fields`). Fields only a person may complete (declarations, acknowledgement, signature, date) carry `organiser_only: true` and the form text that requires it in the contract; the run checks that text is on the form, and lists them in `for_organiser`. A field with `none_label` in the contract is `RESOLVED_NONE` when the source says so on a whole line ("No attachments.", "Attachments: none"): it stays blank, `resolved_none` in `report.json` holds the quote and span, and it is not in `blank_required_fields`. A source that is silent resolves nothing. The contract and its manifest (hashes of contract and form) live in `src/rag_api/forms/contracts/`; `report.json` records `contract_version`. The form is the regulator's file: it stays out of this public repo in `forms-private/<contract_version>/` (git-ignored), and the manifest hash proves it is the one the contract was built on. The output is `filled.docx` only when both are true, `filled.INCOMPLETE.docx` when verified but incomplete, `filled.UNVERIFIED.docx` otherwise. A key it cannot state with a verified span is `REVIEW_REQUIRED` in `report.json` and its field stays blank. The numeric rules (the daily hour cap) live in `src/rag_api/forms/rules/<body>_v1.json`; a second body is a second file. Verification proves provenance and placement, not meaning: the line label must name the item, but read every filled value against its source quote before use.
