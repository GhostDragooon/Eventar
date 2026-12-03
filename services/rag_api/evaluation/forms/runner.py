"""Score predicted form field maps against gold field maps (card B9-S2-C).

Run from services/rag_api/:

    PYTHONPATH=src uv run python -m evaluation.forms.runner --predicted DIR [--gold DIR] [--out FILE]
    PYTHONPATH=src uv run python -m evaluation.forms.runner --validate-only [--gold DIR]
"""

EPILOG = """\
File rules (both folders):
  * Only files ending in exactly .json are read. Everything else is ignored.
  * The file name is <template_sha256>.json, and must equal the template_sha256 inside the file (64 lower-case hex).
  * Gold files are GoldMap, predicted files are PredictedMap (src/rag_api/forms/models.py; metric rules R3.5 and
    card B9-S2-C in docs/plans/2026-08-29-rag-execution-plan.md, from the repo root).
  * Every gold file needs a predicted file with the same name; an extra predicted file is an error.
  * All gold files share one dataset_version. A predicted file's fill_method and page_count equal its gold file's.

Output: a one-line summary, then the report path on the last line of stdout. The report is JSON.
Default --out: <repo root>/scratch-demo/rag-eval/forms-<UTC stamp>.json
citation_verbatim = predicted citations with verbatim true (quote is word for word in the stored source) / all predicted citations.
It must be 1.0; null (n/a) means there were no predicted citations, so nothing was checked.

Exit 0. Exit 1 for bad arguments, an invalid file, or citation_verbatim below 1.0 (the report is written first).
"""

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

from pydantic import ValidationError

from evaluation.forms.metrics import METRICS, field_extraction_recall, field_map_accuracy
from rag_api.forms.models import GoldMap, PredictedMap

GOLD_ROOT = Path(__file__).resolve().parent / "gold"
BLOCKING = ("citation_verbatim",)


class Invalid(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):  # argparse would exit 2
        raise Invalid(f"{message}. Run with --help for usage.")


def describe(error: Exception) -> str:
    if isinstance(error, ValidationError):
        parts = []
        for e in error.errors():
            where = ".".join(map(str, e["loc"]))
            parts.append(f"{where + ': ' if where else ''}{e['msg'].removeprefix('Value error, ')}")
        return "; ".join(parts)
    return str(error)


def skipped(folder: Path) -> str:
    others = sorted(p.name for p in folder.iterdir() if not p.name.startswith(".") and not p.name.endswith(".json"))
    return f" Not read (only files ending in .json are read): {', '.join(others)}." if others else ""


def load(folder: Path, model, role: str) -> tuple[dict, list[str]]:
    if not folder.is_dir():
        return {}, [f"--{role}: {folder} is not a folder"]
    maps, problems = {}, []
    for path in sorted(folder.glob("*.json")):
        try:
            loaded = model.model_validate_json(path.read_bytes())
        except (OSError, ValueError) as error:
            problems.append(f"{role}/{path.name}: {describe(error)}")
            continue
        if path.name != f"{loaded.template_sha256}.json":
            problems.append(f"{role}/{path.name}: file name is not {loaded.template_sha256}.json")
            continue
        maps[loaded.template_sha256] = loaded
    return maps, problems


def load_gold(folder: Path) -> dict[str, GoldMap]:
    gold, problems = load(folder, GoldMap, "gold")
    if not gold and not problems:
        problems.append(f"{folder}: no gold file.{skipped(folder)} Pass --gold DIR to use another folder.")
    versions = {}
    for sha, g in gold.items():
        versions.setdefault(g.dataset_version, f"{sha}.json")
    if len(versions) > 1:
        found = ", ".join(f"{v} (e.g. {name})" for v, name in versions.items())
        problems.append(f"gold files have more than one dataset_version: {found}")
    if problems:
        raise Invalid(*problems)
    return gold


def load_predicted(folder: Path, gold: dict[str, GoldMap]) -> dict[str, PredictedMap]:
    predicted, problems = load(folder, PredictedMap, "predicted")
    folder_ok = folder.is_dir()
    for sha, g in gold.items():
        p = predicted.get(sha)
        if p is None:
            if folder_ok and not any(m.startswith(f"predicted/{sha}.json:") for m in problems):
                problems.append(f"predicted/{sha}.json: no predicted file for this gold template in {folder}.{skipped(folder)}")
        elif (p.fill_method, p.page_count) != (g.fill_method, g.page_count):
            problems.append(
                f"predicted/{sha}.json: predicted is {p.fill_method} with {p.page_count} pages, "
                f"gold is {g.fill_method} with {g.page_count} pages; they must match"
            )
    problems += [f"predicted/{sha}.json: predicted file has no gold template" for sha in predicted if sha not in gold]
    if problems:
        raise Invalid(*problems)
    return predicted


def build_report(gold: dict[str, GoldMap], predicted: dict[str, PredictedMap]) -> dict:
    pairs = [(gold[sha], predicted[sha]) for sha in sorted(gold)]
    metrics = {name: fn(pairs) for name, fn in METRICS.items()}
    per_template = [
        {
            "template_sha256": g.template_sha256,
            "field_extraction_recall": field_extraction_recall([(g, p)]),
            "field_map_accuracy": field_map_accuracy([(g, p)]),
        }
        for g, p in pairs
    ]
    # A map has at least one field, so a per-template accuracy is never null: no null-last rule is needed.
    # `pairs` is already in hash order and the sort is stable, so equal accuracies stay hash-ordered.
    per_template.sort(key=lambda t: t["field_map_accuracy"])
    return {
        "dataset_version": pairs[0][0].dataset_version,
        "template_count": len(pairs),
        "field_count": sum(len(g.fields) for g, _ in pairs),
        "metrics": metrics,
        "blocking_failures": [n for n in BLOCKING if metrics[n] is not None and metrics[n] < 1.0],
        "per_template": per_template,
    }


def summary(report: dict) -> str:
    m, fields = report["metrics"], report["field_count"]
    verbatim = "n/a (no predicted citations)" if m["citation_verbatim"] is None else f"{m['citation_verbatim']:.2f}"
    return (
        f"{report['template_count']} template{'s' * (report['template_count'] != 1)}, "
        f"{fields} gold field{'s' * (fields != 1)} | recall {m['field_extraction_recall']:.2f} | "
        f"map accuracy {m['field_map_accuracy']:.2f} | citation_verbatim {verbatim}"
    )


def default_out() -> Path:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    return Path(__file__).resolve().parents[4] / "scratch-demo" / "rag-eval" / f"forms-{stamp}.json"


def main(argv: list[str] | None = None) -> int:
    parser = Parser(
        prog="evaluation.forms.runner", description=__doc__, epilog=EPILOG, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--gold", type=Path, default=GOLD_ROOT, metavar="DIR", help="gold maps (default: %(default)s)")
    parser.add_argument("--predicted", type=Path, metavar="DIR", help="predicted maps; required unless --validate-only")
    parser.add_argument("--out", type=Path, metavar="FILE", help="where to write the JSON report (default: see below)")
    parser.add_argument("--validate-only", action="store_true", help="check the gold files only; read no predicted file, write no report")
    try:
        args = parser.parse_args(argv)
        if not args.validate_only and args.predicted is None:
            raise Invalid("--predicted is required unless --validate-only is given. Run with --help for usage.")
        gold = load_gold(args.gold)
        if args.validate_only:
            print(f"OK: {len(gold)} gold file{'s' * (len(gold) != 1)} valid (dataset_version {next(iter(gold.values())).dataset_version})")
            return 0
        report = build_report(gold, load_predicted(args.predicted, gold))
        out = args.out or default_out()
        try:
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_text(json.dumps(report, indent=2) + "\n")
        except OSError as error:
            raise Invalid(f"cannot write the report: {error}") from error
    except Invalid as error:
        print(*error.args, sep="\n", file=sys.stderr)
        return 1
    print(summary(report))
    print(out)
    if report["blocking_failures"]:
        names = ", ".join(f"{n} {report['metrics'][n]:.2f}" for n in report["blocking_failures"])
        print(f"FAIL: {names} (must be 1.0). The report is written to {out}.", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
