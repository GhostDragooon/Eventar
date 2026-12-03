import json
from pathlib import Path

import pytest

from evaluation.forms import runner
from evaluation.forms.runner import default_out, main

SHA = "a" * 64
SHA_B = "b" * 64


def fld(key, **over):
    data = {
        "field_key": key,
        "pdf_field_name": key.upper(),
        "page": 1,
        "rect": None,
        "label_text": key,
        "field_type": "text",
        "required": True,
        "condition": None,
        "value_source": "attendee_entered",
    }
    data.update(over)
    return data


def base(sha, fields, **over):
    data = {
        "template_sha256": sha,
        "template_filename": "form.pdf",
        "fill_method": "acroform",
        "page_count": 1,
        "extraction_tool_version": "tool-1",
        "value_registry_version": "vr-1",
        "fields": fields,
    }
    data.update(over)
    return data


def gold(sha=SHA, fields=None, **over):
    data = base(sha, fields or [fld("a"), fld("b")])
    data.update(body_short_name=None, expected_citations=[], reviewer=None, review_status="approved", dataset_version="v1")
    data.update(over)
    return data


def predicted(sha=SHA, fields=None, citations=(), **over):
    data = base(sha, fields or [fld("a"), fld("b")], **over)
    data["citations"] = list(citations)
    return data


def cite(key="a", **over):
    data = {"field_key": key, "source_sha256": SHA, "quote": "q", "review_status": "approved", "verbatim": True, "supports": True}
    data.update(over)
    return data


@pytest.fixture
def dirs(tmp_path):
    (tmp_path / "gold").mkdir()
    (tmp_path / "pred").mkdir()
    return tmp_path / "gold", tmp_path / "pred"


def put(folder: Path, name: str, data) -> None:
    (folder / name).write_text(data if isinstance(data, str) else json.dumps(data))


def run(dirs, tmp_path, *extra):
    g, p = dirs
    out = tmp_path / "report.json"
    code = main(["--gold", str(g), "--predicted", str(p), "--out", str(out), *extra])
    return code, out


def test_report_has_exactly_the_planned_keys_and_exit_0(dirs, tmp_path, capsys):
    g, p = dirs
    put(g, f"{SHA}.json", gold())
    put(p, f"{SHA}.json", predicted(fields=[fld("a")], citations=[cite()]))
    code, out = run(dirs, tmp_path)
    assert code == 0
    report = json.loads(out.read_text())
    assert list(report) == ["dataset_version", "template_count", "field_count", "metrics", "blocking_failures", "per_template"]
    assert report["dataset_version"] == "v1"
    assert report["template_count"] == 1
    assert report["field_count"] == 2
    assert report["metrics"] == {
        "field_extraction_recall": 0.5,
        "field_map_accuracy": 0.5,
        "citation_coverage": 0.5,
        "citation_support_rate": 1.0,
        "citation_verbatim": 1.0,
    }
    assert report["blocking_failures"] == []
    assert report["per_template"] == [{"template_sha256": SHA, "field_extraction_recall": 0.5, "field_map_accuracy": 0.5}]
    lines = capsys.readouterr().out.strip().splitlines()
    assert lines[-1] == str(out)
    assert "1 template" in lines[0] and "2 gold fields" in lines[0] and "recall 0.50" in lines[0]


def test_null_metrics_are_not_a_failure(dirs, tmp_path):
    g, p = dirs
    put(g, f"{SHA}.json", gold(fields=[fld("a", needs_citation=False)]))
    put(p, f"{SHA}.json", predicted(fields=[fld("a")]))
    code, out = run(dirs, tmp_path)
    assert code == 0
    metrics = json.loads(out.read_text())["metrics"]
    assert metrics["citation_coverage"] is None and metrics["citation_verbatim"] is None


def test_per_template_is_sorted_by_accuracy_then_hash(dirs, tmp_path):
    g, p = dirs
    for sha, wrong in ((SHA_B, False), (SHA, False), ("c" * 64, True)):
        put(g, f"{sha}.json", gold(sha))
        put(p, f"{sha}.json", predicted(sha, fields=[fld("a", required=not wrong), fld("b")]))
    code, out = run(dirs, tmp_path)
    assert code == 0
    order = [t["template_sha256"] for t in json.loads(out.read_text())["per_template"]]
    assert order == ["c" * 64, SHA, SHA_B]


def test_unverbatim_citation_writes_the_report_then_exits_1(dirs, tmp_path, capsys):
    g, p = dirs
    put(g, f"{SHA}.json", gold())
    put(p, f"{SHA}.json", predicted(citations=[cite(verbatim=False)]))
    code, out = run(dirs, tmp_path)
    assert code == 1
    assert json.loads(out.read_text())["blocking_failures"] == ["citation_verbatim"]
    assert "citation_verbatim" in capsys.readouterr().err


def test_partly_unverbatim_citations_still_fail(dirs, tmp_path):
    g, p = dirs
    put(g, f"{SHA}.json", gold())
    put(p, f"{SHA}.json", predicted(citations=[cite(), cite(), cite(verbatim=False)]))
    code, out = run(dirs, tmp_path)
    assert code == 1
    assert json.loads(out.read_text())["metrics"]["citation_verbatim"] == pytest.approx(2 / 3)


def test_validate_only_needs_no_predicted_and_writes_nothing(dirs, tmp_path, capsys):
    g, _ = dirs
    put(g, f"{SHA}.json", gold())
    put(g, f"{SHA_B}.json", gold(SHA_B))
    assert main(["--gold", str(g), "--validate-only"]) == 0
    assert capsys.readouterr().out.strip() == "OK: 2 gold files valid (dataset_version v1)"
    assert not (tmp_path / "report.json").exists()


def test_summary_says_when_nothing_was_checked(dirs, tmp_path, capsys):
    g, p = dirs
    put(g, f"{SHA}.json", gold())
    put(p, f"{SHA}.json", predicted())
    run(dirs, tmp_path)
    assert "citation_verbatim n/a (no predicted citations)" in capsys.readouterr().out


def test_validate_only_does_not_read_predicted_files(dirs, tmp_path):
    g, p = dirs
    put(g, f"{SHA}.json", gold())
    put(p, f"{SHA}.json", "not json")
    assert main(["--gold", str(g), "--predicted", str(p), "--validate-only"]) == 0


def test_missing_predicted_argument_exits_1(dirs, capsys):
    g, _ = dirs
    put(g, f"{SHA}.json", gold())
    assert main(["--gold", str(g)]) == 1
    assert "--predicted" in capsys.readouterr().err


def test_unknown_argument_exits_1():
    assert main(["--nope"]) == 1


def assert_invalid(dirs, tmp_path, capsys, needle):
    code, out = run(dirs, tmp_path)
    assert code == 1
    assert not out.exists()
    assert needle in capsys.readouterr().err


def test_no_gold_file_is_an_error(dirs, tmp_path, capsys):
    assert_invalid(dirs, tmp_path, capsys, "no gold file")


def test_only_json_files_are_read(dirs, tmp_path):
    g, p = dirs
    put(g, f"{SHA}.json", gold())
    put(g, ".gitkeep", "")
    put(g, "notes.txt", "x")
    put(p, f"{SHA}.json", predicted())
    put(p, "readme.md", "x")
    code, _ = run(dirs, tmp_path)
    assert code == 0


def test_file_name_must_equal_the_hash_inside(dirs, tmp_path, capsys):
    g, p = dirs
    put(g, f"{SHA_B}.json", gold())
    put(p, f"{SHA}.json", predicted())
    assert_invalid(dirs, tmp_path, capsys, f"{SHA_B}.json:")


def test_invalid_gold_file_is_named(dirs, tmp_path, capsys):
    g, p = dirs
    put(g, f"{SHA}.json", gold(fields=[fld("BAD")]))
    put(p, f"{SHA}.json", predicted())
    assert_invalid(dirs, tmp_path, capsys, f"{SHA}.json:")


def test_unreadable_json_is_named(dirs, tmp_path, capsys):
    g, p = dirs
    put(g, f"{SHA}.json", gold())
    put(p, f"{SHA}.json", "{not json")
    assert_invalid(dirs, tmp_path, capsys, f"{SHA}.json:")


def test_every_invalid_file_is_reported(dirs, tmp_path, capsys):
    g, p = dirs
    put(g, f"{SHA}.json", gold(fields=[fld("BAD")]))
    put(g, f"{SHA_B}.json", gold(SHA_B, fields=[fld("BAD")]))
    put(p, f"{SHA}.json", predicted())
    code, _ = run(dirs, tmp_path)
    err = capsys.readouterr().err
    assert code == 1 and f"{SHA}.json:" in err and f"{SHA_B}.json:" in err


def test_gold_files_share_one_dataset_version(dirs, tmp_path, capsys):
    g, p = dirs
    put(g, f"{SHA}.json", gold())
    put(g, f"{SHA_B}.json", gold(SHA_B, dataset_version="v2"))
    put(p, f"{SHA}.json", predicted())
    put(p, f"{SHA_B}.json", predicted(SHA_B))
    assert_invalid(dirs, tmp_path, capsys, "dataset_version")


def test_every_gold_template_needs_a_predicted_file(dirs, tmp_path, capsys):
    g, p = dirs
    put(g, f"{SHA}.json", gold())
    put(g, f"{SHA_B}.json", gold(SHA_B))
    put(p, f"{SHA}.json", predicted())
    assert_invalid(dirs, tmp_path, capsys, f"{SHA_B}.json")


def test_an_extra_predicted_file_is_an_error(dirs, tmp_path, capsys):
    g, p = dirs
    put(g, f"{SHA}.json", gold())
    put(p, f"{SHA}.json", predicted())
    put(p, f"{SHA_B}.json", predicted(SHA_B))
    assert_invalid(dirs, tmp_path, capsys, f"{SHA_B}.json")


@pytest.mark.parametrize(
    "over",
    [
        {"page_count": 2},
        {
            "fill_method": "overlay",
            "fields": [
                fld("a", pdf_field_name=None, rect={"x": 0, "y": 0, "w": 1, "h": 1}),
                fld("b", pdf_field_name=None, rect={"x": 5, "y": 0, "w": 1, "h": 1}),
            ],
        },
    ],
)
def test_predicted_fill_method_and_page_count_must_equal_gold(dirs, tmp_path, capsys, over):
    g, p = dirs
    put(g, f"{SHA}.json", gold())
    put(p, f"{SHA}.json", {**predicted(), **over})
    assert_invalid(dirs, tmp_path, capsys, f"{SHA}.json:")


def test_unwritable_out_exits_1(dirs, tmp_path, capsys):
    g, p = dirs
    put(g, f"{SHA}.json", gold())
    put(p, f"{SHA}.json", predicted())
    blocker = tmp_path / "file"
    blocker.write_text("x")
    code = main(["--gold", str(g), "--predicted", str(p), "--out", str(blocker / "r.json")])
    assert code == 1
    assert "report" in capsys.readouterr().err


def test_default_gold_folder_exists():
    assert runner.GOLD_ROOT.is_dir()


def test_default_out_is_under_the_repo_scratch_demo():
    out = default_out()
    repo = Path(__file__).resolve().parents[3]
    assert out.parent == repo / "scratch-demo" / "rag-eval"
    assert out.name.startswith("forms-") and out.name.endswith("Z.json")


def test_file_errors_say_gold_or_predicted(dirs, tmp_path, capsys):
    g, p = dirs
    put(g, f"{SHA}.json", gold())
    put(p, f"{SHA}.json", {**predicted(), "typo": 1})
    assert_invalid(dirs, tmp_path, capsys, f"predicted/{SHA}.json:")
    put(p, f"{SHA}.json", predicted())
    put(g, f"{SHA}.json", {**gold(), "typo": 1})
    assert_invalid(dirs, tmp_path, capsys, f"gold/{SHA}.json:")


def test_a_missing_folder_is_named_as_such(dirs, tmp_path, capsys):
    g, p = dirs
    put(g, f"{SHA}.json", gold())
    code = main(["--gold", str(g), "--predicted", str(tmp_path / "nope"), "--out", str(tmp_path / "r.json")])
    assert code == 1
    assert "--predicted" in capsys.readouterr().err
    assert main(["--gold", str(tmp_path / "nope"), "--validate-only"]) == 1
    assert "--gold" in capsys.readouterr().err


def test_skipped_gold_file_is_listed(dirs, tmp_path, capsys):
    g, _ = dirs
    put(g, f"{SHA}.JSON", gold())
    assert_invalid(dirs, tmp_path, capsys, f"{SHA}.JSON")


def test_skipped_predicted_file_is_listed(dirs, tmp_path, capsys):
    g, p = dirs
    put(g, f"{SHA}.json", gold())
    put(p, f"{SHA}.json.txt", predicted())
    assert_invalid(dirs, tmp_path, capsys, f"{SHA}.json.txt")


def test_mismatch_message_gives_both_values(dirs, tmp_path, capsys):
    g, p = dirs
    put(g, f"{SHA}.json", gold())
    put(p, f"{SHA}.json", predicted(page_count=2))
    assert_invalid(dirs, tmp_path, capsys, "gold is acroform with 1 page")


def test_blocking_failure_says_what_and_where(dirs, tmp_path, capsys):
    g, p = dirs
    put(g, f"{SHA}.json", gold())
    put(p, f"{SHA}.json", predicted(citations=[cite(), cite(), cite(verbatim=False)]))
    code, out = run(dirs, tmp_path)
    err = capsys.readouterr().err
    assert code == 1
    assert "citation_verbatim 0.67" in err and "must be 1.0" in err and str(out) in err


def test_argument_errors_point_to_help(capsys):
    assert main(["--nope"]) == 1
    assert "--help" in capsys.readouterr().err


def test_help_describes_the_file_rules(capsys):
    with pytest.raises(SystemExit):
        main(["--help"])
    text = capsys.readouterr().out
    for needle in ("template_sha256", "dataset_version", "scratch-demo/rag-eval", "--predicted DIR", "models.py"):
        assert needle in text


def test_error_text_has_no_pydantic_jargon(dirs, tmp_path, capsys):
    g, p = dirs
    put(g, f"{SHA}.json", gold())
    put(p, f"{SHA}.json", predicted(citations=[cite("zzz")]))
    code, _ = run(dirs, tmp_path)
    err = capsys.readouterr().err
    assert code == 1 and "Value error" not in err and "file:" not in err
