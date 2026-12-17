"""Run from services/rag_api/:

    uv run python -m evaluation.runner --partition development --pipeline stub --traces <file> [--out <file>]
    RAG_STAFF_JWT=<eventar_staff token> [RAG_API_URL=http://127.0.0.1:8100] \
      PYTHONPATH=src uv run python -m evaluation.runner --partition development --pipeline live [--out <file>] \
      [--embedding-index <uuid>] [--allow-mock-index]
    uv run python -m evaluation.runner --partition development --validate-only

Case files are evaluation/cases/<partition>/<case_id>.json. Their format and the trace format are in card
B9-S2-A of docs/plans/2026-08-29-rag-execution-plan.md.

Cases with review_status "rejected" are loaded and validated but not scored; the report counts them (rejected_case_count) and stderr says "<n> rejected case(s) not scored".

The live pipeline posts every case to a running rag_api (evaluation mode). It refuses to run when the token can read an
indexed organisation_private body_rule_source version (it would turn matches into CROSS_ORG_CANDIDATE). The token must belong to an
eventar_staff user; a wrong role fails the first case with HTTP 403. Each case writes one retrieval_traces row, plus
one warm-up row before case 1. --embedding-index (live only) asks the API to use that index for every case, whatever is
assigned (plan R5.4 item 20); the report records it as pipeline_versions.requested_embedding_index_id.

Exit 0, or 1 for bad arguments, an invalid case or trace, a failed live call, or a blocking metric below 1.0.
"""

import argparse
import json
import os
import sys
import uuid
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path
from typing import get_args

from evaluation.metrics.registry import REGISTRY, passage_recall_at_k, reciprocal_rank
from evaluation.pipelines import LivePipeline, StubPipeline, private_versions
from evaluation.schema import Case, CaseOutcome, Partition, Report, quote_hash

CASES_ROOT = Path(__file__).resolve().parent / "cases"
KS = (1, 3, 5, 10, 20, 100)  # 100: the Stage 7 reranker input, the whole fused pool


class Invalid(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):  # argparse would exit 2
        raise Invalid(message)


def restore_quotes(case: Case, private: Path) -> Case:
    """Put back the quote of each passage that carries only a hash, from the private copy of the case. No copy leaves the quote None."""
    file = private / f"{case.case_id}.json"
    if not file.exists() or all(p.quote for p in case.expected_passages):
        return case
    words = {quote_hash(p["quote"]): p["quote"] for p in json.loads(file.read_text())["expected_passages"]}
    return case.model_copy(update={"expected_passages": [p if p.quote else p.model_copy(update={"quote": words.get(p.quote_sha256)}) for p in case.expected_passages]})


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
        cases.append(restore_quotes(case, root.parent / "cases-private" / partition))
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


def run_live(cases: list[Case], embedding_index_id: str | None = None, allow_mock: bool = False) -> tuple[list, dict[str, str]]:
    """Asks the running API for every case that is not rejected. Returns (case, trace) pairs and the pipeline versions."""
    token = os.environ.get("RAG_STAFF_JWT")
    if not token:
        raise Invalid("RAG_STAFF_JWT is not set: sign in as an eventar_staff user (README, Retrieval) and export it")
    base_url = os.environ.get("RAG_API_URL", "http://127.0.0.1:8100")
    try:
        private = private_versions(token)
    except Exception as error:
        raise Invalid(f"cannot check for private documents: {type(error).__name__}: {error}. Run from services/rag_api with PYTHONPATH=src and the three Supabase variables; PGRST301 or PGRST303 means the token is invalid or expired: sign in again") from error
    if private:
        raise Invalid("indexed organisation_private documents are readable by this token: " + "; ".join(private))
    pipeline = LivePipeline(base_url, token, embedding_index_id, allow_mock=allow_mock)
    try:
        pipeline.warm_up()
        pairs = [(case, pipeline.run(case)) for case in cases if case.review_status != "rejected"]
    except ValueError as error:
        raise Invalid(str(error)) from error
    # The pre-check ran before the first case. A private file that appears during the run (a peer session's fixture)
    # makes the gate answer CROSS_ORG_CANDIDATE; scoring those as ordinary failures would hide it.
    hit = [c.case_id for c, t in pairs if "CROSS_ORG_CANDIDATE" in t.gate_reason_codes]
    if hit:
        raise Invalid("an organisation_private document appeared during the run (CROSS_ORG_CANDIDATE for "
                      + ", ".join(hit) + "): run again when no other session is writing documents")
    requested = {"requested_embedding_index_id": embedding_index_id} if embedding_index_id else {}
    return pairs, {"pipeline": "live", **(pipeline.pipeline_versions or {}), **requested}


def tally(rate) -> list | None:
    """[count, denominator] of a metric value. Recall counts are sums of per-case fractions, so they can be 18.5."""
    return None if rate is None else [round(rate.numerator, 4), rate.denominator]


def build_report(partition: str, pairs: list, rejected: int = 0, pipeline_versions: dict | None = None) -> Report:
    metrics, counts, blocking_failures = {}, {}, []
    for name, metric in REGISTRY.items():
        if metric.by_k:
            metrics[name] = {str(k): metric.fn(pairs, k) for k in KS}
            counts[name] = {k: tally(v) for k, v in metrics[name].items()}
            continue
        metrics[name] = value = metric.fn(pairs)
        counts[name] = tally(value)
        if metric.blocking and value is not None and value < 1.0:
            blocking_failures.append(name)
    strata = {s for case, _ in pairs for s in case.strata}
    outcomes = [
        CaseOutcome(
            case_id=case.case_id,
            gate_status=trace.gate_status,
            passage_recall_at_10=passage_recall_at_k([(case, trace)], 10),
            reciprocal_rank_at_10=reciprocal_rank([(case, trace)], 10),
            gate_reason_codes=trace.gate_reason_codes,
        )
        for case, trace in pairs
    ]
    outcomes.sort(key=lambda o: (o.passage_recall_at_10 is None, o.passage_recall_at_10 or 0.0, o.case_id))
    return Report(
        dataset_version=pairs[0][0].dataset_version,
        partition=partition,
        pipeline_versions=pipeline_versions or {"pipeline": "stub"},
        case_count=len(pairs),
        rejected_case_count=rejected,
        cases_per_stratum=Counter(s for case, _ in pairs for s in set(case.strata)),
        metrics=metrics,
        blocking_failures=blocking_failures,
        per_stratum=(per_stratum := {s: passage_recall_at_k([p for p in pairs if s in p[0].strata], 5) for s in sorted(strata)}),
        per_stratum_counts={s: tally(v) for s, v in per_stratum.items()},
        counts=counts,
        per_case=outcomes,
    )


def explain(failures: list[str], pairs: list) -> str:
    parts = []
    for name in failures:
        ids = [c.case_id for c, t in pairs if REGISTRY[name].fn([(c, t)]) not in (None, 1.0)]
        parts.append(f"{name} (cases: {', '.join(ids)})")
    return f"blocking metric below 1.0: {'; '.join(parts)}"


def default_out(partition: str) -> Path:
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    return Path(__file__).resolve().parents[3] / "scratch-demo" / "rag-eval" / f"{partition}-{stamp}.json"


def main(argv: list[str] | None = None, cases_root: Path = CASES_ROOT) -> int:
    parser = Parser(prog="evaluation.runner", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--partition", required=True, choices=get_args(Partition))
    parser.add_argument("--pipeline", choices=["stub", "live"], default=None)
    parser.add_argument("--traces", type=Path)
    parser.add_argument("--out", type=Path)
    parser.add_argument("--validate-only", action="store_true")
    parser.add_argument("--embedding-index", type=uuid.UUID)
    parser.add_argument("--allow-mock-index", action="store_true", help="test runs only: the mock embedding index is otherwise refused")
    try:
        args = parser.parse_args(argv)
        if args.embedding_index and (args.validate_only or args.pipeline != "live"):
            raise Invalid("--embedding-index is only for --pipeline live")
        if not args.validate_only and (args.pipeline is None or (args.pipeline == "stub" and args.traces is None)):
            raise Invalid("--pipeline stub|live is required unless --validate-only is given, and --traces with stub")
        cases = load_cases(cases_root, args.partition)
        if args.validate_only:
            print(len(cases))
            return 0
        rejected = sum(c.review_status == "rejected" for c in cases)
        if rejected == len(cases):
            raise Invalid(f"every case in {args.partition} is rejected: nothing to score")
        versions = None
        if args.pipeline == "live" and args.traces:
            raise Invalid("--traces is only for --pipeline stub")
        if args.pipeline == "live":
            pairs, versions = run_live(cases, str(args.embedding_index) if args.embedding_index else None, args.allow_mock_index)
        else:
            pairs = run_stub(cases, args.traces)
        report = build_report(args.partition, pairs, rejected, versions)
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
