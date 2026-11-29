"""Cross-encoder reranker wrapper."""

from __future__ import annotations

from typing import Protocol


class RerankerProtocol(Protocol):
    """Protocol for cross-encoder rerankers."""

    def rerank(
        self, query: str, docs: list[tuple[str, str]], top_k: int
    ) -> list[tuple[str, float]]: ...


class CrossEncoderReranker:
    """Lazy-loaded SentenceTransformers CrossEncoder reranker."""

    def __init__(self, model_name: str = "BAAI/bge-reranker-base") -> None:
        self.model_name = model_name
        self._model = None

    def _get_model(self):
        if self._model is None:
            from sentence_transformers import CrossEncoder

            self._model = CrossEncoder(self.model_name)
        return self._model

    def rerank(
        self, query: str, docs: list[tuple[str, str]], top_k: int
    ) -> list[tuple[str, float]]:
        if not docs:
            return []
        model = self._get_model()
        pairs = [[query, text] for _, text in docs]
        scores = model.predict(pairs, show_progress_bar=False)
        scored = [
            (doc_id, float(sc)) for (doc_id, _), sc in zip(docs, scores)
        ]
        scored.sort(key=lambda pair: (-pair[1], pair[0]))
        return scored[:top_k]
