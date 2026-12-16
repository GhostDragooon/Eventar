"""Ingestion worker (card B9-S3-C). Run from services/rag_api/:

    PYTHONPATH=src uv run python -m rag_api.worker.ingest [--once] [--version <uuid>]

Exit 0 when a claim was attempted (whatever the job's result); 3 when the database was unreachable
at requeue or claim; 1 on bad arguments. Each pass prints one JSON line on stderr: {"code":"no_job"} or
{"job_id","status","error_code","detail"}. Codes, ids and exception class names only, never file text.
"""

import argparse
import contextlib
import datetime
import hashlib
import json
import os
import socket
import sys
import threading
import time
import uuid
from pathlib import Path

import docx
import pypdf

from rag_api import store
from rag_api.chunkers.hierarchical import (
    canonical_text,
    chunk,
    coverage,
    path_flags,
    qc_chunks,
    section_paths,
)
from rag_api.parsers.docx import parse_docx
from rag_api.parsers.pdf import ParseError, parse_pdf, qc_parse
from rag_api.parsers.tables import table_plan
from rag_api.postgrest import PgError, send
from rag_api.privileged.client import privileged_client
from rag_api.versions import (
    CHUNK_VERSION,
    DOCX_PARSER_NAME,
    DOCX_PARSER_POLICY_VERSION,
    PARSER_NAME,
    PARSER_POLICY_VERSION,
    WORKER_VERSION,
)

LEASE_SECONDS = 120
HEARTBEAT_SECONDS = 30
IDLE_SECONDS = 5
MINIMAL = {"Prefer": "return=minimal"}
REP = {"Prefer": "return=representation"}


class Lost(Exception):
    """The lease is gone: stop with no further writes."""


class Cancelled(Exception):
    """A cancel was requested and seen at a checkpoint."""


class JobFail(Exception):
    def __init__(self, code: str, retriable: bool, detail: str):
        super().__init__(code)
        self.code, self.retriable, self.detail = code, retriable, detail


class Db:
    def __init__(self, client):
        self.client = client

    def rpc(self, name: str, **args):
        return send(self.client, "POST", f"/rest/v1/rpc/{name}", json=args)

    def get(self, table: str, **params) -> list:
        return send(self.client, "GET", f"/rest/v1/{table}", params=params)

    def insert(self, table: str, rows, returning: bool = False):
        return send(self.client, "POST", f"/rest/v1/{table}", json=rows, headers=REP if returning else MINIMAL)

    def patch(self, table: str, row: dict, returning: bool = False, **params):
        return send(self.client, "PATCH", f"/rest/v1/{table}", params=params, json=row,
                    headers=REP if returning else MINIMAL)

    def delete(self, table: str, **params):
        return send(self.client, "DELETE", f"/rest/v1/{table}", params=params, headers=MINIMAL)


def sha_bytea(text: str) -> str:
    return "\\x" + hashlib.sha256(text.encode("utf-8")).hexdigest()


def set_version_status(db: Db, version_id: str, status: str) -> None:
    db.patch("document_versions", {"processing_status": status}, id=f"eq.{version_id}")


def cleanup_candidates(db: Db, job_id: str) -> None:
    """Rejects this job's candidate and qc_passed runs, after deleting their rows. Never the active run."""
    runs = db.get("parse_runs", processing_job_id=f"eq.{job_id}", status="in.(candidate,qc_passed)",
                  select="id,warnings,document_version_id")
    if not runs:
        return
    active = db.get("document_versions", id=f"eq.{runs[0]['document_version_id']}", select="active_parse_run_id")
    active_id = active[0]["active_parse_run_id"] if active else None
    for run in runs:
        if run["id"] == active_id:
            continue
        db.delete("chunks", parse_run_id=f"eq.{run['id']}", parent_chunk_id="not.is.null")
        db.delete("chunks", parse_run_id=f"eq.{run['id']}")
        db.delete("parsed_elements", parse_run_id=f"eq.{run['id']}")
        db.patch("parse_runs", {"status": "rejected",
                                "warnings": [*(run.get("warnings") or []), {"code": "attempt_cleanup"}]},
                 id=f"eq.{run['id']}")


class Heartbeat(threading.Thread):
    """Renews the lease every 30 s on its own client. Sets `cancel` on true, `lost` on 55000."""

    def __init__(self, job_id: str, worker_id: str):
        super().__init__(daemon=True)
        self.job_id, self.worker_id = job_id, worker_id
        self.cancel, self.lost, self.stop = threading.Event(), threading.Event(), threading.Event()

    def run(self):
        with privileged_client() as client:
            db = Db(client)
            while not self.stop.wait(HEARTBEAT_SECONDS):
                try:
                    if db.rpc("rag_heartbeat_processing_job", p_job_id=self.job_id, p_worker_id=self.worker_id,
                              p_lease_seconds=LEASE_SECONDS):
                        self.cancel.set()
                except PgError as exc:
                    if exc.code == "55000":
                        self.lost.set()
                        return


def process(db: Db, worker_id: str, job_id: str, version_id: str, beat) -> None:
    """Steps 1 to 5 of the card. `beat` exposes `cancel` and `lost` events."""

    def checkpoint():
        # The thread's flags can be up to 30 s old, so each checkpoint also renews the lease itself: a worker
        # whose lease expired must not go on to write rows that a newer attempt now owns.
        if beat.lost.is_set():
            raise Lost()
        try:
            if db.rpc("rag_heartbeat_processing_job", p_job_id=job_id, p_worker_id=worker_id,
                      p_lease_seconds=LEASE_SECONDS):
                beat.cancel.set()
        except PgError as exc:
            if exc.code == "55000":
                raise Lost() from None
            raise
        if beat.cancel.is_set():
            raise Cancelled()

    def advance(to: str):
        db.rpc("rag_advance_processing_job", p_job_id=job_id, p_worker_id=worker_id, p_to_status=to)

    # 1. Start.
    set_version_status(db, version_id, "parsing")
    cleanup_candidates(db, job_id)

    # 2. Source.
    checkpoint()
    version = db.get("document_versions", id=f"eq.{version_id}",
                     select="declared_version,effective_from,documents(source_filename,source_sha256,storage_path,body_id)")[0]
    doc = version["documents"]
    sha = doc["storage_path"].removeprefix("local:")
    try:
        data = store.get(sha)
    except (FileNotFoundError, ValueError) as exc:
        raise JobFail("SOURCE_MISSING", False, type(exc).__name__) from None
    if hashlib.sha256(data).hexdigest() != doc["source_sha256"].removeprefix("\\x"):
        raise JobFail("SOURCE_HASH_MISMATCH", False, "HashMismatch")

    # 3. Parse.
    checkpoint()
    is_docx = data[:2] == b"PK"
    parser_name, parser_version, policy = ((DOCX_PARSER_NAME, docx.__version__, DOCX_PARSER_POLICY_VERSION) if is_docx
                                           else (PARSER_NAME, pypdf.__version__, PARSER_POLICY_VERSION))
    try:
        exclude, rows, held_warnings = ({}, [], []) if is_docx else table_plan(data, doc["source_sha256"].removeprefix("\\x"))
    except ImportError as exc:  # a table page needs both parsers (parse dependency group)
        raise JobFail("TABLE_PARSER_MISSING", False, type(exc).__name__) from None
    try:
        result = parse_docx(data) if is_docx else parse_pdf(data, exclude, rows)
    except ParseError as exc:
        raise JobFail("PARSE_ERROR", False, type(exc).__name__) from None
    ok, qc_code, quality, qc_warnings = qc_parse(result)
    qc_warnings = [*held_warnings, *qc_warnings]
    run = db.insert("parse_runs", {
        "document_version_id": version_id, "processing_job_id": job_id, "parser_name": parser_name,
        "parser_version": parser_version, "parser_policy_version": policy,
        "status": "candidate" if ok else "rejected", "warnings": [*result.warnings, *qc_warnings],
        "quality_results": quality}, returning=True)[0]
    run_id = run["id"]
    if not ok:
        if qc_code == "QC_OCR_REQUIRED":
            db.patch("document_versions", {"ocr_status": "suspected"}, id=f"eq.{version_id}")
        raise JobFail(qc_code, False, "QcFailure")
    paths = section_paths(result.elements)
    element_ids = [str(uuid.uuid4()) for _ in result.elements]
    db.insert("parsed_elements", [{
        "id": element_ids[i], "document_version_id": version_id, "parse_run_id": run_id,
        "ordinal": e.ordinal, "element_type": e.element_type, "section_path": paths[i],
        "page_start": e.page, "page_end": e.page,
        "location": {"page": e.page, "line_start": e.line_start, "line_end": e.line_end},
        "text": e.text, "content_sha256": sha_bytea(e.text),
        "parser_name": parser_name, "parser_version": parser_version} for i, e in enumerate(result.elements)])
    db.patch("parse_runs", {"status": "qc_passed"}, id=f"eq.{run_id}")
    advance("parsed")
    advance("chunking")

    # 4. Chunk.
    checkpoint()
    body = db.get("accrediting_bodies", id=f"eq.{doc['body_id']}", select="short_name") if doc.get("body_id") else []
    chunks = chunk(result.elements, body_short_name=body[0]["short_name"] if body else None,
                   source_title=Path(doc["source_filename"]).stem, declared_version=version["declared_version"],
                   effective_from=version["effective_from"])
    chunk_set_id = str(uuid.uuid4())
    chunk_ids = [str(uuid.uuid4()) for _ in chunks]

    rows_of = {e.ordinal: e.ref and {k: v for k, v in e.ref.items() if k != "embed"} for e in result.elements}

    def row(c):
        return {
            "id": chunk_ids[c.key], "document_version_id": version_id, "parse_run_id": run_id,
            "chunk_set_id": chunk_set_id, "chunk_version": CHUNK_VERSION,
            "parent_chunk_id": None if c.parent_key is None else chunk_ids[c.parent_key],
            "ordinal": c.ordinal, "section_path": c.section_path, "page_start": c.page_start, "page_end": c.page_end,
            "location": rows_of[c.element_ordinals[0]] or {"page_start": c.page_start, "page_end": c.page_end},
            "text": c.text, "text_for_embedding": c.text_for_embedding, "content_sha256": sha_bytea(c.text),
            "character_start": c.character_start, "character_end": c.character_end, "token_count": c.token_count,
            "language": "en", "content_type": "table" if rows_of[c.element_ordinals[0]] else "text",
            "parse_element_ids": [element_ids[o] for o in c.element_ordinals], "is_table": bool(rows_of[c.element_ordinals[0]])}

    parents = [row(c) for c in chunks if c.parent_key is None]
    children = [row(c) for c in chunks if c.parent_key is not None]
    if parents:
        db.insert("chunks", parents)
    if children:
        db.insert("chunks", children)
    passed, chunk_code = qc_chunks(chunks, canonical_text(result.elements))
    if not passed:
        raise JobFail(chunk_code, False, "QcFailure")
    gaps, skipped = coverage(result.elements, chunks, doc["source_sha256"].removeprefix("\\x"))
    if gaps:  # ordinals and the run id only: no source text in the job record (Hard Rule 10)
        db.patch("parse_runs", {"quality_results": {**quality, "skipped_blocks": skipped, "coverage_gaps": gaps}},
                 id=f"eq.{run_id}")
        raise JobFail("QC_COVERAGE_GAP", False,
                      f"QcFailure: {len(gaps)} element(s) in no chunk, first ordinal {gaps[0]}, parse run {run_id}")
    advance("chunked")

    # 5. Activate. No cancel checkpoint after this starts.
    checkpoint()
    db.patch("parse_runs", {"status": "superseded"}, document_version_id=f"eq.{version_id}",
             status="eq.approved", id=f"neq.{run_id}")
    approved = db.patch("parse_runs", {"status": "approved", "approved_by": None,
                                       "quality_results": {**quality, "skipped_blocks": skipped,
                                                           "path_flags": path_flags(result.elements, chunks)},
                                       "approved_at": datetime.datetime.now(datetime.UTC).isoformat()},
                        returning=True, id=f"eq.{run_id}", status="eq.qc_passed")
    if not approved:  # a newer attempt already rejected this run
        raise Lost()
    db.patch("document_versions", {"active_parse_run_id": run_id, "active_chunk_set_id": chunk_set_id,
                                   "parser_policy_version": policy, "processing_status": "indexed"}, id=f"eq.{version_id}")
    db.rpc("rag_complete_processing_job", p_job_id=job_id, p_worker_id=worker_id)


def fail(db: Db, worker_id: str, job_id: str, version_id: str, code: str, detail: str, retriable: bool) -> str:
    """Records the failure; returns the job's new status, or 'fail_unrecorded'."""
    try:
        status = db.rpc("rag_fail_processing_job", p_job_id=job_id, p_worker_id=worker_id, p_error_code=code,
                        p_error_detail_redacted=detail, p_retriable=retriable)
        if status != "queued":
            set_version_status(db, version_id, status)
        return status
    except Exception:  # noqa: BLE001 - the lease expiry is the fallback
        print(json.dumps({"code": "fail_unrecorded", "job_id": job_id}), file=sys.stderr)
        return "fail_unrecorded"


def run_job(db: Db, worker_id: str, job_id: str, version_id: str, beat=None) -> dict:
    """Runs one claimed job to a recorded end, or stops with no writes when the lease is lost.
    Returns the outcome line main() prints: job_id, status, error_code, detail."""
    own = beat is None
    if own:
        beat = Heartbeat(job_id, worker_id)
        beat.start()
    out = {"job_id": job_id, "status": "indexed", "error_code": None, "detail": None}

    def failed(code, detail, retriable):
        status = fail(db, worker_id, job_id, version_id, code, detail, retriable)
        out.update(status=status, error_code=code, detail=detail)
        if status not in ("queued", "fail_unrecorded"):
            # Only after the fail is recorded: a terminal job has no other owner whose rows this could delete.
            # Best effort; a retry cleans them anyway.
            with contextlib.suppress(Exception):
                cleanup_candidates(db, job_id)

    try:
        try:
            process(db, worker_id, job_id, version_id, beat)
        except Cancelled:
            cleanup_candidates(db, job_id)
            db.rpc("rag_finish_cancelled_job", p_job_id=job_id, p_worker_id=worker_id)
            set_version_status(db, version_id, "cancelled")
            out["status"] = "cancelled"
    except Lost:
        out["status"] = "lease_lost"
    except JobFail as exc:
        failed(exc.code, exc.detail, exc.retriable)
    except PgError as exc:
        if exc.code == "55000":
            beat.lost.set()
            out["status"] = "lease_lost"
        elif exc.retriable:
            failed("DB_UNAVAILABLE", "PgError", True)
        else:
            failed("INTERNAL_ERROR", "PgError", False)
    except Exception as exc:  # noqa: BLE001 - any other failure is recorded, never raised past the worker
        failed("INTERNAL_ERROR", type(exc).__name__, False)
    finally:
        if own:
            beat.stop.set()
    return out


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="rag_api.worker.ingest")
    parser.add_argument("--once", action="store_true")
    parser.add_argument("--version", type=uuid.UUID)
    try:
        args = parser.parse_args(argv)
    except SystemExit:
        return 1
    worker_id = f"ingest-{socket.gethostname()}-{os.getpid()}"
    while True:
        with privileged_client() as client:
            db = Db(client)
            try:
                db.rpc("rag_requeue_expired_jobs")
                rows = db.rpc("rag_claim_processing_job", p_worker_id=worker_id, p_worker_version=WORKER_VERSION,
                              p_parser_policy_version=PARSER_POLICY_VERSION, p_chunk_version=CHUNK_VERSION,
                              p_job_type="ingest", p_lease_seconds=LEASE_SECONDS,
                              p_document_version_id=str(args.version) if args.version else None)
            except PgError:
                print(json.dumps({"code": "db_unavailable"}), file=sys.stderr)
                return 3
            if rows:
                outcome = run_job(db, worker_id, rows[0]["job_id"], rows[0]["document_version_id"])
            else:
                outcome = {"code": "no_job"}
            print(json.dumps(outcome), file=sys.stderr, flush=True)
        if args.once:
            return 0
        if not rows:
            time.sleep(IDLE_SECONDS)


if __name__ == "__main__":
    sys.exit(main())
