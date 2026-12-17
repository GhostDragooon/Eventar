import json

import pytest

from evaluation.runner import main

SHA = "a" * 64
QUOTE = "a quote of twenty characters or more"


def case(case_id, **over):
    data = {
        "case_id": case_id,
        "question": "q",
        "use_case": "rule_lookup",
        "expected_query_class": "requirement",
        "answerability": "answerable",
        "strata": ["narrative"],
        "expected_sources": [{"source_sha256": SHA}],
        "expected_passages": [{"source_sha256": SHA, "quote": QUOTE}],
        "dataset_partition": "development",
        "dataset_version": "2026-11-v1",
        "reviewer": None,
        "review_status": "pending",
    }
    data.update(over)
    return data


UNANSWERABLE = case(
    "dev-0002",
    answerability="unanswerable",
    strata=["unanswerable"],
    expected_sources=[],
    expected_passages=[],
    unanswerable_basis=["x", "y", "z"],
)


def trace(case_id, match=True, text=QUOTE):
    return {
        "case_id": case_id,
        "gate_status": "pass",
        "gate_reason_codes": [],
        "results": [
            {
                "chunk_id": "c",
                "source_sha256": SHA,
                "text": text,
                "source_location": {"page": 1},
                "content_sha256": "c" * 64,
            }
        ],
        "stored_text_matches": [match],
    }


def fail_trace(case_id):
    return {"case_id": case_id, "gate_status": "fail", "gate_reason_codes": ["no_evidence"], "results": [], "stored_text_matches": []}


def setup(tmp_path, cases, traces):
    folder = tmp_path / "cases" / "development"
    folder.mkdir(parents=True)
    (folder / ".gitkeep").write_text("")
    for c in cases:
        (folder / f"{c['case_id']}.json").write_text(json.dumps(c))
    trace_file = tmp_path / "traces.json"
    trace_file.write_text(json.dumps(traces))
    return tmp_path / "cases", trace_file, tmp_path / "out" / "report.json"


def run(root, *args):
    return main(["--partition", "development", *args], cases_root=root)


def full(root, traces, out):
    return run(root, "--pipeline", "stub", "--traces", str(traces), "--out", str(out))


def test_report_and_exit_zero(tmp_path):
    cases = [case("dev-0001"), UNANSWERABLE, case("dev-0003")]
    traces = [trace("dev-0001"), fail_trace("dev-0002"), fail_trace("dev-0003")]
    root, trace_file, out = setup(tmp_path, cases, traces)
    assert full(root, trace_file, out) == 0
    report = json.loads(out.read_text())
    assert list(report) == [
        "dataset_version", "partition", "pipeline_versions", "case_count", "rejected_case_count",
        "cases_per_stratum", "metrics", "blocking_failures", "per_stratum", "per_case",
        "per_stratum_counts", "counts",
    ]
    assert report["dataset_version"] == "2026-11-v1"
    assert report["partition"] == "development"
    assert report["pipeline_versions"] == {"pipeline": "stub"}
    assert report["case_count"] == 3
    assert report["rejected_case_count"] == 0
    assert report["cases_per_stratum"] == {"narrative": 2, "unanswerable": 1}
    assert report["metrics"]["passage_recall_at_k"] == {"1": 0.5, "3": 0.5, "5": 0.5, "10": 0.5, "20": 0.5, "100": 0.5}
    # Every rate carries [count, denominator]: 1 of 2 answerable cases found its passage; 0 false passes in 3 cases.
    assert report["counts"]["passage_recall_at_k"]["10"] == [1, 2]
    assert report["counts"]["false_pass_rate"] == [0, 3]
    assert report["per_stratum_counts"] == {"narrative": [1, 2], "unanswerable": None}
    assert report["metrics"]["false_pass_rate"] == 0.0
    assert report["blocking_failures"] == []
    assert report["per_stratum"] == {"narrative": 0.5, "unanswerable": None}
    assert report["per_case"] == [
        {"case_id": "dev-0003", "gate_status": "fail", "passage_recall_at_10": 0.0, "reciprocal_rank_at_10": 0.0,
         "gate_reason_codes": ["no_evidence"]},
        {"case_id": "dev-0001", "gate_status": "pass", "passage_recall_at_10": 1.0, "reciprocal_rank_at_10": 1.0,
         "gate_reason_codes": []},
        {"case_id": "dev-0002", "gate_status": "fail", "passage_recall_at_10": None, "reciprocal_rank_at_10": None,
         "gate_reason_codes": ["no_evidence"]},
    ]


def test_none_blocking_metric_is_not_a_failure(tmp_path):
    root, trace_file, out = setup(tmp_path, [case("dev-0001")], [fail_trace("dev-0001")])
    assert full(root, trace_file, out) == 0
    assert json.loads(out.read_text())["metrics"]["citation_exact_match"] is None


def test_blocking_failure_writes_report_then_exits_one(tmp_path):
    root, trace_file, out = setup(tmp_path, [case("dev-0001")], [trace("dev-0001", match=False)])
    assert full(root, trace_file, out) == 1
    assert json.loads(out.read_text())["blocking_failures"] == ["citation_exact_match"]


@pytest.mark.parametrize(
    "cases, traces",
    [
        ([case("dev-0001")], []),
        ([case("dev-0001")], [trace("dev-0001"), trace("dev-0001")]),
        ([case("dev-0001")], [trace("dev-0001"), trace("dev-0009")]),
        ([case("dev-0001")], [{"case_id": "dev-0001"}]),
        ([case("dev-0001")], {"not": "a list"}),
        ([case("dev-0001"), case("dev-0002", dataset_version="other")], [trace("dev-0001"), trace("dev-0002")]),
        ([case("reg-0001", dataset_partition="regression")], [trace("reg-0001")]),
        ([case("dev-0001", question=None)], [trace("dev-0001")]),
        ([], []),
    ],
)
def test_invalid_input_exits_one_without_report(tmp_path, capsys, cases, traces):
    root, trace_file, out = setup(tmp_path, cases, traces)
    assert full(root, trace_file, out) == 1
    assert not out.exists()
    assert capsys.readouterr().err.strip()


@pytest.mark.parametrize("name, content", [("dev-0007.json", json.dumps(case("dev-0001"))), ("dev-0001.json", "{")])
def test_wrong_file_name_or_broken_json_exits_one(tmp_path, capsys, name, content):
    root, _, _ = setup(tmp_path, [], [])
    (root / "development" / name).write_text(content)
    assert run(root, "--validate-only") == 1
    assert name in capsys.readouterr().err


def test_validate_only_prints_count_and_writes_no_report(tmp_path, capsys):
    root, _, out = setup(tmp_path, [case("dev-0001"), UNANSWERABLE], [])
    assert run(root, "--validate-only", "--out", str(out)) == 0
    assert capsys.readouterr().out.strip() == "2"
    assert not out.exists()


@pytest.mark.parametrize(
    "args", [[], ["--pipeline", "live"], ["--pipeline", "stub", "--traces", "/does/not/exist"]]
)
def test_argument_errors_exit_one(tmp_path, args):
    root, _, _ = setup(tmp_path, [case("dev-0001")], [])
    assert run(root, *args) == 1


def test_blocking_failure_names_the_metric_and_the_case(tmp_path, capsys):
    root, trace_file, out = setup(
        tmp_path, [case("dev-0001"), case("dev-0002")], [trace("dev-0001"), trace("dev-0002", match=False)]
    )
    assert full(root, trace_file, out) == 1
    err = capsys.readouterr().err
    assert "citation_exact_match" in err and "dev-0002" in err and "dev-0001" not in err


@pytest.mark.parametrize("entry", ["dev-0002.JSON", "dev-0002.json.bak", "sub/"])
def test_unexpected_entry_in_a_partition_is_an_error(tmp_path, capsys, entry):
    root, _, _ = setup(tmp_path, [case("dev-0001")], [])
    path = root / "development" / entry.rstrip("/")
    path.mkdir() if entry.endswith("/") else path.write_text("{}")
    assert run(root, "--validate-only") == 1
    assert path.name in capsys.readouterr().err


def test_hidden_files_are_ignored(tmp_path):
    root, _, _ = setup(tmp_path, [case("dev-0001")], [])
    (root / "development" / ".DS_Store").write_text("x")
    assert run(root, "--validate-only") == 0


@pytest.mark.parametrize(
    "bad, named",
    [({"case_id": "dev-0001"}, "dev-0001"), ("not an object", "trace 0")],
)
def test_invalid_trace_error_names_the_trace(tmp_path, capsys, bad, named):
    root, trace_file, out = setup(tmp_path, [case("dev-0001")], [bad])
    assert full(root, trace_file, out) == 1
    assert named in capsys.readouterr().err


def test_mixed_dataset_versions_name_the_files(tmp_path, capsys):
    root, _, _ = setup(tmp_path, [case("dev-0001"), case("dev-0002", dataset_version="other")], [])
    assert run(root, "--validate-only") == 1
    err = capsys.readouterr().err
    assert "dev-0001.json" in err and "dev-0002.json" in err


@pytest.mark.parametrize("target", ["folder", "file/report.json"])
def test_unwritable_out_exits_one_with_a_message(tmp_path, capsys, target):
    root, trace_file, _ = setup(tmp_path, [case("dev-0001")], [trace("dev-0001")])
    (tmp_path / "folder").mkdir()
    (tmp_path / "file").write_text("")
    assert full(root, trace_file, tmp_path / target) == 1
    assert "cannot write the report" in capsys.readouterr().err


def test_help_points_to_the_case_format(tmp_path, capsys):
    with pytest.raises(SystemExit) as stop:
        run(tmp_path, "--help")
    assert stop.value.code == 0
    assert "B9-S2-A" in capsys.readouterr().out


def test_rejected_cases_are_not_scored_and_are_counted(tmp_path, capsys):
    cases = [case("dev-0001"), case("dev-0002", review_status="rejected"), case("dev-0003", review_status="approved")]
    traces = [trace("dev-0001"), fail_trace("dev-0002"), fail_trace("dev-0003")]
    root, trace_file, out = setup(tmp_path, cases, traces)
    assert full(root, trace_file, out) == 0
    report = json.loads(out.read_text())
    assert report["case_count"] == 2 and report["rejected_case_count"] == 1
    assert sorted(o["case_id"] for o in report["per_case"]) == ["dev-0001", "dev-0003"]
    assert report["cases_per_stratum"] == {"narrative": 2}
    assert report["metrics"]["passage_recall_at_k"]["10"] == 0.5  # the rejected case would have made it 0.33
    assert "1 rejected case" in capsys.readouterr().err


def test_a_rejected_case_needs_no_trace(tmp_path):
    root, trace_file, out = setup(tmp_path, [case("dev-0001"), case("dev-0002", review_status="rejected")], [trace("dev-0001")])
    assert full(root, trace_file, out) == 0


def test_every_case_rejected_exits_one_without_report(tmp_path, capsys):
    root, trace_file, out = setup(tmp_path, [case("dev-0001", review_status="rejected")], [])
    assert full(root, trace_file, out) == 1
    assert not out.exists()
    assert "every case in development is rejected" in capsys.readouterr().err


def test_validate_only_counts_every_valid_file_rejected_included(tmp_path, capsys):
    root, _, _ = setup(tmp_path, [case("dev-0001"), case("dev-0002", review_status="rejected")], [])
    assert run(root, "--validate-only") == 0
    assert capsys.readouterr().out == "2\n"


def test_a_hash_only_case_gets_its_words_back_from_the_private_copy_and_never_from_a_different_quote(tmp_path):
    from evaluation.runner import load_cases
    from evaluation.schema import quote_hash

    words = "a quote of twenty characters or more"
    sha = "a" * 64
    case = {"case_id": "dev-0001", "question": "q?", "use_case": "rule_lookup", "expected_query_class": "exact_value", "answerability": "answerable",
            "strata": ["narrative"], "expected_sources": [{"source_sha256": sha}], "dataset_partition": "development", "dataset_version": "v1",
            "reviewer": "Ivan", "review_status": "approved", "expected_passages": [{"source_sha256": sha, "quote_sha256": quote_hash(words)}]}
    (tmp_path / "cases" / "development").mkdir(parents=True)
    (tmp_path / "cases" / "development" / "dev-0001.json").write_text(json.dumps(case))
    assert load_cases(tmp_path / "cases", "development")[0].expected_passages[0].quote is None  # no private copy: nothing restored
    (tmp_path / "cases-private" / "development").mkdir(parents=True)
    private = {**case, "expected_passages": [{"source_sha256": sha, "quote": words}]}
    (tmp_path / "cases-private" / "development" / "dev-0001.json").write_text(json.dumps(private))
    assert load_cases(tmp_path / "cases", "development")[0].expected_passages[0].words() == words
    (tmp_path / "cases-private" / "development" / "dev-0001.json").write_text(json.dumps({**case, "expected_passages": [{"source_sha256": sha, "quote": words + " changed"}]}))
    assert load_cases(tmp_path / "cases", "development")[0].expected_passages[0].quote is None  # a quote that does not hash to the case's is refused
