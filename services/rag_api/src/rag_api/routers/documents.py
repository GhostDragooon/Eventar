"""Registration and processing-job routes (B9-S3-C)."""

import datetime
import logging
from pathlib import Path
from typing import Annotated, Literal
from uuid import UUID

import httpx
from fastapi import APIRouter, Body, Depends, Header, Response
from pydantic import BaseModel, field_validator

from rag_api import store
from rag_api.api import MAX_BODY_BYTES, ApiError, Caller, current_caller
from rag_api.postgrest import PgError, send
from rag_api.privileged.client import privileged_client
from rag_api.user_scoped.client import user_client
from rag_api.versions import (
    CHUNK_VERSION,
    DOCX_PARSER_POLICY_VERSION,
    PARSER_POLICY_VERSION,
)

router = APIRouter()
log = logging.getLogger("rag_api")
REP = {"Prefer": "return=representation"}
JOB_FIELDS = ("id,document_version_id,processing_status,current_stage,attempt_count,maximum_attempts,"
              "error_code,next_attempt_at,completed_at,cancel_requested_at")


def api_error(exc: PgError, *, active_conflict: bool = False) -> ApiError:
    code = exc.code or ""
    if code == "55000":
        return ApiError(409, "JOB_STATE")
    if code == "P0002":
        return ApiError(404, "NOT_FOUND")
    if code == "23505":
        return ApiError(409, "JOB_ALREADY_ACTIVE" if active_conflict else "CONFLICT")
    if code == "22023" or code.startswith("23"):
        return ApiError(400, "INVALID_REQUEST")
    if code == "42501":
        return ApiError(403, "NOT_AUTHORISED")
    return ApiError(503, "DB_UNAVAILABLE") if exc.retriable else ApiError(500, "DATABASE_ERROR")


def writer(caller: Annotated[Caller, Depends(current_caller)]) -> Caller:
    if caller.staff.role != "eventar_staff":
        raise ApiError(403, "NOT_AUTHORISED")
    return caller


def actor(caller: Caller) -> dict:
    return {"p_actor": caller.claims["sub"], "p_actor_role": caller.staff.role}


def hex_sha(value: str) -> str:
    return value.removeprefix("\\x")


def get_version(client: httpx.Client, version_id: UUID) -> dict:
    rows = send(client, "GET", "/rest/v1/document_versions",
                params={"id": f"eq.{version_id}", "select": "id,review_status"})
    if not rows:
        raise ApiError(404, "NOT_FOUND")
    return rows[0]


DOCX_MIME = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"


@router.post("/documents")
def register_document(
    caller: Annotated[Caller, Depends(writer)],
    response: Response,
    filename: str,
    body_short_name: str,
    family: Literal["body_rule_source", "accreditation_letter"],
    declared_version: str,
    effective_from: datetime.date | None = None,
    data: Annotated[bytes, Body(media_type="application/pdf")] = b"",
) -> dict:
    name = Path(filename).name
    version_label = declared_version.strip()
    is_docx = name.lower().endswith(".docx")
    if not (is_docx or name.lower().endswith(".pdf")) or not version_label:
        raise ApiError(400, "INVALID_REQUEST")
    if len(data) > MAX_BODY_BYTES or not data.startswith(b"PK" if is_docx else b"%PDF-"):
        raise ApiError(400, "INVALID_FILE")
    effective = effective_from.isoformat() if effective_from else None
    try:
        with privileged_client() as c:
            bodies = send(c, "GET", "/rest/v1/accrediting_bodies",
                          params={"short_name": f"eq.{body_short_name}", "select": "id"})
            if len(bodies) != 1:
                raise ApiError(400, "UNKNOWN_BODY")
            body_id = bodies[0]["id"]
            try:
                sha = store.put(data)
            except (OSError, RuntimeError):
                log.warning("store put failed")
                raise ApiError(500, "STORE_ERROR") from None
            storage_path = f"local:{sha}"
            docs = send(c, "GET", "/rest/v1/documents",
                        params={"storage_path": f"eq.{storage_path}", "select": "id,family,body_id"})
            if docs:
                doc = docs[0]
                if doc["family"] != family:
                    raise ApiError(409, "FAMILY_MISMATCH")
                if doc["body_id"] != body_id:
                    raise ApiError(409, "BODY_MISMATCH")
            else:
                doc = send(c, "POST", "/rest/v1/documents", headers=REP, json={
                    "scope_type": "global_authority", "body_id": body_id, "family": family,
                    "source_filename": name, "source_mime": DOCX_MIME if is_docx else "application/pdf",
                    "source_sha256": "\\x" + sha, "storage_path": storage_path,
                    "created_by": caller.claims["sub"]})[0]
            versions = send(c, "GET", "/rest/v1/document_versions", params={
                "document_id": f"eq.{doc['id']}", "declared_version": f"eq.{version_label}",
                "select": "id,effective_from"})
            if versions:
                version = versions[0]
                if version["effective_from"] is not None and effective is not None and version["effective_from"] != effective:
                    raise ApiError(409, "VERSION_MISMATCH")
                response.status_code = 200
            else:
                version = send(c, "POST", "/rest/v1/document_versions", headers=REP, json={
                    "document_id": doc["id"], "declared_version": version_label,
                    "parser_policy_version": DOCX_PARSER_POLICY_VERSION if is_docx else PARSER_POLICY_VERSION,
                    "effective_from": effective})[0]
                response.status_code = 201
    except PgError as exc:
        raise api_error(exc) from None
    return {"document_id": doc["id"], "document_version_id": version["id"],
            "source_sha256": sha, "storage_path": storage_path}


class Approval(BaseModel):
    approval_basis: str

    @field_validator("approval_basis")
    @classmethod
    def _non_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("approval_basis is blank")
        return value


@router.post("/document_versions/{version_id}/approve")
def approve_version(version_id: UUID, body: Approval, caller: Annotated[Caller, Depends(writer)]) -> dict:
    try:
        with privileged_client() as c:
            get_version(c, version_id)
            send(c, "POST", "/rest/v1/rpc/rag_record_document_approval", json={
                "p_document_version_id": str(version_id), "p_approval_status": "approved",
                "p_approval_basis": body.approval_basis, **actor(caller)})
    except PgError as exc:
        raise api_error(exc) from None
    return {"document_version_id": str(version_id), "review_status": "approved"}


@router.post("/documents/{version_id}/processing_jobs", status_code=202)
def enqueue_job(
    version_id: UUID,
    caller: Annotated[Caller, Depends(writer)],
    idempotency_key: Annotated[str | None, Header()] = None,
) -> dict:
    key = idempotency_key or f"ingest:{version_id}:{PARSER_POLICY_VERSION}:{CHUNK_VERSION}"
    try:
        with privileged_client() as c:
            if get_version(c, version_id)["review_status"] != "approved":
                raise ApiError(409, "NOT_APPROVED")
            job_id = send(c, "POST", "/rest/v1/rpc/rag_enqueue_processing_job", json={
                "p_document_version_id": str(version_id), "p_job_type": "ingest",
                "p_idempotency_key": key, **actor(caller)})
            jobs = send(c, "GET", "/rest/v1/processing_jobs",
                        params={"id": f"eq.{job_id}", "select": "processing_status"})
    except PgError as exc:
        raise api_error(exc, active_conflict=True) from None
    return {"job_id": job_id, "processing_status": jobs[0]["processing_status"],
            "status_url": f"/processing_jobs/{job_id}"}


@router.get("/processing_jobs/{job_id}")
def read_job(job_id: UUID, caller: Annotated[Caller, Depends(current_caller)]) -> dict:
    try:
        with user_client(caller.token) as c:
            rows = send(c, "GET", "/rest/v1/processing_jobs", params={"id": f"eq.{job_id}", "select": JOB_FIELDS})
    except PgError as exc:
        raise api_error(exc) from None
    if not rows:
        raise ApiError(404, "NOT_FOUND")
    j = rows[0]
    return {"job_id": j["id"], "document_version_id": j["document_version_id"],
            "processing_status": j["processing_status"], "current_stage": j["current_stage"],
            "attempt_count": j["attempt_count"], "maximum_attempts": j["maximum_attempts"],
            "error_code": j["error_code"], "next_attempt_at": j["next_attempt_at"],
            "completed_at": j["completed_at"], "cancel_requested": j["cancel_requested_at"] is not None}


@router.post("/processing_jobs/{job_id}/retry")
def retry_job(job_id: UUID, caller: Annotated[Caller, Depends(writer)]) -> dict:
    try:
        with privileged_client() as c:
            send(c, "POST", "/rest/v1/rpc/rag_retry_processing_job", json={"p_job_id": str(job_id), **actor(caller)})
    except PgError as exc:
        raise api_error(exc, active_conflict=True) from None
    return {"job_id": str(job_id), "processing_status": "queued"}


@router.post("/processing_jobs/{job_id}/cancel")
def cancel_job(job_id: UUID, caller: Annotated[Caller, Depends(writer)]) -> dict:
    try:
        with privileged_client() as c:
            status = send(c, "POST", "/rest/v1/rpc/rag_request_job_cancel", json={"p_job_id": str(job_id), **actor(caller)})
    except PgError as exc:
        raise api_error(exc) from None
    return {"job_id": str(job_id), "processing_status": status, "cancel_requested": True}
