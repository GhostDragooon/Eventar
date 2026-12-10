"""sentence-transformers loader for the pinned local models (plan R5.2). Offline only: weights come from `embed fetch`."""

import os

from rag_api.embedders import EmbedderError, checked

BATCH = 16


class LocalEmbedder:
    def __init__(self, embedding_version: str, query_prompt: str | None):
        model, revision = embedding_version.split("@", 1)
        self.query_prompt = query_prompt
        # local_files_only does not stop transformers asking the Hub for a safetensors conversion of a .bin model
        # (bge-m3); offline mode does. Read at import time, so it must be set before the first import.
        os.environ.setdefault("HF_HUB_OFFLINE", "1")
        try:
            import torch
            from sentence_transformers import SentenceTransformer
            # float32 pinned: transformers 5 otherwise takes the config's dtype (bfloat16 for Qwen3), so the
            # vectors would depend on a library default that embedding_version does not record.
            self.model = SentenceTransformer(model, revision=revision, device="cpu", local_files_only=True,
                                             model_kwargs={"dtype": torch.float32})
        except (ImportError, OSError, ValueError, RuntimeError):
            raise EmbedderError() from None

    def _encode(self, texts: list[str], prompt_name: str | None) -> list[list[float]]:
        try:
            out = self.model.encode(texts, prompt_name=prompt_name, batch_size=BATCH, normalize_embeddings=True,
                                    convert_to_numpy=True, show_progress_bar=False)
        except (OSError, ValueError, RuntimeError):
            raise EmbedderError() from None
        return checked(out.tolist())

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return self._encode(texts, None)

    def embed_query(self, text: str) -> list[float]:
        return self._encode([text], self.query_prompt)[0]
