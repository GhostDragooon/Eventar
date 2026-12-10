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


# Review fixes after the S4-D bake-off: float32, offline Hub, RuntimeError, one load per version, the database reason.

class FakeST:
    calls = []

    def __init__(self, model, **kwargs):
        FakeST.calls.append((model, kwargs, os.environ.get("HF_HUB_OFFLINE")))
        if model == "boom":
            raise RuntimeError("torch")

    def encode(self, texts, **kwargs):
        raise RuntimeError("torch")


@pytest.fixture
def fake_st(monkeypatch):
    import types
    monkeypatch.setitem(sys.modules, "sentence_transformers", types.SimpleNamespace(SentenceTransformer=FakeST))
    monkeypatch.setitem(sys.modules, "torch", types.SimpleNamespace(float32="float32"))
    monkeypatch.delenv("HF_HUB_OFFLINE", raising=False)
    FakeST.calls = []
    return FakeST


def test_local_loader_pins_float32_and_offline(fake_st):
    from rag_api.embedders.local import LocalEmbedder
    e = LocalEmbedder("Qwen/x@abc", "query")
    model, kwargs, offline = fake_st.calls[0]
    assert (model, kwargs["revision"], kwargs["model_kwargs"], kwargs["local_files_only"]) == ("Qwen/x", "abc", {"dtype": "float32"}, True)
    assert offline == "1"
    with pytest.raises(EmbedderError):
        e.embed_query("q")  # a RuntimeError from torch at encode time
    with pytest.raises(EmbedderError):
        LocalEmbedder("boom@abc", None)  # and at load time


def test_get_loads_each_version_once_under_concurrency(monkeypatch):
    import threading
    import time

    from rag_api import embedders
    loads = []

    def slow(version):
        loads.append(version)
        time.sleep(0.05)
        return object()

    monkeypatch.setattr(embedders, "_load", __import__("functools").cache(slow))
    out = []
    threads = [threading.Thread(target=lambda: out.append(embedders.get("v"))) for _ in range(4)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert loads == ["v"] and len({id(o) for o in out}) == 1


def test_database_reason_is_printed(monkeypatch, capsys):
    import httpx

    from rag_api.postgrest import PgError, send

    client = httpx.Client(base_url="http://x", transport=httpx.MockTransport(
        lambda r: httpx.Response(400, json={"code": "22023", "message": "index still has an open assignment"})))
    with pytest.raises(PgError) as caught:
        send(client, "POST", "/rest/v1/rpc/f")
    assert (caught.value.code, caught.value.message) == ("22023", "index still has an open assignment")

    def failing(args):
        raise caught.value

    parser = embed.Parser(prog="t")
    parser.set_defaults(func=failing)
    monkeypatch.setattr(embed, "run", lambda args: args.func(args))
    assert embed.cli(parser, []) == 5
    assert "database error: 22023: index still has an open assignment" in capsys.readouterr().err


@pytest.mark.parametrize("version, promoted", [(None, True), ("0b6e00f0-0000-4000-8000-000000000001", False)])
def test_build_promotes_only_without_version(monkeypatch, capsys, version, promoted):
    import types
    moved = []
    db = types.SimpleNamespace(set_status=lambda i, s: moved.append(s))
    monkeypatch.setattr(embed, "read_index", lambda db, i: {"id": i, "name": "n", "status": "draft", "embedding_version": MOCK_VERSION,
                                                           "storage_table": "emb_x"})
    monkeypatch.setattr(embed, "scope_versions", lambda db, v: [v] if v else None)
    monkeypatch.setattr(embed, "scope_chunks", lambda *a: [])
    monkeypatch.setattr(embed, "stored", lambda *a: set())
    monkeypatch.setattr(embed, "reconcile", lambda *a: {"missing": 0, "hash_mismatch": 0})
    monkeypatch.setattr(embed, "report", lambda r: None)
    embed.cmd_build(types.SimpleNamespace(index="i", version=version), db)
    assert moved == (["building", "evaluating"] if promoted else ["building"])
