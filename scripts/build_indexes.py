"""Build persistent ChromaDB + BM25 indexes for synthetic domains."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

_SRC = Path(__file__).resolve().parents[1] / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from quotegraph.core.config import load_settings
from quotegraph.kg.builder import load_domain
from quotegraph.retrieval.embedder import SentenceTransformerEmbedder
from quotegraph.retrieval.index import DomainIndex


def main() -> int:
    parser = argparse.ArgumentParser(description="Build Chroma + BM25 domain indexes.")
    parser.add_argument("--domain", default="all")
    args = parser.parse_args()

    settings = load_settings(env_path=None)
    embedder = SentenceTransformerEmbedder(
        model_name=settings.retrieval.embedding_model,
        query_instruction_prefix=settings.retrieval.query_instruction_prefix,
    )
    domains = ["it_agency", "machinery", "events"] if args.domain == "all" else [args.domain]
    for d in domains:
        spec = load_domain(Path("data/synthetic") / d)
        idx = DomainIndex(spec, embedder=embedder, chroma_dir=settings.memory.chroma_dir)
        print(f"Built index for {d}: {len(idx.items.ids)} items, {len(idx.clauses.ids)} clauses")
    return 0


if __name__ == "__main__":
    sys.exit(main())
