"""Embedder registry (card B9-S4-B, plan R5.2), keyed by `embedding_indexes.embedding_version`.

`sentence_transformers` is imported only inside the local loader, so importing this package stays cheap and works
without the `embed` dependency group."""

import functools
import threading
from typing import Protocol

DIMENSION = 1024
MOCK_VERSION = "mock/hash-1024@1"
BGE_M3_VERSION = "BAAI/bge-m3@5617a9f61b028005a4858fdac845db406aefb181"
QWEN3_VERSION = "Qwen/Qwen3-Embedding-0.6B@97b0c614be4d77ee51c0cef4e5f07c00f9eb65b3"
ARCTIC_VERSION = "Snowflake/snowflake-arctic-embed-l-v2.0@ac6544c8a46e00af67e330e85a9028c66b8cfd9a"
E5_VERSION = "intfloat/multilingual-e5-large-instruct@274baa43b0e13e37fafa6428dbc7938e62e5c439"
HARRIER_VERSION = "microsoft/harrier-oss-v1-0.6b@f9b9dc8d367d443f2479d27aa5d8d2850c0774ee"
# embedding_version -> query prompt_name (None: no prompt). Documents never get a prompt.
LOCAL = {BGE_M3_VERSION: None, QWEN3_VERSION: "query", ARCTIC_VERSION: "query", E5_VERSION: "query",
         HARRIER_VERSION: "web_search_query"}  # Harrier ships its prompts under task names
# Query prompts a model's own config does not ship. e5 documents its instruction only in the model card.
PROMPTS = {
    E5_VERSION: {"query": "Instruct: Given a web search query, retrieve relevant passages that answer the query\nQuery: "},
}

# The `prompts` of config_sentence_transformers.json at each pinned commit (None: the file sets none), and no
# default_prompt_name on any of them. Fixtures for the prompt check: `embed build` compares the cached file with
# these before it embeds anything, and the unit tests format the query strings from them with no network.
PINNED_PROMPTS = {
    BGE_M3_VERSION: None,
    QWEN3_VERSION: {"query": "Instruct: Given a web search query, retrieve relevant passages that answer the query\nQuery:", "document": ""},
    ARCTIC_VERSION: {"query": "query: "},
    E5_VERSION: None,
    HARRIER_VERSION: {"web_search_query": "Instruct: Given a web search query, retrieve relevant passages that answer the query\nQuery: ",
                      "sts_query": "Instruct: Retrieve semantically similar text\nQuery: ",
                      "bitext_query": "Instruct: Retrieve parallel sentences\nQuery: "},
}


def cached_config(embedding_version: str) -> dict:
    """config_sentence_transformers.json at the pinned commit, from the local cache only. Raises when it is absent."""
    import json

    from huggingface_hub import hf_hub_download
    model, revision = embedding_version.split("@", 1)
    with open(hf_hub_download(model, "config_sentence_transformers.json", revision=revision, local_files_only=True)) as f:
        return json.load(f)


class EmbedderError(Exception):
    def __init__(self):
        super().__init__("EMBEDDER_UNAVAILABLE")
        self.code = "EMBEDDER_UNAVAILABLE"


class Embedder(Protocol):
    def embed_documents(self, texts: list[str]) -> list[list[float]]: ...

    def embed_query(self, text: str) -> list[float]: ...

    def over_limit(self, texts: list[str]) -> list[tuple[int, int, int]]: ...


def checked(vectors: list[list[float]]) -> list[list[float]]:
    if any(len(v) != DIMENSION for v in vectors):
        raise EmbedderError()
    return vectors


_lock = threading.Lock()


def get(embedding_version: str) -> Embedder:
    """One instance per version per process. The lock stops two cold requests loading the same model twice."""
    with _lock:
        return _load(embedding_version)


@functools.cache
def _load(embedding_version: str) -> Embedder:
    if embedding_version == MOCK_VERSION:
        from rag_api.embedders.mock import MockEmbedder
        return MockEmbedder()
    if embedding_version in LOCAL:
        from rag_api.embedders.local import LocalEmbedder
        return LocalEmbedder(embedding_version, LOCAL[embedding_version])
    raise EmbedderError()
