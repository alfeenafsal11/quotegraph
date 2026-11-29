"""Unit tests for P4 retrieval stack (BM25, dense, RRF, reranker, Retriever)."""

from __future__ import annotations

import hashlib
from pathlib import Path

from quotegraph.kg.builder import load_domain
from quotegraph.retrieval.fusion import reciprocal_rank_fusion
from quotegraph.retrieval.index import DomainIndex
from quotegraph.retrieval.retriever import Retriever

MINI_PATH = Path(__file__).parent / "fixtures" / "mini_domain.yaml"


class FakeEmbedder:
    """Deterministic character-trigram hash embedder for offline tests."""

    def _vec(self, text: str) -> list[float]:
        dim = 32
        vec = [0.0] * dim
        low = text.lower()
        for i in range(max(1, len(low) - 2)):
            tri = low[i : i + 3]
            h = int(hashlib.md5(tri.encode("utf-8")).hexdigest(), 16) % dim
            vec[h] += 1.0
        norm = sum(x * x for x in vec) ** 0.5 or 1.0
        return [x / norm for x in vec]

    def encode_documents(self, texts: list[str]) -> list[list[float]]:
        return [self._vec(t) for t in texts]

    def encode_queries(self, texts: list[str]) -> list[list[float]]:
        return [self._vec(t) for t in texts]


class FakeReranker:
    """Deterministic token-overlap reranker for offline tests."""

    def rerank(
        self, query: str, docs: list[tuple[str, str]], top_k: int
    ) -> list[tuple[str, float]]:
        q_toks = set(query.lower().split())
        scored = []
        for doc_id, text in docs:
            d_toks = set(text.lower().split())
            scored.append((doc_id, float(len(q_toks & d_toks))))
        scored.sort(key=lambda p: (-p[1], p[0]))
        return scored[:top_k]


def test_reciprocal_rank_fusion_deterministic() -> None:
    fused = reciprocal_rank_fusion([["A", "B"], ["B", "C"]], k=60)
    assert fused[0][0] == "B"
    assert fused[0][1] > fused[1][1]


def test_retriever_modes_r0_to_r4_on_mini_domain() -> None:
    spec = load_domain(MINI_PATH)
    idx = DomainIndex(spec, embedder=FakeEmbedder(), chroma_dir=None)
    ret = Retriever(idx, reranker=FakeReranker(), dense_top_k=5, bm25_top_k=5, rrf_top_k=5)

    for mode in ("R0", "R1", "R2", "R3", "R4"):
        cands = ret.search("Security Token hardware", k=3, mode=mode)  # type: ignore[arg-type]
        assert len(cands) == 3
        assert any(c.item_id == "X1" for c in cands)

    r4_cands = ret.search("Security Token hardware", k=3, mode="R4")
    assert r4_cands[0].item_id == "X1"

    clauses = ret.search_clauses("Net 30 days payment", k=1)
    assert clauses[0].item_id == "C1"
