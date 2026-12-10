"""B9-S4-B unit tests: mock embedder, registry, embed argument parsing. No database, no embed group needed."""

import math
import os
import subprocess
import sys

import pytest

from rag_api.embedders import MOCK_VERSION, EmbedderError, get
from rag_api.embedders.mock import vector
from rag_api.worker import embed


def cosine(a, b):
    return sum(x * y for x, y in zip(a, b, strict=True))


def test_mock_is_deterministic_and_normalised():
    v = vector("CPD points for the cycle")
    assert v == vector("CPD points for the cycle")
    assert len(v) == 1024
    assert abs(math.sqrt(sum(x * x for x in v)) - 1.0) < 1e-6


def test_mock_similarity():
    e = get(MOCK_VERSION)
    assert cosine(e.embed_query("cpd points"), e.embed_documents(["cpd points"])[0]) == pytest.approx(1.0)
    assert abs(cosine(e.embed_query("alpha"), e.embed_query("beta"))) < 0.1


def test_mock_empty_text_is_zero_vector():
    assert vector("") == [0.0] * 1024
    assert vector("  ,. ") == [0.0] * 1024


def test_mock_reads_cjk_characters():
    assert vector("持續專業發展") != [0.0] * 1024


def test_unknown_version_raises():
    with pytest.raises(EmbedderError) as error:
        get("nobody/nothing@1")
    assert error.value.code == "EMBEDDER_UNAVAILABLE"


def test_import_does_not_load_sentence_transformers():
    code = "import sys, rag_api.embedders, rag_api.worker.embed; print('sentence_transformers' in sys.modules)"
    env = {**os.environ, "PYTHONPATH": "src"}
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=True, env=env)
    assert out.stdout.strip() == "False"


def test_vector_literal_round_trips():
    assert embed.literal([1.0, -0.5, 1e-05]) == "[1,-0.5,1e-05]"


@pytest.mark.parametrize("argv", [
    ["build", "--index", "not-a-uuid"],
    ["check", "--index", "0b6e00f0-0000-4000-8000-000000000000", "--version", "x"],
    ["fetch"],
    ["fetch", "--index", "0b6e00f0-0000-4000-8000-000000000000", "--version", "0b6e00f0-0000-4000-8000-000000000000"],
    ["nope"],
])
def test_bad_arguments_exit_1(argv):
    assert embed.main(argv) == 1
