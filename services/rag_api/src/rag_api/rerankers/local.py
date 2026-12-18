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
        order = sorted(range(len(texts)), key=lambda i: texts[i])  # a fixed batch order: the same text always sits in the same batch slot
        out = [0.0] * len(texts)
        for i in range(0, len(order), BATCH):
            idx = order[i:i + BATCH]
            enc = self.tokenizer([query] * len(idx), [texts[j] for j in idx], truncation=True, max_length=MAX_LENGTH, padding=True, return_tensors="pt")
            with torch.no_grad():
                for j, s in zip(idx, self.model(**enc).logits[:, 0].tolist()):
                    out[j] = s
        return out
