import json
from pathlib import Path
from typing import Protocol

from evaluation.schema import Case, Trace


class Pipeline(Protocol):
    def run(self, case: Case) -> Trace: ...


class StubPipeline:
    """Replays traces recorded in a JSON list. The real pipeline arrives in Stage 3."""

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
