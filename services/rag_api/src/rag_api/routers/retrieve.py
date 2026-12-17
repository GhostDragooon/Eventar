"""POST /retrieve (B9-S3-D, B9-S4-C): lexical or hybrid retrieval behind the gate, traced. Never imports rag_api.privileged."""

import datetime
import logging
import re
import time
import uuid
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from rag_api import embedders, gate, rerankers, scope, settings
from rag_api.api import ApiError, Caller, current_caller
from rag_api.auth.authorise import authorise
from rag_api.postgrest import PgError, send
from rag_api.redact import redact
from rag_api.retrievers import fts, fusion, vector
from rag_api.user_scoped.client import user_client
from rag_api.versions import (
    CHUNK_VERSION,
    GATE_RERANK_VERSION,
    GATE_VERSION,
    HYBRID_RETRIEVER_VERSION,
    PARSER_POLICY_VERSION,
    RETRIEVER_VERSION,
)

router = APIRouter()
log = logging.getLogger("rag_api")
Family = Literal["body_rule_source", "accreditation_letter"]
PIPELINE = {"parser_policy": PARSER_POLICY_VERSION, "chunker": CHUNK_VERSION, "embedding_index": None, "embedding_version": None,
            "retriever": RETRIEVER_VERSION, "reranker": None, "gate": GATE_VERSION}  # the lexical-only path
STORAGE_TABLE = re.compile(r"^emb_[0-9a-f]{8}$")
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
    evaluation_embedding_index_id: UUID | None = None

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

    @model_validator(mode="after")
    def _override_only_in_evaluation(self):
        if self.evaluation_embedding_index_id is not None and self.response_mode != "evaluation":
            raise ValueError("evaluation_embedding_index_id needs response_mode evaluation")
        return self


def db_error(exc: PgError) -> ApiError:
    if exc.code == "42501":
        return ApiError(403, "NOT_AUTHORISED")
    return ApiError(503, "DB_UNAVAILABLE") if exc.retriable else ApiError(500, "DATABASE_ERROR")


def resolve(client, families: list[str], index_id: UUID | None) -> list[dict]:
    try:
        return send(client, "POST", "/rest/v1/rpc/rag_resolve_embedding_index",
                    json={"p_families": families, "p_index_id": str(index_id) if index_id else None}) or []
    except PgError as exc:
        if exc.code == "22023":
            raise ApiError(400, "INDEX_NOT_USABLE") from None
        raise


def chosen_index(rows: list[dict], families: list[str]) -> dict | None:
    """R5.2: no rows is lexical only; rows for some families only, or naming two indexes, is MIXED_INDEXES."""
    if not rows:
        return None
    if {r["document_family"] for r in rows} != set(families) or len({r["embedding_index_id"] for r in rows}) != 1:
        raise gate.GateFail("MIXED_INDEXES")
    index = rows[0]
    if not STORAGE_TABLE.match(index["storage_table"] or ""):
        log.error("index misconfigured id=%s", index["embedding_index_id"])
        raise ApiError(500, "INDEX_MISCONFIGURED")
    return index


@router.post("/retrieve")
def retrieve(req: RetrieveRequest, caller: Annotated[Caller, Depends(current_caller)]) -> dict:
    staff = caller.staff
    if not authorise(staff.role, req.use_case):
        raise ApiError(403, "NOT_AUTHORISED")
    if req.response_mode == "evaluation" and staff.role != "eventar_staff":
        raise ApiError(403, "NOT_AUTHORISED")

    families = list(req.document_families)
    pipeline = PIPELINE
    candidates: list[dict] = []
    lexical: list[dict] = []
    vectors: list[dict] = []
    index = None
    embed_ms = rerank_ms = 0.0
    kept: list[dict] = []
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
            scope.check(req.query)
            index = chosen_index(read(resolve, client, families, req.evaluation_embedding_index_id), families)
            if index:
                pipeline = dict(PIPELINE, embedding_index=index["index_name"], embedding_version=index["embedding_version"],
                                retriever=HYBRID_RETRIEVER_VERSION)
            gate.check_active_index(read(send, client, "GET", "/rest/v1/document_versions", params={
                "select": "id,documents!inner(family)", "active_chunk_set_id": "not.is.null",
                "documents.family": f"in.({','.join(families)})", "limit": "1"}))
            candidates = lexical = read(fts.search, client, req.query, families)
            if index:
                t = time.perf_counter()
                try:
                    embedding = embedders.get(index["embedding_version"]).embed_query(req.query)
                except embedders.EmbedderError:
                    raise ApiError(503, "EMBEDDER_UNAVAILABLE") from None
                finally:
                    embed_ms += time.perf_counter() - t
                if any(embedding):  # pgvector gives NaN for a cosine distance to the zero vector (R5.2)
                    function = "rag_vector_search_" + index["storage_table"].removeprefix("emb_")
                    vectors = read(vector.search, client, function, embedding, families)
                candidates = fusion.rrf([lexical, vectors])
            kept = gate.check_candidates(candidates, staff.organisation_id)
            if settings.RAG_RERANKER:
                version = rerankers.NAMES[settings.RAG_RERANKER]
                pipeline = dict(pipeline, reranker=version,
                                gate=GATE_RERANK_VERSION if settings.RAG_RERANK_MIN_SCORE is not None else pipeline["gate"])
                top = kept[:rerankers.TOP]
                texts = {str(r["id"]): r["text_for_embedding"] for r in read(send, client, "GET", "/rest/v1/chunks", params={
                    "id": f"in.({','.join(str(c['chunk_id']) for c in top)})", "select": "id,text_for_embedding"}) or []}
                head = [c for c in top if str(c["chunk_id"]) in texts]
                if len(head) < len(top):
                    log.warning("rerank pool short: %d of %d top candidates have no text_for_embedding", len(top) - len(head), len(top))
                t = time.perf_counter()
                try:
                    scores = rerankers.get(version).score(req.query, [texts[str(c["chunk_id"])] for c in head])
                except rerankers.RerankerError:
                    raise ApiError(503, rerankers.RerankerError.code) from None
                finally:
                    rerank_ms += time.perf_counter() - t
                kept = rerankers.reorder(head + kept[rerankers.TOP:], scores)
            ids = gate.pick(kept, req.response_mode)
            fetched = read(send, client, "GET", "/rest/v1/chunks",
                           params={"id": f"in.({','.join(ids)})", "select": CHUNK_FIELDS})
            rows = gate.check_results(ids, fetched or [], kept)
            scope.check_keys(req.query, rows)
            if settings.RAG_RERANKER:
                gate.check_rerank_confidence(kept[0].get("rerank_score") if kept else None, settings.RAG_RERANK_MIN_SCORE)
        except gate.GateFail as fail:
            status, reasons, rows = "fail", [fail.code], []

        def ranks(leg: list[dict]) -> dict[str, int]:
            return {str(c["chunk_id"]): i for i, c in enumerate(leg, 1)}

        lexical_ranks, vector_ranks = ranks(lexical), ranks(vectors)
        fused_ranks = ranks(candidates) if index else {}
        total_ms = (time.perf_counter() - started) * 1000
        query_id = str(uuid.uuid4())
        try:
            send(client, "POST", "/rest/v1/rpc/rag_record_retrieval_trace", json={
                "p_query_id": query_id, "p_redacted_query": redact(req.query), "p_use_case": req.use_case,
                "p_candidate_chunk_ids": [str(c["chunk_id"]) for c in candidates], "p_lexical_ranks": lexical_ranks,
                "p_vector_ranks": vector_ranks, "p_fused_ranks": fused_ranks,
                "p_gate_status": status, "p_gate_reasons": reasons, "p_pipeline_versions": pipeline,
                "p_latency_by_stage": {**({"rerank_ms": round(rerank_ms * 1000, 1)} if settings.RAG_RERANKER else {}), "retrieve_ms": round(db_ms * 1000, 1), "embed_ms": round(embed_ms * 1000, 1),
                                       "gate_ms": round(total_ms - (db_ms + embed_ms + rerank_ms) * 1000, 1)}})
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
        "pipeline_versions": pipeline,
    }
    if req.response_mode == "evaluation":
        out["stored_text_matches"] = [gate.stored_text_matches(r) for r in rows]
        out["lexical_ranks"] = lexical_ranks
        out["vector_ranks"] = vector_ranks
        out["fused_ranks"] = fused_ranks
        if settings.RAG_RERANKER:  # the order after reranking, and each reranked candidate's raw logit
            out["reranked_ranks"] = ranks(kept)
            out["reranker_scores"] = {str(c["chunk_id"]): c["rerank_score"] for c in kept if "rerank_score" in c}
    return out
