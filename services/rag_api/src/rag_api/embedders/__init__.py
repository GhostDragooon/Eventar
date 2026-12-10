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
# embedding_version -> query prompt_name (None: no prompt). Documents never get a prompt.
LOCAL = {BGE_M3_VERSION: None, QWEN3_VERSION: "query"}


class EmbedderError(Exception):
    def __init__(self):
        super().__init__("EMBEDDER_UNAVAILABLE")
        self.code = "EMBEDDER_UNAVAILABLE"


class Embedder(Protocol):
    def embed_documents(self, texts: list[str]) -> list[list[float]]: ...

    def embed_query(self, text: str) -> list[float]: ...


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
