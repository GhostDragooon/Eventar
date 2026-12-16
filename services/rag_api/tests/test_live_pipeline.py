"""B9-S3-E unit tests, mocked HTTP: the live pipeline, the live runner path, the case loader row, the corpus tool."""

import json

import httpx
import pytest
from test_runner import QUOTE, SHA, case, setup

from evaluation import runner
from evaluation.pipelines import LivePipeline
from evaluation.schema import Case
from evaluation.tools import ingest_corpus, load_cases

VERSIONS = {"parser_policy": "pp1", "chunker": "c1", "embedding_index": None, "retriever": "lex1", "reranker": None, "gate": "g1"}


def answer(status="pass", results=None, reasons=None, matches=None):
    results = [] if results is None else results
    return {"query_id": "q", "status": status, "gate_reason_codes": reasons or [], "resolved_scope": {},
            "results": results, "pipeline_versions": VERSIONS,
            "stored_text_matches": [True] * len(results) if matches is None else matches, "lexical_ranks": {}}


RESULT = {"document_version_id": "v", "source_title": "t", "source_type": "body_rule_source", "declared_version": "1",
          "effective_from": None, "effective_to": None, "chunk_id": "c1", "source_sha256": SHA, "text": QUOTE,
          "source_location": {"page_start": 2, "page_end": 2, "section_path": None}, "content_sha256": "d" * 64}


def live(handler):
    return LivePipeline("http://api", "tok", client=httpx.Client(transport=httpx.MockTransport(handler)))


def the_case():
    return Case.model_validate(case("dev-0001", question="How long is a cycle?"))


def test_response_maps_to_trace_and_request_is_evaluation_mode():
    seen = []

    def handler(request):
        seen.append(request)
        return httpx.Response(200, json=answer(results=[RESULT]))

    trace = live(handler).run(the_case())
    request = seen[0]
    assert str(request.url) == "http://api/retrieve"
    assert request.headers["authorization"] == "Bearer tok"
    assert json.loads(request.content) == {"query": "How long is a cycle?", "use_case": "rule_lookup",
                                           "document_families": ["body_rule_source"], "response_mode": "evaluation"}
    assert trace.model_dump() == {
        "case_id": "dev-0001", "gate_status": "pass", "gate_reason_codes": [],
        "results": [{"chunk_id": "c1", "source_sha256": SHA, "text": QUOTE, "content_sha256": "d" * 64,
                     "source_location": {"page_start": 2, "page_end": 2, "section_path": None}}],
        "stored_text_matches": [True]}


def test_a_text_that_does_not_match_its_hash_is_carried_into_the_trace():
    other = {**RESULT, "chunk_id": "c2"}
    trace = live(lambda r: httpx.Response(200, json=answer(results=[RESULT, other], matches=[True, False]))).run(the_case())
    assert trace.stored_text_matches == [True, False]


def test_per_stratum_is_recall_at_5_not_at_10():
    from evaluation.schema import Trace

    hit = {"chunk_id": "h", "source_sha256": SHA, "text": QUOTE, "source_location": {"page": 1}, "content_sha256": "d" * 64}
    miss = {**hit, "chunk_id": "m", "text": "nothing relevant at all here"}
    sixth = Trace.model_validate({"case_id": "dev-0001", "gate_status": "pass", "gate_reason_codes": [],
                                  "results": [miss] * 5 + [hit], "stored_text_matches": [True] * 6})
    report = runner.build_report("development", [(Case.model_validate(case("dev-0001")), sixth)])
    assert report.per_stratum == {"narrative": 0.0}
    assert report.metrics["passage_recall_at_k"]["10"] == 1.0


def test_fail_response_has_no_results_and_no_matches():
    trace = live(lambda r: httpx.Response(200, json=answer("fail", reasons=["NO_ELIGIBLE_SOURCE"]))).run(the_case())
    assert (trace.gate_status, trace.gate_reason_codes, trace.results, trace.stored_text_matches) == (
        "fail", ["NO_ELIGIBLE_SOURCE"], [], [])


def test_pipeline_versions_drop_none_and_come_from_the_first_response():
    pipeline = live(lambda r: httpx.Response(200, json=answer("fail", reasons=["NO_ELIGIBLE_SOURCE"])))
    assert pipeline.pipeline_versions is None
    pipeline.run(the_case())
    first = pipeline.pipeline_versions
    assert first == {"parser_policy": "pp1", "chunker": "c1", "retriever": "lex1", "gate": "g1"}
    pipeline.client = httpx.Client(transport=httpx.MockTransport(
        lambda r: httpx.Response(200, json={**answer("fail", reasons=["X"]), "pipeline_versions": {"gate": "other"}})))
    pipeline.run(the_case())
    assert pipeline.pipeline_versions is first


@pytest.mark.parametrize("response, text", [
    (httpx.Response(403, json={"error": "NOT_AUTHORISED"}), "dev-0001: HTTP 403 NOT_AUTHORISED"),
    (httpx.Response(502, text="bad gateway"), "dev-0001: HTTP 502"),
])
def test_http_errors_name_the_case(response, text):
    with pytest.raises(ValueError, match=text):
        live(lambda r: response).run(the_case())


def test_unreachable_api_names_the_case():
    def handler(request):
        raise httpx.ConnectError("refused")

    with pytest.raises(ValueError, match="dev-0001: API not reachable"):
        live(handler).run(the_case())


def run_live(tmp_path, monkeypatch, handler=None, private=(), extra=()):
    root, _, out = setup(tmp_path, [case("dev-0001"), case("dev-0002", strata=["table_lookup"])], [])
    monkeypatch.setenv("RAG_STAFF_JWT", "tok")
    monkeypatch.setattr(runner, "private_versions", lambda token: list(private))
    if handler:
        monkeypatch.setattr(runner, "LivePipeline", lambda url, token, index=None, allow_mock=False: LivePipeline(
            url, token, index, client=httpx.Client(transport=httpx.MockTransport(handler)), allow_mock=allow_mock))
    code = runner.main(["--partition", "development", "--pipeline", "live", "--out", str(out), *extra], cases_root=root)
    return code, out


def test_live_without_a_token_exits_1(tmp_path, monkeypatch, capsys):
    root, _, out = setup(tmp_path, [case("dev-0001")], [])
    monkeypatch.delenv("RAG_STAFF_JWT", raising=False)
    assert runner.main(["--partition", "development", "--pipeline", "live", "--out", str(out)], cases_root=root) == 1
    assert "RAG_STAFF_JWT is not set" in capsys.readouterr().err
    assert not out.exists()


def test_live_refuses_a_token_that_reads_private_documents(tmp_path, monkeypatch, capsys):
    code, out = run_live(tmp_path, monkeypatch, private=["secret.pdf v1"])
    assert code == 1
    assert "secret.pdf v1" in capsys.readouterr().err
    assert not out.exists()


def test_live_report_has_reason_codes_strata_and_live_versions(tmp_path, monkeypatch):
    def handler(request):
        if json.loads(request.content)["query"] == "q" and handler.calls == 0:
            handler.calls += 1
            return httpx.Response(200, json=answer(results=[RESULT]))
        return httpx.Response(200, json=answer("fail", reasons=["NO_ELIGIBLE_SOURCE"]))

    handler.calls = 0
    code, out = run_live(tmp_path, monkeypatch, handler)
    report = json.loads(out.read_text())
    assert code == 0
    assert report["pipeline_versions"] == {"pipeline": "live", "parser_policy": "pp1", "chunker": "c1",
                                           "retriever": "lex1", "gate": "g1"}
    assert report["per_stratum"] == {"narrative": 1.0, "table_lookup": 0.0}
    codes = {c["case_id"]: c["gate_reason_codes"] for c in report["per_case"]}
    assert codes == {"dev-0001": [], "dev-0002": ["NO_ELIGIBLE_SOURCE"]}


def test_live_http_error_exits_1_and_names_the_case(tmp_path, monkeypatch, capsys):
    code, out = run_live(tmp_path, monkeypatch, lambda r: httpx.Response(401, json={"error": "AUTH_FAILED"}))
    assert code == 1
    assert "dev-0001: HTTP 401 AUTH_FAILED" in capsys.readouterr().err


def test_a_private_document_appearing_mid_run_invalidates_the_report(tmp_path, monkeypatch, capsys):
    def handler(request):
        return httpx.Response(200, json=answer("fail", reasons=["CROSS_ORG_CANDIDATE"]))

    code, out = run_live(tmp_path, monkeypatch, handler)
    assert code == 1 and not out.exists()
    assert "dev-0001, dev-0002" in capsys.readouterr().err


def test_live_with_traces_is_refused(tmp_path, monkeypatch, capsys):
    root, _, out = setup(tmp_path, [case("dev-0001")], [])
    monkeypatch.setenv("RAG_STAFF_JWT", "tok")
    assert runner.main(["--partition", "development", "--pipeline", "live", "--traces", "x.json"], cases_root=root) == 1
    assert "--traces is only for --pipeline stub" in capsys.readouterr().err


def test_an_answer_without_a_key_names_the_case():
    with pytest.raises(ValueError, match="dev-0001: unexpected answer from the API"):
        live(lambda r: httpx.Response(200, json={"status": "pass"})).run(the_case())


def test_a_worker_that_cannot_reach_the_database_stops_the_file(monkeypatch):
    from rag_api.worker import ingest

    monkeypatch.setattr(ingest, "main", lambda argv: 3)
    with pytest.raises(ingest_corpus.Stop, match="worker could not reach the database"):
        ingest_corpus.ingest_once("v1")


def test_a_chunk_list_cut_at_the_postgrest_cap_is_refused(monkeypatch):
    from rag_api import postgrest

    def fake(client, method, path, **kwargs):
        if path.endswith("document_versions"):
            return [{"review_status": "approved", "active_chunk_set_id": "set"}]
        return [{"id": str(i)} for i in range(1000)]

    monkeypatch.setattr(postgrest, "send", fake)
    with pytest.raises(ingest_corpus.Stop, match="PostgREST cap"):
        ingest_corpus.read_version("tok", "v1")

    monkeypatch.setattr(load_cases, "send", lambda client, method, path, **kw: (
        [{"id": "v", "review_status": "approved", "lifecycle_status": "active", "active_chunk_set_id": "set",
          "documents": {"source_sha256": "\\x" + SHA}}] if path.endswith("document_versions")
        else [{"id": str(i), "text": "t"} for i in range(1000)]))
    with pytest.raises(RuntimeError, match="PostgREST cuts the answer"):
        load_cases.active_versions(None)


def test_two_eligible_versions_of_one_source_are_both_expected():
    c = Case.model_validate(case("dev-0001"))
    row, problems = load_cases.build_row(c, {SHA: {"ids": ["v2", "v1"], "chunks": [("k", load_cases.norm(QUOTE))]}})
    assert row["expected_source_version_ids"] == ["v1", "v2"] and problems == []


def test_active_versions_collects_every_eligible_version_of_a_source(monkeypatch):
    def fake(client, method, path, **kw):
        if path.endswith("document_versions"):
            return [{"id": f"v{i}", "review_status": "approved", "lifecycle_status": "active", "active_chunk_set_id": f"s{i}",
                     "documents": {"source_sha256": "\\x" + SHA}} for i in (1, 2)]
        return [{"id": f"c-{kw['params']['chunk_set_id']}", "text": "t"}]

    monkeypatch.setattr(load_cases, "send", fake)
    assert load_cases.active_versions(None) == {SHA: {"ids": ["v1", "v2"], "chunks": [("c-eq.s1", "t"), ("c-eq.s2", "t")]}}


def test_a_job_that_stays_queued_waits_between_rounds_but_not_after_the_last(monkeypatch):
    def handler(request):
        if request.url.path == "/documents":
            return httpx.Response(200, json={"document_version_id": "v1"})
        if request.method == "POST":
            return httpx.Response(202, json={"job_id": "j1", "processing_status": "queued"})
        return httpx.Response(200, json={"job_id": "j1", "processing_status": "queued", "next_attempt_at": "2026-12-09T10:00:00Z"})

    monkeypatch.setattr(ingest_corpus, "read_version", lambda token, vid: {"review_status": "approved", "child_chunks": 0})
    monkeypatch.setattr(ingest_corpus, "ingest_once", lambda vid: None)
    waits = []
    monkeypatch.setattr(ingest_corpus.time, "sleep", waits.append)
    client = httpx.Client(base_url="http://api", transport=httpx.MockTransport(handler))
    assert ingest_corpus.ingest_file(client, "tok", entry("a.pdf"), b"%PDF-1.4 x") == ("queued", 0)
    assert waits == [70] * (ingest_corpus.ROUNDS - 1)


def test_stub_still_needs_traces(tmp_path, capsys):
    root, _, out = setup(tmp_path, [case("dev-0001")], [])
    assert runner.main(["--partition", "development", "--pipeline", "stub"], cases_root=root) == 1
    assert "--traces" in capsys.readouterr().err


# --- load_cases.build_row -------------------------------------------------------------------------------------

def test_build_row_resolves_quotes_across_whitespace_and_flags_unresolved():
    c = Case.model_validate(case("dev-0001", expected_passages=[
        {"source_sha256": SHA, "quote": QUOTE}, {"source_sha256": SHA, "quote": "a quote that no chunk will ever hold"}]))
    versions = {SHA: {"ids": ["ver-1"], "chunks": [("k1", load_cases.norm("x  a quote of\ntwenty characters   or more y")),
                                                 ("k2", "unrelated text")]}}
    row, problems = load_cases.build_row(c, versions)
    assert problems == [f"unresolved dev-0001 {SHA[:12]} quote in no child chunk"]
    assert row["expected_source_version_ids"] == ["ver-1"]
    assert [p["chunk_ids"] for p in row["expected_passages"]] == [["k1"], []]
    assert row["organisation_scope"] is None and row["dataset_partition"] == "development"
    assert "strata" not in row and "unanswerable_basis" not in row


def test_build_row_for_a_source_that_is_not_indexed():
    row, problems = load_cases.build_row(Case.model_validate(case("dev-0001")), {})
    assert problems == [f"unresolved dev-0001 {SHA[:12]} source not indexed"] and row["expected_source_version_ids"] == [] and row["expected_passages"][0]["chunk_ids"] == []


def test_build_row_for_an_unanswerable_case_is_resolved():
    c = Case.model_validate(case("dev-0002", answerability="unanswerable", strata=["unanswerable"], expected_sources=[],
                                 expected_passages=[], unanswerable_basis=["x", "y", "z"]))
    row, problems = load_cases.build_row(c, {})
    assert problems == [] and row["expected_passages"] == []


# --- ingest_corpus --------------------------------------------------------------------------------------------

def manifest(tmp_path, monkeypatch, entries, files):
    corpus = tmp_path / "corpus"
    corpus.mkdir()
    for name, data in files.items():
        (corpus / name).write_bytes(data)
    (tmp_path / "manifest.json").write_text(json.dumps(entries))
    monkeypatch.setattr(ingest_corpus, "CORPUS", corpus)
    monkeypatch.setattr(ingest_corpus, "MANIFEST", tmp_path / "manifest.json")
    monkeypatch.setenv("RAG_STAFF_JWT", "tok")
    monkeypatch.setattr(ingest_corpus, "private_versions", lambda token: [])


def entry(name, data=b"%PDF-1.4 x", **over):
    import hashlib
    return {"filename": name, "source_sha256": hashlib.sha256(data).hexdigest(), "file_type": "pdf",
            "body_short_name": "HKCP", "family": "body_rule_source", "declared_version": None,
            "metadata_review": "approved", **over}


def test_ingest_corpus_prints_a_line_per_file_docx_included(tmp_path, monkeypatch, capsys):
    manifest(tmp_path, monkeypatch, [entry("a.pdf"), entry("f.docx", b"PK-x", file_type="docx")], {"a.pdf": b"%PDF-1.4 x", "f.docx": b"PK-x"})
    monkeypatch.setattr(ingest_corpus, "ingest_file", lambda client, token, e, data: ("indexed", 12))
    assert ingest_corpus.main([]) == 0
    assert capsys.readouterr().out.splitlines() == ["a.pdf indexed 12", "f.docx indexed 12"]


@pytest.mark.parametrize("files, status, expect", [
    ({}, "indexed", "a.pdf missing from"),
    ({"a.pdf": b"%PDF-1.4 other"}, "indexed", "a.pdf differs from the manifest sha256"),
    ({"a.pdf": b"%PDF-1.4 x"}, "processing_failed", "a.pdf processing_failed 0"),
])
def test_ingest_corpus_exits_1_on_a_problem(tmp_path, monkeypatch, capsys, files, status, expect):
    manifest(tmp_path, monkeypatch, [entry("a.pdf")], files)
    monkeypatch.setattr(ingest_corpus, "ingest_file", lambda client, token, e, data: (status, 0))
    assert ingest_corpus.main([]) == 1
    assert expect in capsys.readouterr().out


def test_ingest_corpus_refuses_private_documents_and_a_missing_token(tmp_path, monkeypatch, capsys):
    manifest(tmp_path, monkeypatch, [entry("a.pdf")], {"a.pdf": b"%PDF-1.4 x"})
    monkeypatch.setattr(ingest_corpus, "private_versions", lambda token: ["secret.pdf v1"])
    assert ingest_corpus.main([]) == 1
    assert "secret.pdf v1" in capsys.readouterr().err
    monkeypatch.delenv("RAG_STAFF_JWT")
    assert ingest_corpus.main([]) == 1
    assert "RAG_STAFF_JWT is not set" in capsys.readouterr().err


def test_ingest_file_skips_approval_when_approved_and_loops_the_worker(tmp_path, monkeypatch):
    calls, worker = [], []

    def handler(request):
        calls.append((request.method, request.url.path))
        if request.url.path == "/documents":
            assert request.url.params["declared_version"] == "unversioned"
            return httpx.Response(200, json={"document_version_id": "v1"})
        if request.url.path == "/documents/v1/processing_jobs":
            return httpx.Response(202, json={"job_id": "j1", "processing_status": "queued"})
        states = ["queued", "indexed"]
        return httpx.Response(200, json={"job_id": "j1", "processing_status": states[len(worker) - 1],
                                         "next_attempt_at": "2026-12-09T10:00:00Z"})

    monkeypatch.setattr(ingest_corpus, "read_version", lambda token, vid: {"review_status": "approved", "child_chunks": 7})
    monkeypatch.setattr(ingest_corpus, "ingest_once", lambda vid: worker.append(vid))
    waits = []
    monkeypatch.setattr(ingest_corpus.time, "sleep", waits.append)
    client = httpx.Client(base_url="http://api", transport=httpx.MockTransport(handler))
    assert ingest_corpus.ingest_file(client, "tok", entry("a.pdf"), b"%PDF-1.4 x") == ("indexed", 7)
    assert not any("approve" in path for _, path in calls)
    assert worker == ["v1", "v1"] and waits == [70]


INDEX = "0b6e00f0-0000-4000-8000-000000000000"


@pytest.mark.parametrize("argv", [
    ["--validate-only"], ["--validate-only", "--pipeline", "live"], [], ["--pipeline", "stub", "--traces", "x.json"]])
def test_embedding_index_needs_pipeline_live(tmp_path, capsys, argv):
    root, _, _ = setup(tmp_path, [case("dev-0001")], [])
    assert runner.main(["--partition", "development", "--embedding-index", INDEX, *argv], cases_root=root) == 1
    assert "--embedding-index is only for --pipeline live" in capsys.readouterr().err


def test_embedding_index_must_be_a_uuid(tmp_path, capsys):
    root, _, _ = setup(tmp_path, [case("dev-0001")], [])
    assert runner.main(["--partition", "development", "--pipeline", "live", "--embedding-index", "mock"], cases_root=root) == 1


def test_live_warms_up_sends_the_override_and_records_it(tmp_path, monkeypatch):
    bodies = []

    def handler(request):
        bodies.append(json.loads(request.content))
        hybrid = {**VERSIONS, "embedding_index": "mock-hash-1024", "retriever": "hybrid-rrf-v1"}
        return httpx.Response(200, json={**answer("fail", reasons=["NO_ELIGIBLE_SOURCE"]), "pipeline_versions": hybrid})

    code, out = run_live(tmp_path, monkeypatch, handler, extra=["--embedding-index", INDEX])
    assert code == 0
    assert [b["query"] for b in bodies] == ["warm up", "q", "q"]
    assert all(b["evaluation_embedding_index_id"] == INDEX for b in bodies)
    versions = json.loads(out.read_text())["pipeline_versions"]
    assert versions["embedding_index"] == "mock-hash-1024" and versions["requested_embedding_index_id"] == INDEX


def test_live_without_override_sends_no_index_field(tmp_path, monkeypatch):
    bodies = []

    def handler(request):
        bodies.append(json.loads(request.content))
        return httpx.Response(200, json=answer("fail", reasons=["NO_ELIGIBLE_SOURCE"]))

    code, out = run_live(tmp_path, monkeypatch, handler)
    assert code == 0 and all("evaluation_embedding_index_id" not in b for b in bodies)
    assert "requested_embedding_index_id" not in json.loads(out.read_text())["pipeline_versions"]


def test_an_index_switch_mid_run_stops_the_run(tmp_path, monkeypatch, capsys):
    def handler(request):
        handler.calls += 1
        index = None if handler.calls <= 2 else "mock-hash-1024"  # warm-up and case 1 lexical, case 2 hybrid
        return httpx.Response(200, json={**answer("fail", reasons=["NO_ELIGIBLE_SOURCE"]),
                                         "pipeline_versions": {**VERSIONS, "embedding_index": index}})

    handler.calls = 0
    code, out = run_live(tmp_path, monkeypatch, handler)
    assert code == 1 and not out.exists()
    assert "dev-0002: the API switched embedding index during the run (None to mock-hash-1024)" in capsys.readouterr().err


def test_default_timeout_is_120_seconds():
    assert LivePipeline("http://api", "tok").client.timeout.read == 120.0


def test_a_mock_embedding_index_is_refused_unless_the_run_is_a_test(tmp_path, monkeypatch, capsys):
    mock = {**VERSIONS, "embedding_index": "mock-hash-1024", "embedding_version": "mock/hash-1024@1", "retriever": "hybrid-rrf-v1"}
    handler = lambda r: httpx.Response(200, json={**answer("fail", reasons=["NO_ELIGIBLE_SOURCE"]), "pipeline_versions": mock})
    code, _ = run_live(tmp_path / "a", monkeypatch, handler)
    assert code == 1 and "mock embedding index, which is for tests only" in capsys.readouterr().err
    code, out = run_live(tmp_path / "b", monkeypatch, handler, extra=["--allow-mock-index"])
    assert code == 0 and json.loads(out.read_text())["pipeline_versions"]["embedding_version"] == "mock/hash-1024@1"
