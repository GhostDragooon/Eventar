"""Card B9-S3-E. Run from services/rag_api/ against a running rag_api (default port 8100):

    RAG_STAFF_JWT=<eventar_staff token> PYTHONPATH=src uv run python -m evaluation.tools.ingest_corpus

Needs the three Supabase variables (README, Run) and RAG_STAFF_JWT. Registers, approves, queues and ingests every approved PDF of evaluation/corpus_manifest.json found in
<repo root>/scratch-demo/rag-corpus/. Safe to run again: a version already approved or indexed is not repeated.
Prints one line per file (the worker also prints one JSON line per run on stderr). Needs the same RAG_STORE_DIR as the API.
Exit 1: missing token or file, a file that differs from the manifest, readable private
documents, or a job that did not end `indexed`. A DOCX is skipped (Stage 5).
"""

import argparse
import hashlib
import json
import os
import sys
import time
from pathlib import Path

import httpx

from evaluation.pipelines import private_versions

ROOT = Path(__file__).resolve().parents[4]
CORPUS = ROOT / "scratch-demo" / "rag-corpus"
MANIFEST = Path(__file__).resolve().parents[1] / "corpus_manifest.json"
BASIS = "B9-S2-B manifest, approved by Ivan 2026-12-08"
ROUNDS, WAIT_SECONDS = 5, 70
MAX_ROWS = 1000  # supabase/config.toml max_rows: a longer answer is cut without an error
DONE = {"indexed", "processing_failed", "qc_failed", "cancelled"}


class Stop(Exception):
    pass


def ingest_once(version_id: str) -> None:
    from rag_api.worker import ingest  # lazy: importing the worker needs the Supabase variables

    if ingest.main(["--once", "--version", version_id]) != 0:
        raise Stop("the worker could not reach the database: check `supabase status`")


def read_version(token: str, version_id: str) -> dict:
    from rag_api.postgrest import send
    from rag_api.user_scoped.client import user_client

    with user_client(token) as c:
        rows = send(c, "GET", "/rest/v1/document_versions", params={
            "id": f"eq.{version_id}", "select": "review_status,active_chunk_set_id"})
        version = rows[0]
        chunks = []
        if version["active_chunk_set_id"]:
            chunks = send(c, "GET", "/rest/v1/chunks", params={
                "chunk_set_id": f"eq.{version['active_chunk_set_id']}", "parent_chunk_id": "not.is.null",
                "select": "id", "limit": "10000"})
        if len(chunks) >= MAX_ROWS:
            raise Stop(f"the chunk list reached {MAX_ROWS} rows (the PostgREST cap), so the count is not trusted")
    return {**version, "child_chunks": len(chunks)}


def call(client: httpx.Client, method: str, path: str, **kwargs) -> dict:
    try:
        r = client.request(method, path, **kwargs)
    except httpx.HTTPError as error:
        raise Stop(f"API not reachable at {client.base_url} ({type(error).__name__}): start it on that port, or set RAG_API_URL") from error
    if r.status_code >= 300:
        try:
            code = r.json().get("error")
        except ValueError:
            code = None
        hint = {401: ": sign in again (a token lasts about an hour)", 403: ": the token must belong to an eventar_staff user"}
        raise Stop(f"{method} {path.split('?')[0]}: HTTP {r.status_code} {code or ''}".strip() + hint.get(r.status_code, ""))
    return r.json()


def ingest_file(client: httpx.Client, token: str, entry: dict, data: bytes) -> tuple[str, int]:
    """Returns (job status, child chunk count)."""
    reg = call(client, "POST", "/documents", content=data, headers={"Content-Type": "application/pdf"}, params={
        "filename": entry["filename"], "body_short_name": entry["body_short_name"], "family": entry["family"],
        "declared_version": entry["declared_version"] or "unversioned"})
    vid = reg["document_version_id"]
    state = read_version(token, vid)
    if state["review_status"] != "approved":
        call(client, "POST", f"/document_versions/{vid}/approve", json={"approval_basis": BASIS})
    job = call(client, "POST", f"/documents/{vid}/processing_jobs")
    status = job["processing_status"]
    for n in range(ROUNDS):
        if status in DONE:
            break
        ingest_once(vid)
        job = call(client, "GET", f"/processing_jobs/{job['job_id']}")
        status = job["processing_status"]
        if status == "queued" and job["next_attempt_at"] and n < ROUNDS - 1:
            print(f"{entry['filename']} waiting {WAIT_SECONDS} s for a retry", flush=True)
            time.sleep(WAIT_SECONDS)  # a retriable failure queued the job for later
    return status, read_version(token, vid)["child_chunks"]


def main(argv: list[str] | None = None) -> int:
    argparse.ArgumentParser(prog="evaluation.tools.ingest_corpus", description=__doc__).parse_args(argv)
    token = os.environ.get("RAG_STAFF_JWT")
    if not token:
        print("RAG_STAFF_JWT is not set: sign in as an eventar_staff user (README, Retrieval) and export it", file=sys.stderr)
        return 1
    base = os.environ.get("RAG_API_URL", "http://127.0.0.1:8100")
    try:
        private = private_versions(token)
    except Exception as error:  # noqa: BLE001 - missing variables, expired token or database error: all stop the run
        print(f"cannot check for private documents: {type(error).__name__}: {error}. Run from services/rag_api with PYTHONPATH=src "
              "and the three Supabase variables; PGRST301 or PGRST303 means the token is invalid or expired: sign in again", file=sys.stderr)
        return 1
    if private:
        print("indexed organisation_private documents are readable by this token: " + "; ".join(private), file=sys.stderr)
        return 1
    failed = False
    with httpx.Client(base_url=base, headers={"Authorization": f"Bearer {token}"}, timeout=60.0) as client:
        for entry in json.loads(MANIFEST.read_text()):
            name = entry["filename"]
            if entry["file_type"] != "pdf":
                print(f"{name} skipped (DOCX until Stage 5)")
                continue
            if entry["metadata_review"] != "approved":
                print(f"{name} not ingested: manifest metadata_review is not approved")
                failed = True
                continue
            path = CORPUS / name
            if not path.is_file():
                print(f"{name} missing from {CORPUS}: get the file named in docs/plans/rag/B9-S2-B.md")
                failed = True
                continue
            data = path.read_bytes()
            if hashlib.sha256(data).hexdigest() != entry["source_sha256"]:
                print(f"{name} differs from the manifest sha256: get the file named in docs/plans/rag/B9-S2-B.md; do not edit the manifest")
                failed = True
                continue
            try:
                status, chunks = ingest_file(client, token, entry, data)
            except Stop as error:
                print(f"{name} error {error}")
                failed = True
                continue
            print(f"{name} {status} {chunks}")
            failed = failed or status != "indexed"
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
