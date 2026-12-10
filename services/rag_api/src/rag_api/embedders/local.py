"""sentence-transformers loader for the pinned local models (plan R5.2). Offline only: weights come from `embed fetch`."""

from rag_api.embedders import EmbedderError, checked

BATCH = 16


class LocalEmbedder:
    def __init__(self, embedding_version: str, query_prompt: str | None):
        model, revision = embedding_version.split("@", 1)
        self.query_prompt = query_prompt
        try:
            from sentence_transformers import SentenceTransformer
            self.model = SentenceTransformer(model, revision=revision, device="cpu", local_files_only=True)
        except (ImportError, OSError, ValueError):
            raise EmbedderError() from None

    def _encode(self, texts: list[str], prompt_name: str | None) -> list[list[float]]:
        try:
            out = self.model.encode(texts, prompt_name=prompt_name, batch_size=BATCH, normalize_embeddings=True,
                                    convert_to_numpy=True, show_progress_bar=False)
        except (OSError, ValueError):
            raise EmbedderError() from None
        return checked(out.tolist())

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return self._encode(texts, None)

    def embed_query(self, text: str) -> list[float]:
        return self._encode([text], self.query_prompt)[0]
