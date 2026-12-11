"""B9-S4-B unit tests: mock embedder, registry, embed argument parsing. No database, no embed group needed."""

import math
import os
import subprocess
import sys
from typing import ClassVar

import pytest

from rag_api.embedders import ARCTIC_VERSION as ARCTIC
from rag_api.embedders import BGE_M3_VERSION as BGE_M3
from rag_api.embedders import E5_VERSION as E5
from rag_api.embedders import HARRIER_VERSION as HARRIER
from rag_api.embedders import (
    LOCAL,
    MOCK_VERSION,
    PINNED_PROMPTS,
    PROMPTS,
    EmbedderError,
    cached_config,
    get,
)
from rag_api.embedders import QWEN3_VERSION as QWEN3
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
    calls: ClassVar[list] = []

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
    assert (model, kwargs["revision"], kwargs["model_kwargs"], kwargs["local_files_only"]) == ("Qwen/x", "abc", {"dtype": "float32", "weights_only": True}, True)
    assert offline == "1"
    with pytest.raises(EmbedderError):
        e.embed_query("q")  # a RuntimeError from torch at encode time
    with pytest.raises(EmbedderError):
        LocalEmbedder("boom@abc", None)  # and at load time


def test_e5_gets_its_model_card_query_prompt(fake_st):
    from rag_api.embedders.local import LocalEmbedder
    LocalEmbedder(E5, "query")
    LocalEmbedder(QWEN3, "query")
    (_, e5, _), (_, qwen, _) = fake_st.calls
    assert e5["prompts"]["query"].startswith("Instruct: ") and e5["prompts"]["query"].endswith("\nQuery: ")
    assert qwen["prompts"] is None  # Qwen keeps the prompt its own config ships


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


# P6 (Ivan, 2026-12-11): embed build refuses a chunk the model would cut, counted with the model's own tokenizer.

@pytest.fixture(scope="module")
def real_models():
    pytest.importorskip("sentence_transformers")
    from rag_api.embedders.local import LocalEmbedder
    try:
        return {"e5": LocalEmbedder(E5, "query"), "bge": LocalEmbedder(BGE_M3, None)}
    except EmbedderError:
        pytest.skip("weights not fetched: run `embed fetch` for the e5 and bge-m3 indexes")


def tokens(model, n: int) -> str:
    text = " ".join(["a"] * (n - 2))  # "a" is one token; the tokenizer adds <s> and </s>
    assert len(model.model.tokenizer(text)["input_ids"]) == n
    return text


def test_513_tokens_fails_e5_passes_bge_and_512_passes_both(real_models):
    e5, bge = real_models["e5"], real_models["bge"]
    t512, t513 = tokens(e5, 512), tokens(e5, 513)
    assert e5.over_limit([t512, t513]) == [(1, 513, 512)]
    assert bge.over_limit([t512, t513]) == []


def test_build_over_limit_exits_1_and_inserts_nothing(monkeypatch):
    import types
    inserted = []
    db = types.SimpleNamespace(set_status=lambda i, s: inserted.append(s), insert=lambda t, rows: inserted.extend(rows))
    monkeypatch.setattr(embed, "read_index", lambda db, i: {"id": i, "name": "e5@x", "status": "draft",
                                                           "embedding_version": "v", "storage_table": "emb_x"})
    monkeypatch.setattr(embed, "scope_versions", lambda db, v: None)
    monkeypatch.setattr(embed, "scope_chunks", lambda *a: [{"id": "c1", "text_for_embedding": "ok", "content_sha256": "00"},
                                                          {"id": "c2", "text_for_embedding": "long", "content_sha256": "00"}])
    monkeypatch.setattr(embed, "stored", lambda *a: set())
    monkeypatch.setattr(embed, "get", lambda v: types.SimpleNamespace(over_limit=lambda texts: [(1, 513, 512)]))
    with pytest.raises(embed.Exit) as caught:
        embed.cmd_build(types.SimpleNamespace(index="i", version=None), db)
    assert caught.value.code == 1 and "c2 (513 of 512 tokens)" in str(caught.value)
    assert inserted == []  # no vector and no draft -> building move


# Prefix audit (Ivan, 2026-12-11): the exact strings each model is fed, checked against the model cards at the pinned
# revisions. The unit test formats them from the pinned fixtures (PINNED_PROMPTS) with no network. The integration
# test checks that the fixtures match the cached configs, the same check `embed build` runs before it embeds.
TASK = "Given a web search query, retrieve relevant passages that answer the query"
CARD_QUERY_PREFIX = {
    BGE_M3: "",  # card: "no longer requires adding instructions to the queries"
    QWEN3: f"Instruct: {TASK}\nQuery:",  # card: f'Instruct: {task_description}\nQuery:{query}'
    ARCTIC: "query: ",  # card: query_prefix = 'query: '
    E5: f"Instruct: {TASK}\nQuery: ",  # card: ...\nQuery: {query}'
    HARRIER: f"Instruct: {TASK}\nQuery: ",  # card: f'Instruct: {task_description}\nQuery: {query}'
}


def test_pinned_fixtures_cover_every_local_model():
    assert set(PINNED_PROMPTS) == set(LOCAL) == set(CARD_QUERY_PREFIX)


@pytest.mark.parametrize("version", list(LOCAL))
def test_query_strings_formatted_from_the_pinned_fixtures_match_the_model_cards(version):
    name = LOCAL[version]  # sentence-transformers' rule: constructor `prompts=` keys override stored keys
    assert ({**(PINNED_PROMPTS[version] or {}), **PROMPTS.get(version, {})}[name] if name else "") == CARD_QUERY_PREFIX[version]


@pytest.mark.integration
@pytest.mark.parametrize("version", list(LOCAL))
def test_cached_configs_match_the_pinned_fixtures(version):
    try:
        config = cached_config(version)
    except OSError:
        pytest.fail(f"{version} is not in the local model cache: run `embed fetch` for its index")
    assert config.get("prompts") == PINNED_PROMPTS[version]
    assert config.get("default_prompt_name") is None  # documents: no prefix on any of them


def test_build_refuses_when_the_cached_prompt_config_differs(monkeypatch):
    import types
    monkeypatch.setattr(embed, "read_index", lambda db, i: {"id": i, "name": "q@x", "status": "draft",
                                                           "embedding_version": QWEN3, "storage_table": "emb_x"})
    monkeypatch.setattr(embed, "scope_versions", lambda db, v: None)
    monkeypatch.setattr(embed, "scope_chunks", lambda *a: [{"id": "c1", "text_for_embedding": "ok", "content_sha256": "00"}])
    monkeypatch.setattr(embed, "stored", lambda *a: set())
    monkeypatch.setattr(embed, "cached_config", lambda v: {"prompts": {"query": "changed"}})
    monkeypatch.setattr(embed, "get", lambda v: pytest.fail("loaded a model before the prompt check"))
    with pytest.raises(embed.Exit) as caught:
        embed.cmd_build(types.SimpleNamespace(index="i", version=None), types.SimpleNamespace())
    assert caught.value.code == 10 and "differs from the pinned fixture" in str(caught.value)


def test_bge_m3_refuses_production_and_any_load_refuses_the_weights_only_override(monkeypatch):
    from rag_api import settings
    from rag_api.embedders import BGE_M3_VERSION, QWEN3_VERSION
    from rag_api.embedders.local import LocalEmbedder
    monkeypatch.setattr(settings, "RAG_ENV", "staging")
    with pytest.raises(RuntimeError, match="evaluation environment"):
        LocalEmbedder(BGE_M3_VERSION, None)
    monkeypatch.setattr(settings, "RAG_ENV", "local")
    monkeypatch.setenv("TORCH_FORCE_NO_WEIGHTS_ONLY_LOAD", "1")
    with pytest.raises(RuntimeError, match="must be unset"):
        LocalEmbedder(QWEN3_VERSION, "query")
