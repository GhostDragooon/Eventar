"""Run from services/rag_api/:

    uv run python -m evaluation.runner --partition development --pipeline stub --traces <file> [--out <file>]
    uv run python -m evaluation.runner --partition development --validate-only

Case files are evaluation/cases/<partition>/<case_id>.json. Their format and the trace format are in card
B9-S2-A of docs/plans/2026-08-29-rag-execution-plan.md.

Cases with review_status "rejected" are loaded and validated but not scored; the report counts them (rejected_case_count) and stderr says "<n> rejected case(s) not scored".

Exit 0, or 1 for bad arguments, an invalid case or trace, or a blocking metric below 1.0.
"""

import argparse
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import get_args

from evaluation.metrics.registry import REGISTRY, passage_recall_at_k, reciprocal_rank
from evaluation.pipelines import StubPipeline
from evaluation.schema import Case, CaseOutcome, Partition, Report

CASES_ROOT = Path(__file__).resolve().parent / "cases"
KS = (5, 10, 20)


class Invalid(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):  # argparse would exit 2
        raise Invalid(message)


def load_cases(root: Path, partition: str) -> list[Case]:
    # Hidden files (.gitkeep, .DS_Store) aside, every entry must be a case file: a misnamed one is not skipped.
    paths = sorted(p for p in (root / partition).glob("*") if not p.name.startswith("."))
    if not paths:
        raise Invalid(f"{partition}: no case file")
    cases = []
    for path in paths:
        try:
            case = Case.model_validate_json(path.read_bytes())
        except (OSError, ValueError) as error:
            raise Invalid(f"{path.name}: {error}") from error
        if case.dataset_partition != partition:
            raise Invalid(f"{path.name}: dataset_partition is not {partition}")
        if path.name != f"{case.case_id}.json":
            raise Invalid(f"{path.name}: file name is not {case.case_id}.json")
        cases.append(case)
    versions = {c.dataset_version: f"{c.case_id}.json" for c in cases}
    if len(versions) > 1:
        found = ", ".join(f"{version} (e.g. {name})" for version, name in versions.items())
        raise Invalid(f"{partition}: cases have more than one dataset_version: {found}")
    return cases


def run_stub(cases: list[Case], traces_path: Path) -> list:
    try:
        pipeline = StubPipeline(traces_path)
        extra = sorted(set(pipeline.traces) - {c.case_id for c in cases})
        if extra:
            raise ValueError(f"traces for cases not in the partition: {', '.join(extra)}")
        # A rejected case is not scored, so it needs no trace; a trace for one is still allowed.
        return [(case, pipeline.run(case)) for case in cases if case.review_status != "rejected"]
    except (OSError, ValueError) as error:
        raise Invalid(f"{traces_path.name}: {error}") from error


def build_report(partition: str, pairs: list, rejected: int = 0) -> Report:
    metrics, blocking_failures = {}, []
    for name, metric in REGISTRY.items():
        if metric.by_k:
            metrics[name] = {str(k): metric.fn(pairs, k) for k in KS}
            continue
        metrics[name] = value = metric.fn(pairs)
        if metric.blocking and value is not None and value < 1.0:
            blocking_failures.append(name)
    outcomes = [
        CaseOutcome(
            case_id=case.case_id,
            gate_status=trace.gate_status,
            passage_recall_at_10=passage_recall_at_k([(case, trace)], 10),
            reciprocal_rank_at_10=reciprocal_rank([(case, trace)], 10),
        )
        for case, trace in pairs
    ]
    outcomes.sort(key=lambda o: (o.passage_recall_at_10 is None, o.passage_recall_at_10 or 0.0, o.case_id))
    return Report(
        dataset_version=pairs[0][0].dataset_version,
        partition=partition,
        pipeline_versions={"pipeline": "stub"},
        case_count=len(pairs),
        rejected_case_count=rejected,
        cases_per_stratum=Counter(s for case, _ in pairs for s in set(case.strata)),
        metrics=metrics,
        blocking_failures=blocking_failures,
        per_case=outcomes,
    )


def explain(failures: list[str], pairs: list) -> str:
    parts = []
    for name in failures:
        ids = [c.case_id for c, t in pairs if REGISTRY[name].fn([(c, t)]) not in (None, 1.0)]
        parts.append(f"{name} (cases: {', '.join(ids)})")
    return f"blocking metric below 1.0: {'; '.join(parts)}"


def default_out(partition: str) -> Path:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    return Path(__file__).resolve().parents[3] / "scratch-demo" / "rag-eval" / f"{partition}-{stamp}.json"


def main(argv: list[str] | None = None, cases_root: Path = CASES_ROOT) -> int:
    parser = Parser(prog="evaluation.runner", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--partition", required=True, choices=get_args(Partition))
    parser.add_argument("--pipeline", choices=["stub"], default=None)
    parser.add_argument("--traces", type=Path)
    parser.add_argument("--out", type=Path)
    parser.add_argument("--validate-only", action="store_true")
    try:
        args = parser.parse_args(argv)
        if not args.validate_only and (args.pipeline is None or args.traces is None):
            raise Invalid("--pipeline stub and --traces are required unless --validate-only is given")
        cases = load_cases(cases_root, args.partition)
        if args.validate_only:
            print(len(cases))
            return 0
        rejected = sum(c.review_status == "rejected" for c in cases)
        if rejected == len(cases):
            raise Invalid(f"every case in {args.partition} is rejected: nothing to score")
        pairs = run_stub(cases, args.traces)
        report = build_report(args.partition, pairs, rejected)
        if rejected:
            print(f"{rejected} rejected case{'s' if rejected > 1 else ''} not scored", file=sys.stderr)
        out = args.out or default_out(args.partition)
        try:
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_text(report.model_dump_json(indent=2) + "\n")
        except OSError as error:
            raise Invalid(f"cannot write the report: {error}") from error
    except Invalid as error:
        print(error, file=sys.stderr)
        return 1
    print(out)
    if report.blocking_failures:
        print(explain(report.blocking_failures, pairs), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
