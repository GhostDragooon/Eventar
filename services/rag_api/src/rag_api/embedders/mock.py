"""Deterministic hashed bag of words (plan R5.2). Tests only: never assigned to global_authority."""

import hashlib
import math
import re

from rag_api.embedders import DIMENSION, checked

TOKEN = re.compile(r"[a-z0-9]+|[一-鿿]")


def vector(text: str) -> list[float]:
    v = [0.0] * DIMENSION
    for token in TOKEN.findall(text.lower()):
        h = hashlib.sha256(token.encode()).digest()
        v[int.from_bytes(h[:4], "big") % DIMENSION] += 1.0 if h[4] % 2 == 0 else -1.0
    norm = math.sqrt(sum(x * x for x in v))
    return [x / norm for x in v] if norm else v  # no tokens: the zero vector, unnormalised


class MockEmbedder:
    def over_limit(self, texts: list[str]) -> list[tuple[int, int, int]]:
        return []  # no input limit

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return checked([vector(t) for t in texts])

    def embed_query(self, text: str) -> list[float]:
        return checked([vector(text)])[0]
