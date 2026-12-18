"""Each pinned gate config, broken three ways (emptied, key deleted, NaN inserted), must stop verify(): the two vacuities the audit found
(key_patterns emptied in scope_v1.json, a capacity key deleted in the contract) and every sibling file."""

import json
import shutil
from pathlib import Path

import pytest

from rag_api import config_pins

ROOT = config_pins.ROOT


def _copy(tmp_path):
    for rel in config_pins.FILES:
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(ROOT / rel, tmp_path / rel)
    return tmp_path


def test_the_committed_files_pass():
    config_pins.verify()


def _break(kind, f: Path):
    d = json.loads(f.read_text())
    if kind == "empty":
        f.write_text("")
        return
    if kind == "nan":
        f.write_text(f.read_text().rstrip().rstrip("}").rstrip() + ', "x": NaN}')
        return
    key = next(iter(d))
    del d[key]
    f.write_text(json.dumps(d))


@pytest.mark.parametrize("kind", ["empty", "delete_key", "nan"])
@pytest.mark.parametrize("rel", config_pins.FILES)
def test_a_broken_file_stops_the_start(tmp_path, rel, kind):
    root = _copy(tmp_path)
    _break(kind, root / rel)
    with pytest.raises(Exception):  # noqa: B017 (RuntimeError from verify, or JSON error while reading)
        config_pins.verify(root)


def test_the_two_audit_vacuities_are_named(tmp_path):
    root = _copy(tmp_path)
    f = root / "scope_v1.json"
    d = json.loads(f.read_text()); d["key_patterns"] = []; f.write_text(json.dumps(d))
    with pytest.raises(RuntimeError, match="key_patterns|hash differs"):
        config_pins.verify(root)
    root = _copy(tmp_path / "b")
    f = root / "forms/contracts/hkcp_cme_application_v1.json"
    d = json.loads(f.read_text()); next(x for x in d["fields"] if "capacity" in x).pop("capacity"); f.write_text(json.dumps(d))
    with pytest.raises(RuntimeError, match="hash differs"):
        config_pins.verify(root)
