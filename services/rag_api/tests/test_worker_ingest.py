"""B9-S3-C worker with a fake database: step order, error codes, cancel checkpoints, lost lease, cleanup."""

import contextlib
import hashlib
import io
import json
import threading
import time

import pytest
from reportlab.pdfgen import canvas

from rag_api.parsers.pdf import ParseError, ParseResult
from rag_api.postgrest import PgError
from rag_api.worker import ingest

JOB, VER, RUN = "job-1", "ver-1", "run-new"


def make_pdf() -> bytes:
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=(595, 842))
    for lines in (["1. Scope", "These rules apply to every Fellow.", "2. Points", "2.1 A Fellow earns 90 points."],
                  ["(a) Reading earns 5 points.", "(b) Lectures earn 1 point."]):
        y = 780
        for line in lines:
            c.drawString(50, y, line)
            y -= 24
        c.showPage()
    c.save()
    return buf.getvalue()


PDF = make_pdf()


class Beat:
    def __init__(self):
        self.cancel, self.lost = threading.Event(), threading.Event()


class FakeDb:
    """Records every call as (kind, name, payload). `hooks[label]` runs before the call with that label."""

    def __init__(self, beat=None, raises=None, fail_status="processing_failed", runs=None, active=None, sha=None):
        self.calls, self.beat = [], beat
        self.raises = raises or {}
        self.fail_status, self.runs, self.active = fail_status, runs or [], active
        self.sha = sha or hashlib.sha256(PDF).hexdigest()
        self.hooks = {}
        self.approve_lost = False

    def _rec(self, kind, name, payload):
        label = f"{kind} {name}"
        self.calls.append((kind, name, payload))
        if label in self.hooks:
            self.hooks[label]()
        exc = self.raises.get(label)
        if exc:
            raise exc

    def rpc(self, name, **args):
        self._rec("rpc", name, args)
        return self.fail_status if name == "rag_fail_processing_job" else None

    def get(self, table, **params):
        self._rec("get", table, params)
        if table == "parse_runs":
            return self.runs
        if table == "document_versions" and "documents(" in params["select"]:
            return [{"declared_version": "2026", "effective_from": None, "documents": {
                "source_filename": "HKCP_Guide.pdf", "source_sha256": "\\x" + self.sha,
                "storage_path": f"local:{self.sha}", "body_id": "b-1"}}]
        if table == "document_versions":
            return [{"active_parse_run_id": self.active}]
        if table == "accrediting_bodies":
            return [{"short_name": "HKCP"}]
        raise AssertionError(table)

    def insert(self, table, rows, returning=False):
        self._rec("insert", table, rows)
        return [{"id": RUN}] if returning else None

    def patch(self, table, row, returning=False, **params):
        self._rec("patch", table, {"row": row, **params})
        return [row] if returning and not self.approve_lost else None

    def delete(self, table, **params):
        self._rec("delete", table, params)

    def labels(self):
        out = []
        for kind, name, payload in self.calls:
            if kind == "rpc" and name == "rag_advance_processing_job":
                out.append(f"advance {payload['p_to_status']}")
            elif kind == "patch":
                out.append(f"patch {name} {json.dumps(payload['row'], sort_keys=True)[:60]}")
            else:
                out.append(f"{kind} {name}")
        return out


@pytest.fixture(autouse=True)
def store(monkeypatch):
    monkeypatch.setattr(ingest.store, "get", lambda _sha: PDF)


def run(db, beat=None):
    beat = beat or db.beat or Beat()
    db.beat = beat
    db.outcome = ingest.run_job(db, "w1", JOB, VER, beat)
    return db


def fail_call(db):
    calls = [p for k, n, p in db.calls if k == "rpc" and n == "rag_fail_processing_job"]
    assert len(calls) == 1, db.labels()
    return calls[0]


def test_happy_path_step_order():
    db = run(FakeDb())
    labels = db.labels()
    hb = "rpc rag_heartbeat_processing_job"
    assert labels == [
        'patch document_versions {"processing_status": "parsing"}',
        "get parse_runs",
        hb,                                 # checkpoint before step 2
        "get document_versions",
        hb,                                 # before step 3
        "insert parse_runs",
        "insert parsed_elements",
        'patch parse_runs {"status": "qc_passed"}',
        "advance parsed",
        "advance chunking",
        hb,                                 # before step 4
        "get accrediting_bodies",
        "insert chunks",
        "insert chunks",
        "advance chunked",
        hb,                                 # before step 5
        'patch parse_runs {"status": "superseded"}',
        labels[17],
        labels[18],
        "rpc rag_complete_processing_job",
    ]
    assert db.outcome == {"job_id": JOB, "status": "indexed", "error_code": None, "detail": None}
    approve = db.calls[17][2]
    assert approve["row"]["status"] == "approved" and approve["status"] == "eq.qc_passed"  # only a run still ours
    skipped = approve["row"]["quality_results"]["skipped_blocks"]  # the coverage manifest is stored with the run
    assert skipped and all(m["reason"] == "heading_in_section_path" for m in skipped)
    assert approve["row"]["quality_results"]["path_flags"] == []  # flags only; this fixture has none
    patch_version = db.calls[18][2]
    assert patch_version["row"]["processing_status"] == "indexed" and patch_version["row"]["active_parse_run_id"] == RUN
    run_row = db.calls[5][2]
    assert run_row["status"] == "candidate" and run_row["processing_job_id"] == JOB and run_row["parser_name"] == "pypdf"
    elements = db.calls[6][2]
    parents, children = db.calls[12][2], db.calls[13][2]
    assert all(p["parent_chunk_id"] is None for p in parents)
    parent_ids = {p["id"] for p in parents}
    assert children and all(c["parent_chunk_id"] in parent_ids for c in children)
    element_ids = {e["id"] for e in elements}
    assert all(set(c["parse_element_ids"]) <= element_ids for c in parents + children)
    assert len({c["chunk_set_id"] for c in parents + children}) == 1
    assert all(c["content_sha256"] == "\\x" + hashlib.sha256(c["text"].encode()).hexdigest() for c in children)
    assert children[0]["text_for_embedding"].startswith("HKCP | HKCP_Guide | 2026 | effective n/a\n")


@pytest.mark.parametrize("setup, code, retriable, detail", [
    ("missing", "SOURCE_MISSING", False, "FileNotFoundError"),
    ("hash", "SOURCE_HASH_MISMATCH", False, "HashMismatch"),
    ("parse", "PARSE_ERROR", False, "ParseError"),
    ("no_text", "QC_NO_TEXT", False, "QcFailure"),
    ("chunk_qc", "QC_CHUNK_INVARIANT", False, "QcFailure"),
    ("coverage", "QC_COVERAGE_GAP", False, "QcFailure: 2 element(s) in no chunk, first ordinal 4, parse run run-new"),
    ("db_down", "DB_UNAVAILABLE", True, "PgError"),
    ("db_check", "INTERNAL_ERROR", False, "PgError"),
    ("bug", "INTERNAL_ERROR", False, "RuntimeError"),
])
def test_error_codes(monkeypatch, setup, code, retriable, detail):
    db = FakeDb()
    if setup == "missing":
        monkeypatch.setattr(ingest.store, "get", lambda _s: (_ for _ in ()).throw(FileNotFoundError("/secret/path")))
    if setup == "hash":
        db.sha = "0" * 64
    if setup == "parse":
        monkeypatch.setattr(ingest, "parse_pdf", lambda _d, *_: (_ for _ in ()).throw(ParseError("text from the file")))
    if setup == "no_text":
        monkeypatch.setattr(ingest, "parse_pdf", lambda _d, *_: ParseResult([], [], 1, []))
    if setup == "coverage":
        monkeypatch.setattr(ingest, "coverage", lambda _e, _c, _sha: ([4, 9], []))
    if setup == "chunk_qc":
        monkeypatch.setattr(ingest, "qc_chunks", lambda _c, _t: (False, "QC_CHUNK_INVARIANT"))
    if setup == "db_down":
        db.raises["insert parsed_elements"] = PgError(None, True)
    if setup == "db_check":
        db.raises["insert parsed_elements"] = PgError("23514", False)
    if setup == "bug":
        monkeypatch.setattr(ingest, "chunk", lambda *_a, **_k: (_ for _ in ()).throw(RuntimeError("boom")))
    run(db)
    call = fail_call(db)
    assert (call["p_error_code"], call["p_retriable"], call["p_error_detail_redacted"]) == (code, retriable, detail)
    if setup == "coverage":  # the failed run keeps its gaps and manifest for the operator
        saved = [c[2]["row"]["quality_results"] for c in db.calls if c[:2] == ("patch", "parse_runs") and "quality_results" in c[2]["row"]]
        assert saved == [{**saved[0], "skipped_blocks": [], "coverage_gaps": [4, 9]}]
    # A terminal status is copied to the version.
    labels = db.labels()
    assert labels[labels.index("rpc rag_fail_processing_job") + 1] == 'patch document_versions {"processing_status": "processing_failed"}'
    assert db.outcome == {"job_id": JOB, "status": "processing_failed", "error_code": code, "detail": detail}


def test_qc_failure_records_a_rejected_run_without_elements(monkeypatch):
    monkeypatch.setattr(ingest, "parse_pdf", lambda _d, *_: ParseResult([], [], 3, [1, 2, 3]))
    monkeypatch.setattr(ingest, "qc_parse", lambda _r: (False, "QC_OCR_REQUIRED", {"page_count": 3}, []))
    db = run(FakeDb(fail_status="qc_failed"))
    assert db.calls[5][2]["status"] == "rejected"
    assert "insert parsed_elements" not in db.labels()
    assert 'patch document_versions {"ocr_status": "suspected"}' in db.labels()
    assert fail_call(db)["p_error_code"] == "QC_OCR_REQUIRED"
    labels = db.labels()
    assert labels[labels.index("rpc rag_fail_processing_job") + 1] == 'patch document_versions {"processing_status": "qc_failed"}'


def test_retriable_requeue_leaves_the_version_status():
    db = FakeDb(fail_status="queued")
    db.raises["insert parsed_elements"] = PgError("08006", True)
    run(db)
    assert fail_call(db)["p_retriable"] is True
    assert db.labels()[-1] == "rpc rag_fail_processing_job"


def test_lost_lease_on_a_job_call_stops_without_writes():
    db = FakeDb()
    db.raises["rpc rag_advance_processing_job"] = PgError("55000", False)
    run(db)
    assert db.labels()[-1] == "advance parsed" and db.beat.lost.is_set()
    assert "rpc rag_fail_processing_job" not in db.labels()
    assert db.outcome["status"] == "lease_lost"


def test_lost_flag_at_a_checkpoint_stops_without_writes():
    db = FakeDb(beat=Beat())
    db.hooks["rpc rag_advance_processing_job"] = db.beat.lost.set
    run(db)
    assert db.labels()[-1] == "advance chunking"


def test_unrecorded_fail_goes_to_stderr(monkeypatch, capsys):
    monkeypatch.setattr(ingest, "parse_pdf", lambda _d, *_: (_ for _ in ()).throw(ParseError("x")))
    db = FakeDb()
    db.raises["rpc rag_fail_processing_job"] = PgError(None, True)
    run(db)
    assert json.loads(capsys.readouterr().err) == {"code": "fail_unrecorded", "job_id": JOB}
    assert db.outcome["status"] == "fail_unrecorded"


# The hook fires on the last call before each checkpoint, so the cancel is seen at that checkpoint.
@pytest.mark.parametrize("trigger, last_step", [
    ("get parse_runs", "get parse_runs"),                              # before step 2
    ("get document_versions", "get document_versions"),                # before step 3
    ("rpc rag_advance_processing_job", "advance chunking"),            # before step 4 (second advance)
    ("insert chunks", "advance chunked"),                              # before step 5
])
def test_cancel_at_each_checkpoint(trigger, last_step):
    db = FakeDb(beat=Beat(), runs=[])
    seen = {"n": 0}

    def hook():
        seen["n"] += 1
        if trigger != "rpc rag_advance_processing_job" or seen["n"] == 2:
            db.beat.cancel.set()

    db.hooks[trigger] = hook
    run(db)
    labels = db.labels()
    tail = labels[labels.index(last_step) + 1:]
    assert tail == ["rpc rag_heartbeat_processing_job", "get parse_runs", "rpc rag_finish_cancelled_job",
                    'patch document_versions {"processing_status": "cancelled"}'], labels
    assert "rpc rag_complete_processing_job" not in labels
    assert db.outcome["status"] == "cancelled"


def test_cleanup_spares_the_active_run():
    runs = [{"id": "old-cand", "warnings": [{"code": "w"}], "document_version_id": VER},
            {"id": "active", "warnings": [], "document_version_id": VER}]
    db = FakeDb(runs=runs, active="active")
    ingest.cleanup_candidates(db, JOB)
    assert [(k, n, p) for k, n, p in db.calls if k != "get"] == [
        ("delete", "chunks", {"parse_run_id": "eq.old-cand", "parent_chunk_id": "not.is.null"}),
        ("delete", "chunks", {"parse_run_id": "eq.old-cand"}),
        ("delete", "parsed_elements", {"parse_run_id": "eq.old-cand"}),
        ("patch", "parse_runs", {"row": {"status": "rejected", "warnings": [{"code": "w"}, {"code": "attempt_cleanup"}]},
                                 "id": "eq.old-cand"}),
    ]
    assert db.calls[0][2]["status"] == "in.(candidate,qc_passed)" and db.calls[0][2]["processing_job_id"] == f"eq.{JOB}"


# ---------------------------------------------------------------- main and heartbeat

class MainDb(FakeDb):
    def __init__(self, claim=None, claim_error=None):
        super().__init__()
        self.claim, self.claim_error = claim or [], claim_error

    def rpc(self, name, **args):
        if name == "rag_claim_processing_job":
            self.calls.append(("rpc", name, args))
            if self.claim_error:
                raise self.claim_error
            return self.claim
        return super().rpc(name, **args)


@pytest.fixture
def main_db(monkeypatch):
    def install(db):
        monkeypatch.setattr(ingest, "privileged_client", contextlib.nullcontext)
        monkeypatch.setattr(ingest, "Db", lambda _c: db)
        return db

    return install


def test_main_bad_arguments_is_1():
    assert ingest.main(["--version", "not-a-uuid"]) == 1
    assert ingest.main(["--nope"]) == 1


def test_main_database_down_is_3(main_db):
    main_db(MainDb(claim_error=PgError(None, True)))
    assert ingest.main(["--once"]) == 3


def test_main_once_with_no_job_is_0_and_scopes_the_claim(main_db, capsys):
    db = main_db(MainDb())
    version = "6f1d2b3a-0000-4000-8000-000000000000"
    assert ingest.main(["--once", "--version", version]) == 0
    assert [n for _k, n, _p in db.calls] == ["rag_requeue_expired_jobs", "rag_claim_processing_job"]
    claim = db.calls[1][2]
    assert claim["p_document_version_id"] == version and claim["p_lease_seconds"] == 120
    assert claim["p_worker_id"].startswith("ingest-") and claim["p_worker_version"] == "ingest-1"
    assert json.loads(capsys.readouterr().err) == {"code": "no_job"}


def test_main_runs_a_claimed_job_and_prints_its_outcome(main_db, monkeypatch, capsys):
    seen = []
    outcome = {"job_id": JOB, "status": "qc_failed", "error_code": "QC_NO_TEXT", "detail": "QcFailure"}
    monkeypatch.setattr(ingest, "run_job", lambda _db, w, j, v: seen.append((j, v)) or outcome)
    main_db(MainDb(claim=[{"job_id": JOB, "document_version_id": VER, "attempt_count": 1}]))
    assert ingest.main(["--once"]) == 0 and seen == [(JOB, VER)]
    assert json.loads(capsys.readouterr().err) == outcome


@pytest.mark.parametrize("answer, flag", [(True, "cancel"), (PgError("55000", False), "lost")])
def test_heartbeat_sets_flags(monkeypatch, answer, flag):
    class HbDb:
        def rpc(self, name, **_a):
            assert name == "rag_heartbeat_processing_job"
            if isinstance(answer, Exception):
                raise answer
            return answer

    monkeypatch.setattr(ingest, "HEARTBEAT_SECONDS", 0.01)
    monkeypatch.setattr(ingest, "privileged_client", contextlib.nullcontext)
    monkeypatch.setattr(ingest, "Db", lambda _c: HbDb())
    beat = ingest.Heartbeat(JOB, "w1")
    beat.start()
    deadline = time.time() + 2
    while not getattr(beat, flag).is_set() and time.time() < deadline:
        time.sleep(0.01)
    beat.stop.set()
    assert getattr(beat, flag).is_set()


def test_expired_lease_at_a_checkpoint_stops_without_writes():
    db = FakeDb()
    db.raises["rpc rag_heartbeat_processing_job"] = PgError("55000", False)
    run(db)
    assert db.labels()[-1] == "rpc rag_heartbeat_processing_job" and db.outcome["status"] == "lease_lost"


def test_heartbeat_true_at_a_checkpoint_cancels():
    class CancelDb(FakeDb):
        def rpc(self, name, **args):
            value = super().rpc(name, **args)
            return True if name == "rag_heartbeat_processing_job" else value

    db = run(CancelDb())
    assert db.labels()[-3:] == ["get parse_runs", "rpc rag_finish_cancelled_job",
                                'patch document_versions {"processing_status": "cancelled"}']


def test_approve_of_a_run_no_longer_ours_stops_before_repointing_the_version():
    db = FakeDb()
    db.approve_lost = True
    run(db)
    assert db.outcome["status"] == "lease_lost"
    assert not any(k == "patch" and n == "document_versions" and "active_parse_run_id" in p["row"]
                   for k, n, p in db.calls)
    assert "rpc rag_complete_processing_job" not in db.labels()


def test_cancel_after_step_5_starts_is_ignored():
    db = FakeDb(beat=Beat())
    first = {"done": False}

    def late_cancel():
        if first["done"]:
            db.beat.cancel.set()
        first["done"] = True

    db.hooks["patch parse_runs"] = late_cancel  # first call: qc_passed; second: inside step 5
    run(db)
    labels = db.labels()
    assert labels[-1] == "rpc rag_complete_processing_job" and db.outcome["status"] == "indexed"
    assert "rpc rag_finish_cancelled_job" not in labels


def test_terminal_failure_cleans_the_candidate_run(monkeypatch):
    monkeypatch.setattr(ingest, "qc_chunks", lambda _c, _t: (False, "QC_CHUNK_INVARIANT"))
    db = FakeDb(runs=[{"id": RUN, "warnings": [], "document_version_id": VER}])
    run(db)
    labels = db.labels()
    i = labels.index("rpc rag_fail_processing_job")
    assert labels[i + 1:].count("delete chunks") == 2 and "delete parsed_elements" in labels[i + 1:]
    start = labels.index("insert parse_runs")  # step 1 also cleans earlier attempts; check this attempt only
    assert "delete chunks" not in labels[start:i]  # cleanup only after the fail is recorded
    assert db.calls[-1][2]["row"]["status"] == "rejected"


def test_unrecorded_failure_skips_cleanup(monkeypatch):
    monkeypatch.setattr(ingest, "qc_chunks", lambda _c, _t: (False, "QC_CHUNK_INVARIANT"))
    db = FakeDb(runs=[{"id": RUN, "warnings": [], "document_version_id": VER}])
    db.raises["rpc rag_fail_processing_job"] = PgError("55000", False)
    run(db)
    assert db.outcome["status"] == "fail_unrecorded"
    labels = db.labels()
    assert "delete chunks" not in labels[labels.index("insert parse_runs"):]


def test_run_job_starts_and_stops_its_own_heartbeat(monkeypatch):
    started = []

    class FakeBeat(Beat):
        def __init__(self, job_id, worker_id):
            super().__init__()
            self.stop = threading.Event()
            started.append((job_id, worker_id))

        def start(self):
            pass

    monkeypatch.setattr(ingest, "Heartbeat", FakeBeat)
    db = FakeDb()
    out = ingest.run_job(db, "w1", JOB, VER)
    assert started == [(JOB, "w1")] and out["status"] == "indexed"
