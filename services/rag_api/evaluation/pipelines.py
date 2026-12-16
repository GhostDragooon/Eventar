import json
from pathlib import Path
from typing import Protocol

import httpx

from evaluation.schema import Case, Trace
from rag_api.embedders import MOCK_VERSION


class Pipeline(Protocol):
    def run(self, case: Case) -> Trace: ...


class StubPipeline:
    """Replays traces recorded in a JSON list."""

    def __init__(self, traces_path: Path):
        items = json.loads(Path(traces_path).read_bytes())
        if not isinstance(items, list):
            raise ValueError("the traces file is not a JSON list")
        self.traces: dict[str, Trace] = {}
        for index, item in enumerate(items):
            try:
                trace = Trace.model_validate(item)
            except ValueError as error:
                name = item.get("case_id") if isinstance(item, dict) else None
                raise ValueError(f"{name or f'trace {index}'}: {error}") from error
            if trace.case_id in self.traces:
                raise ValueError(f"duplicate case_id in the traces file: {trace.case_id}")
            self.traces[trace.case_id] = trace

    def run(self, case: Case) -> Trace:
        if case.case_id not in self.traces:
            raise ValueError(f"{case.case_id}: no trace")
        return self.traces[case.case_id]


class LivePipeline:
    """Asks a running rag_api POST /retrieve in evaluation mode (card B9-S3-E). The token must belong to eventar_staff."""

    def __init__(self, base_url: str, token: str, embedding_index_id: str | None = None, client: httpx.Client | None = None,
                 allow_mock: bool = False):
        self.client = client or httpx.Client(timeout=120.0)  # a first hybrid call loads the model (R5.4 item 20)
        self.url = base_url.rstrip("/") + "/retrieve"
        self.headers = {"Authorization": f"Bearer {token}"}
        self.embedding_index_id = embedding_index_id
        self.allow_mock = allow_mock  # the mock index is for tests only: scoring it measures hash noise
        self.pipeline_versions: dict[str, str] | None = None  # from the first response

    def warm_up(self) -> None:
        """One request before case 1, so model loading does not land in a case's latency. The answer is ignored."""
        try:
            self.client.post(self.url, json=self.body("warm up", "rule_lookup"), headers=self.headers)
        except httpx.HTTPError:
            pass  # case 1 reports an unreachable API with its hint

    def body(self, query: str, use_case: str) -> dict:
        body = {"query": query, "use_case": use_case, "document_families": ["body_rule_source"],
                "response_mode": "evaluation"}
        if self.embedding_index_id:
            body["evaluation_embedding_index_id"] = self.embedding_index_id
        return body

    def run(self, case: Case) -> Trace:
        body = self.body(case.question, case.use_case)
        try:
            response = self.client.post(self.url, json=body, headers=self.headers)
        except httpx.HTTPError as error:
            raise ValueError(f"{case.case_id}: API not reachable at {self.url} ({type(error).__name__}): start it on that port, or set RAG_API_URL") from error
        if response.status_code != 200:
            try:
                code = response.json().get("error")
            except ValueError:
                code = None
            hint = {401: ": sign in again (a token lasts about an hour)", 403: ": the token must belong to an eventar_staff user"}
            raise ValueError(f"{case.case_id}: HTTP {response.status_code} {code or ''}".strip() + hint.get(response.status_code, ""))
        try:
            data = response.json()
            versions = {k: v for k, v in data["pipeline_versions"].items() if v is not None}
            keep = ("chunk_id", "source_sha256", "text", "source_location", "content_sha256")
            trace = Trace(
                case_id=case.case_id,
                gate_status=data["status"],
                gate_reason_codes=data["gate_reason_codes"],
                results=[{k: r[k] for k in keep} for r in data["results"]],
                stored_text_matches=data["stored_text_matches"],
            )
        except (ValueError, KeyError, TypeError, AttributeError) as error:
            raise ValueError(f"{case.case_id}: unexpected answer from the API ({type(error).__name__})") from error
        if versions.get("embedding_version") == MOCK_VERSION and not self.allow_mock:
            raise ValueError(f"{case.case_id}: the API used the mock embedding index, which is for tests only: "
                             "pass --allow-mock-index in a test run")
        if self.pipeline_versions is None:
            self.pipeline_versions = versions
        elif (was := self.pipeline_versions.get("embedding_index")) != (now := versions.get("embedding_index")):
            raise ValueError(f"{case.case_id}: the API switched embedding index during the run "
                             f"({was} to {now}): run again when no assignment is changing")
        return trace


def private_versions(token: str) -> list[str]:
    """Indexed organisation_private body_rule_source versions the token can read, as "filename label" lines.
    An eventar_staff token reads them all, and gate step 5 turns any match on one into CROSS_ORG_CANDIDATE."""
    from rag_api.postgrest import send  # lazy: importing rag_api needs the Supabase variables
    from rag_api.user_scoped.client import user_client

    with user_client(token) as client:
        rows = send(client, "GET", "/rest/v1/document_versions", params={
            "select": "declared_version,documents!inner(source_filename)", "active_chunk_set_id": "not.is.null",
            "documents.scope_type": "eq.organisation_private", "documents.family": "eq.body_rule_source"}) or []
    return [f"{r['documents']['source_filename']} {r['declared_version']}" for r in rows]
