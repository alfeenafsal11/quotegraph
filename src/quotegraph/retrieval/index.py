"""ChromaDB + BM25 index builders over identical item and clause documents."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from rank_bm25 import BM25Okapi

from quotegraph.core.schema import Clause, DomainSpec, Item
from quotegraph.retrieval.embedder import EmbedderProtocol

_TOKEN_RE = re.compile(r"[a-z0-9]+")


def tokenize(text: str) -> list[str]:
    """Lowercase alphanumeric tokenizer for BM25."""
    return _TOKEN_RE.findall(text.lower())


def format_item_doc(item: Item) -> str:
    """Format item document: name. description. Category. Tags. Aliases."""
    tags_str = ", ".join(item.tags)
    aliases_str = ", ".join(item.aliases)
    return (
        f"{item.name}. {item.description} Category: {item.category}. "
        f"Tags: {tags_str}. Aliases: {aliases_str}."
    )


def format_clause_doc(clause: Clause) -> str:
    """Format clause document for retrieval."""
    return f"{clause.title}. Category: {clause.category}. {clause.text}"


class HybridCollection:
    """BM25 + Chroma dense index over identical documents."""

    def __init__(
        self,
        name: str,
        ids: list[str],
        docs: list[str],
        metas: list[dict[str, Any]],
        embedder: EmbedderProtocol,
        chroma_dir: Path | None = None,
    ) -> None:
        self.name = name
        self.ids = ids
        self.docs = docs
        self.doc_by_id = dict(zip(ids, docs))
        self.meta_by_id = dict(zip(ids, metas))
        self.embedder = embedder

        tokenized = [tokenize(d) for d in docs]
        self.bm25 = BM25Okapi(tokenized) if tokenized else None

        import chromadb

        if chroma_dir is not None:
            chroma_dir.mkdir(parents=True, exist_ok=True)
            client = chromadb.PersistentClient(path=str(chroma_dir))
        else:
            client = chromadb.EphemeralClient()

        # Recreate collection cleanly if already populated with stale count
        try:
            existing = client.get_collection(name=name)
            if existing.count() == len(ids):
                self.collection = existing
                return
            client.delete_collection(name=name)
        except Exception:
            pass

        self.collection = client.create_collection(
            name=name,
            metadata={"hnsw:space": "cosine"},
        )
        if ids:
            embeddings = embedder.encode_documents(docs)
            self.collection.add(
                ids=ids,
                documents=docs,
                embeddings=embeddings,
                metadatas=metas,
            )

    def search_bm25(self, query: str, top_k: int) -> list[tuple[str, float]]:
        if self.bm25 is None or not self.ids:
            return []
        scores = self.bm25.get_scores(tokenize(query))
        paired = [(doc_id, float(sc)) for doc_id, sc in zip(self.ids, scores)]
        paired.sort(key=lambda p: (-p[1], p[0]))
        return paired[:top_k]

    def search_dense(self, query: str, top_k: int) -> list[tuple[str, float]]:
        if not self.ids:
            return []
        q_emb = self.embedder.encode_queries([query])[0]
        res = self.collection.query(
            query_embeddings=[q_emb],
            n_results=min(top_k, len(self.ids)),
            include=["distances"],
        )
        res_ids = res["ids"][0]
        dists = res["distances"][0]
        # Convert cosine distance to similarity (1 - dist)
        return [(doc_id, float(1.0 - dist)) for doc_id, dist in zip(res_ids, dists)]


class DomainIndex:
    """Items and Clauses hybrid indexes for a single domain."""

    def __init__(
        self,
        spec: DomainSpec,
        embedder: EmbedderProtocol,
        chroma_dir: Path | None = None,
        collection_suffix: str = "",
    ) -> None:
        self.domain = spec.domain
        item_ids = [it.id for it in spec.items]
        item_docs = [format_item_doc(it) for it in spec.items]
        item_metas = [
            {"category": it.category, "unit": it.unit, "tax_class": it.tax_class}
            for it in spec.items
        ]
        self.items = HybridCollection(
            name=f"items_{spec.domain}{collection_suffix}",
            ids=item_ids,
            docs=item_docs,
            metas=item_metas,
            embedder=embedder,
            chroma_dir=chroma_dir,
        )

        clause_ids = [cl.id for cl in spec.clauses]
        clause_docs = [format_clause_doc(cl) for cl in spec.clauses]
        clause_metas = [{"category": cl.category, "title": cl.title} for cl in spec.clauses]
        self.clauses = HybridCollection(
            name=f"clauses_{spec.domain}{collection_suffix}",
            ids=clause_ids,
            docs=clause_docs,
            metas=clause_metas,
            embedder=embedder,
            chroma_dir=chroma_dir,
        )
