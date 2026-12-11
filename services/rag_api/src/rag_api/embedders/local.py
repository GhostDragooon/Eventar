"""sentence-transformers loader for the pinned local models (plan R5.2). Offline only: weights come from `embed fetch`."""

import os

from rag_api import settings
from rag_api.embedders import BGE_M3_VERSION, PROMPTS, EmbedderError, checked

BATCH = 16


class LocalEmbedder:
    def __init__(self, embedding_version: str, query_prompt: str | None):
        model, revision = embedding_version.split("@", 1)
        self.query_prompt = query_prompt
        # Ivan 2026-12-11: bge-m3 ships pickle weights only (pytorch_model.bin), so it loads only in the evaluation
        # environment, never with RAG_ENV=production; and no load may run with the torch override that turns
        # weights_only off. A RuntimeError on purpose: the API answers 500 and the CLI exits 9, so a misconfigured
        # host fails loudly rather than as "embedder unavailable".
        if embedding_version == BGE_M3_VERSION and settings.RAG_ENV != "local":
            raise RuntimeError("bge-m3 has pickle weights only: it loads in the evaluation environment, not production")
        if "TORCH_FORCE_NO_WEIGHTS_ONLY_LOAD" in os.environ:
            raise RuntimeError("TORCH_FORCE_NO_WEIGHTS_ONLY_LOAD must be unset: weights load with weights_only=True")
        # local_files_only does not stop transformers asking the Hub for a safetensors conversion of a .bin model
        # (bge-m3); offline mode does. Read at import time, so it must be set before the first import.
        os.environ.setdefault("HF_HUB_OFFLINE", "1")
        try:
            import torch
            from sentence_transformers import SentenceTransformer
            # float32 pinned: transformers 5 otherwise takes the config's dtype (bfloat16 for Qwen3), so the
            # vectors would depend on a library default that embedding_version does not record.
            self.model = SentenceTransformer(model, revision=revision, device="cpu", local_files_only=True,
                                             prompts=PROMPTS.get(embedding_version),
                                             model_kwargs={"dtype": torch.float32, "weights_only": True})
        except (ImportError, OSError, ValueError, RuntimeError):
            raise EmbedderError() from None

    def _encode(self, texts: list[str], prompt_name: str | None) -> list[list[float]]:
        try:
            out = self.model.encode(texts, prompt_name=prompt_name, batch_size=BATCH, normalize_embeddings=True,
                                    convert_to_numpy=True, show_progress_bar=False)
        except (OSError, ValueError, RuntimeError):
            raise EmbedderError() from None
        return checked(out.tolist())

    def over_limit(self, texts: list[str]) -> list[tuple[int, int, int]]:
        """(position, tokens, limit) of each document the model would cut silently: counted with the model's own tokenizer,
        special tokens and any default prompt included, against its max_seq_length."""
        m = self.model
        if not m.max_seq_length or m.max_seq_length > 10**6:  # no tokenizer, or a tokenizer with no real limit set
            raise EmbedderError()
        counts = [len(ids) for ids in m.tokenizer(texts)["input_ids"]]  # no default prompt: build checks PINNED_PROMPTS
        return [(i, n, m.max_seq_length) for i, n in enumerate(counts) if n > m.max_seq_length]

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return self._encode(texts, None)

    def embed_query(self, text: str) -> list[float]:
        return self._encode([text], self.query_prompt)[0]
