"""POST /retrieve (B9-S3-D): lexical retrieval behind the Stage 3 gate, traced. Never imports rag_api.privileged."""

import datetime
import logging
import time
import uuid
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, Field, field_validator

from rag_api import gate
from rag_api.api import ApiError, Caller, current_caller
from rag_api.auth.authorise import authorise
from rag_api.postgrest import PgError, send
from rag_api.redact import redact
from rag_api.retrievers import fts
from rag_api.user_scoped.client import user_client
from rag_api.versions import CHUNK_VERSION, GATE_VERSION, PARSER_POLICY_VERSION, RETRIEVER_VERSION

router = APIRouter()
log = logging.getLogger("rag_api")
Family = Literal["body_rule_source", "accreditation_letter"]
PIPELINE = {"parser_policy": PARSER_POLICY_VERSION, "chunker": CHUNK_VERSION, "embedding_index": None,
            "retriever": RETRIEVER_VERSION, "reranker": None, "gate": GATE_VERSION}
CHUNK_FIELDS = ("id,text,content_sha256,character_start,character_end,page_start,page_end,section_path,"
                "document_version_id,chunk_set_id,document_versions(active_chunk_set_id,declared_version,effective_from,effective_to,review_status,"
                "lifecycle_status,ocr_status,documents(source_filename,family,source_sha256))")


class ClientContext(BaseModel):
    model_config = ConfigDict(extra="forbid")
    rule_pack_version_id: UUID | None = None
    relevant_date: datetime.date | None = None


class RetrieveRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    query: str
    use_case: Literal["rule_lookup", "source_location", "version_comparison", "pack_authoring_support"]
    document_families: list[Family] = Field(min_length=1)
    client_context: ClientContext = Field(default_factory=ClientContext)
    response_mode: Literal["production", "evaluation"] = "production"

    @field_validator("query")
    @classmethod
    def _query(cls, v: str) -> str:
        v = v.strip()
        if not 1 <= len(v) <= 500 or "\x00" in v:
            raise ValueError("query must be 1 to 500 characters, with no NUL")
        return v

    @field_validator("document_families")
    @classmethod
    def _unique(cls, v: list[str]) -> list[str]:
        if len(set(v)) != len(v):
            raise ValueError("document_families must be unique")
        return v


def db_error(exc: PgError) -> ApiError:
    if exc.code == "42501":
        return ApiError(403, "NOT_AUTHORISED")
    return ApiError(503, "DB_UNAVAILABLE") if exc.retriable else ApiError(500, "DATABASE_ERROR")


@router.post("/retrieve")
def retrieve(req: RetrieveRequest, caller: Annotated[Caller, Depends(current_caller)]) -> dict:
    staff = caller.staff
    if not authorise(staff.role, req.use_case):
        raise ApiError(403, "NOT_AUTHORISED")
    if req.response_mode == "evaluation" and staff.role != "eventar_staff":
        raise ApiError(403, "NOT_AUTHORISED")

    families = list(req.document_families)
    candidates: list[dict] = []
    rows: list[dict] = []
    status, reasons = "pass", []
    db_ms = 0.0
    started = time.perf_counter()
    with user_client(caller.token) as client:
        def read(fn, *args, **kwargs):
            nonlocal db_ms
            t = time.perf_counter()
            try:
                return fn(*args, **kwargs)
            except PgError as exc:
                raise db_error(exc) from None
            finally:
                db_ms += time.perf_counter() - t

        try:
            gate.check_scope(staff.organisation_id)
            gate.check_active_index(read(send, client, "GET", "/rest/v1/document_versions", params={
                "select": "id,documents!inner(family)", "active_chunk_set_id": "not.is.null",
                "documents.family": f"in.({','.join(families)})", "limit": "1"}))
            candidates = read(fts.search, client, req.query, families)
            kept = gate.check_candidates(candidates, staff.organisation_id)
            ids = gate.pick(kept, req.response_mode)
            fetched = read(send, client, "GET", "/rest/v1/chunks",
                           params={"id": f"in.({','.join(ids)})", "select": CHUNK_FIELDS})
            rows = gate.check_results(ids, fetched or [], kept)
        except gate.GateFail as fail:
            status, reasons, rows = "fail", [fail.code], []

        lexical_ranks = {str(c["chunk_id"]): i for i, c in enumerate(candidates, 1)}
        total_ms = (time.perf_counter() - started) * 1000
        query_id = str(uuid.uuid4())
        try:
            send(client, "POST", "/rest/v1/rpc/rag_record_retrieval_trace", json={
                "p_query_id": query_id, "p_redacted_query": redact(req.query), "p_use_case": req.use_case,
                "p_candidate_chunk_ids": list(lexical_ranks), "p_lexical_ranks": lexical_ranks,
                "p_gate_status": status, "p_gate_reasons": reasons, "p_pipeline_versions": PIPELINE,
                "p_latency_by_stage": {"retrieve_ms": round(db_ms * 1000, 1),
                                       "gate_ms": round(total_ms - db_ms * 1000, 1)}})
        except PgError as exc:
            log.warning("trace failed code=%s", exc.code)
            raise ApiError(503, "TRACE_UNAVAILABLE") from None

    log.info("retrieve query_id=%s status=%s reasons=%s", query_id, status, reasons)
    out = {
        "query_id": query_id,
        "status": status,
        "gate_reason_codes": reasons,
        "resolved_scope": {"use_case": req.use_case, "document_families": families, "temporal_basis": "current"},
        "results": [gate.result(r, req.response_mode) for r in rows],
        "pipeline_versions": PIPELINE,
    }
    if req.response_mode == "evaluation":
        out["stored_text_matches"] = [gate.stored_text_matches(r) for r in rows]
        out["lexical_ranks"] = lexical_ranks
    return out
