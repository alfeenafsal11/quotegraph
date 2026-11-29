"""Dense embedding wrapper with BGE query instruction prefix support."""

from __future__ import annotations

from typing import Protocol


class EmbedderProtocol(Protocol):
    """Protocol for dense embedders (real SentenceTransformer or test fake)."""

    def encode_documents(self, texts: list[str]) -> list[list[float]]: ...
    def encode_queries(self, texts: list[str]) -> list[list[float]]: ...


class SentenceTransformerEmbedder:
    """Lazy-loaded SentenceTransformer embedder."""

    def __init__(
        self,
        model_name: str = "BAAI/bge-small-en-v1.5",
        query_instruction_prefix: str = "Represent this sentence for searching relevant passages: ",
    ) -> None:
        self.model_name = model_name
        self.query_instruction_prefix = query_instruction_prefix
        self._model = None

    def _get_model(self):
        if self._model is None:
            from sentence_transformers import SentenceTransformer

            self._model = SentenceTransformer(self.model_name)
        return self._model

    def encode_documents(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        model = self._get_model()
        vecs = model.encode(texts, normalize_embeddings=True, show_progress_bar=False)
        return [v.tolist() for v in vecs]

    def encode_queries(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        if "bge" in self.model_name.lower() and self.query_instruction_prefix:
            prefixed = [f"{self.query_instruction_prefix}{t}" for t in texts]
        else:
            prefixed = texts
        model = self._get_model()
        vecs = model.encode(prefixed, normalize_embeddings=True, show_progress_bar=False)
        return [v.tolist() for v in vecs]
