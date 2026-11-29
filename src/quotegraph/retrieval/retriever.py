"""Retrieval facade supporting ablation modes R0-R4."""

from __future__ import annotations

from typing import Literal

from quotegraph.core.schema import Candidate
from quotegraph.retrieval.fusion import reciprocal_rank_fusion
from quotegraph.retrieval.index import DomainIndex, HybridCollection
from quotegraph.retrieval.reranker import RerankerProtocol

RetrievalMode = Literal["R0", "R1", "R2", "R3", "R4"]


class Retriever:
    """Unified retriever exposing search(query, k, mode) with per-stage scores."""

    def __init__(
        self,
        index: DomainIndex,
        reranker: RerankerProtocol | None = None,
        dense_top_k: int = 20,
        bm25_top_k: int = 20,
        rrf_k: int = 60,
        rrf_top_k: int = 15,
    ) -> None:
        self.index = index
        self.reranker = reranker
        self.dense_top_k = dense_top_k
        self.bm25_top_k = bm25_top_k
        self.rrf_k = rrf_k
        self.rrf_top_k = rrf_top_k

    def _search_collection(
        self,
        col: HybridCollection,
        query: str,
        k: int,
        mode: RetrievalMode,
    ) -> list[Candidate]:
        if mode == "R0":
            bm25_hits = col.search_bm25(query, k)
            return [
                Candidate(
                    item_id=doc_id,
                    text=col.doc_by_id[doc_id],
                    bm25_score=sc,
                    meta=col.meta_by_id.get(doc_id, {}),
                )
                for doc_id, sc in bm25_hits
            ]

        if mode in {"R1", "R2"}:
            dense_hits = col.search_dense(query, k)
            return [
                Candidate(
                    item_id=doc_id,
                    text=col.doc_by_id[doc_id],
                    dense_score=sc,
                    meta=col.meta_by_id.get(doc_id, {}),
                )
                for doc_id, sc in dense_hits
            ]

        bm25_hits = col.search_bm25(query, self.bm25_top_k)
        dense_hits = col.search_dense(query, self.dense_top_k)
        bm25_map = dict(bm25_hits)
        dense_map = dict(dense_hits)

        fused = reciprocal_rank_fusion(
            [[d for d, _ in bm25_hits], [d for d, _ in dense_hits]],
            k=self.rrf_k,
        )[: self.rrf_top_k]
        rrf_map = dict(fused)

        if mode == "R3" or self.reranker is None:
            return [
                Candidate(
                    item_id=doc_id,
                    text=col.doc_by_id[doc_id],
                    bm25_score=bm25_map.get(doc_id, 0.0),
                    dense_score=dense_map.get(doc_id, 0.0),
                    rrf_score=sc,
                    meta=col.meta_by_id.get(doc_id, {}),
                )
                for doc_id, sc in fused[:k]
            ]

        docs_to_rerank = [(doc_id, col.doc_by_id[doc_id]) for doc_id, _ in fused]
        reranked = self.reranker.rerank(query, docs_to_rerank, top_k=k)
        return [
            Candidate(
                item_id=doc_id,
                text=col.doc_by_id[doc_id],
                bm25_score=bm25_map.get(doc_id, 0.0),
                dense_score=dense_map.get(doc_id, 0.0),
                rrf_score=rrf_map.get(doc_id, 0.0),
                rerank_score=sc,
                meta=col.meta_by_id.get(doc_id, {}),
            )
            for doc_id, sc in reranked
        ]

    def search(
        self, query: str, k: int = 5, mode: RetrievalMode = "R4"
    ) -> list[Candidate]:
        """Search catalog items."""
        return self._search_collection(self.index.items, query, k, mode)

    def search_clauses(self, query: str, k: int = 5) -> list[Candidate]:
        """Search policy/terms clauses via hybrid RRF."""
        return self._search_collection(self.index.clauses, query, k, mode="R3")
