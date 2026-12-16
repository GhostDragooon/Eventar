"""Local cross-encoder, fp32 on CPU, from the Hugging Face cache only (`HF_HUB_OFFLINE`); the pinned commit is part of the version string."""

import math

import torch
from transformers import AutoModelForSequenceClassification, AutoTokenizer

from rag_api.rerankers import RerankerError

MAX_LENGTH = 512
BATCH = 8


class LocalReranker:
    def __init__(self, version: str):
        model, revision = version.split("@", 1)
        try:
            self.tokenizer = AutoTokenizer.from_pretrained(model, revision=revision, local_files_only=True)
            self.model = AutoModelForSequenceClassification.from_pretrained(
                model, revision=revision, local_files_only=True, dtype=torch.float32).eval()
        except OSError:
            raise RerankerError from None
        # torch 2.15 on the dev Mac: F.linear on freshly mmapped weights returns NaN until they are cloned (MiniLM, measured 2026-12-17).
        for p in self.model.parameters():
            p.data = p.data.clone()
        if not math.isfinite(self.score("probe", ["probe"])[0]):
            raise RerankerError

    def score(self, query: str, texts: list[str]) -> list[float]:
        out: list[float] = []
        for i in range(0, len(texts), BATCH):
            batch = texts[i:i + BATCH]
            enc = self.tokenizer([query] * len(batch), batch, truncation=True, max_length=MAX_LENGTH, padding=True, return_tensors="pt")
            with torch.no_grad():
                out += self.model(**enc).logits[:, 0].tolist()
        return out
