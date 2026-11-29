"""E2: Retrieval ablation evaluation (R0 BM25, R1 MiniLM, R2 bge-small, R3 RRF, R4 RRF+rerank)."""

from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path
from typing import Any

_SRC = Path(__file__).resolve().parents[1] / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from quotegraph.core.config import load_settings
from quotegraph.kg.builder import load_domain
from quotegraph.retrieval.embedder import SentenceTransformerEmbedder
from quotegraph.retrieval.index import DomainIndex
from quotegraph.retrieval.reranker import CrossEncoderReranker
from quotegraph.retrieval.retriever import RetrievalMode, Retriever


def _ndcg_at_k(ranked_ids: list[str], gold_id: str, k: int = 10) -> float:
    for idx, doc_id in enumerate(ranked_ids[:k], start=1):
        if doc_id == gold_id:
            return 1.0 / math.log2(idx + 1)
    return 0.0


def evaluate_domain(
    domain: str,
    split: str,
    n_limit: int | None = None,
) -> dict[str, Any]:
    settings = load_settings(env_path=None)
    dom_dir = Path("data/synthetic") / domain
    spec = load_domain(dom_dir)
    items_by_id = {it.id: it for it in spec.items}

    records = [
        json.loads(line)
        for line in (dom_dir / "requests.jsonl").read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    eval_rows = [r for r in records if r["split"] == split and r["text"] is not None]
    if n_limit is not None:
        eval_rows = eval_rows[:n_limit]

    emb_minilm = SentenceTransformerEmbedder("sentence-transformers/all-MiniLM-L6-v2", "")
    emb_bge = SentenceTransformerEmbedder(
        settings.retrieval.embedding_model,
        settings.retrieval.query_instruction_prefix,
    )
    reranker = CrossEncoderReranker(settings.retrieval.reranker_model)

    idx_minilm = DomainIndex(spec, emb_minilm, chroma_dir=None, collection_suffix="_minilm")
    idx_bge = DomainIndex(spec, emb_bge, chroma_dir=settings.memory.chroma_dir)

    arms: dict[RetrievalMode, Retriever] = {
        "R0": Retriever(idx_bge),
        "R1": Retriever(idx_minilm),
        "R2": Retriever(idx_bge),
        "R3": Retriever(idx_bge),
        "R4": Retriever(idx_bge, reranker=reranker),
    }

    results: dict[str, Any] = {}
    for arm, ret in arms.items():
        r_at = {1: 0, 3: 0, 5: 0, 10: 0}
        mrr_sum = 0.0
        ndcg_sum = 0.0
        hard_neg_conf = 0
        queries_n = 0

        for rec in eval_rows:
            for g in rec["gold"]["items"]:
                queries_n += 1
                gold_id = g["item_id"]
                query = g["mention"] or items_by_id[gold_id].name
                cands = ret.search(query, k=10, mode=arm)
                ranked_ids = [c.item_id for c in cands]

                for k in (1, 3, 5, 10):
                    if gold_id in ranked_ids[:k]:
                        r_at[k] += 1
                if gold_id in ranked_ids:
                    rank = ranked_ids.index(gold_id) + 1
                    mrr_sum += 1.0 / rank
                    gold_cat = items_by_id[gold_id].category
                    if rank > 1 and items_by_id[ranked_ids[0]].category == gold_cat:
                        hard_neg_conf += 1
                ndcg_sum += _ndcg_at_k(ranked_ids, gold_id, k=10)

        denom = max(1, queries_n)
        results[arm] = {
            "queries": queries_n,
            "recall@1": round(r_at[1] / denom, 4),
            "recall@3": round(r_at[3] / denom, 4),
            "recall@5": round(r_at[5] / denom, 4),
            "recall@10": round(r_at[10] / denom, 4),
            "mrr": round(mrr_sum / denom, 4),
            "ndcg@10": round(ndcg_sum / denom, 4),
            "hard_neg_confusion": round(hard_neg_conf / denom, 4),
        }

    return {"domain": domain, "split": split, "arms": results}


def main() -> int:
    parser = argparse.ArgumentParser(description="E2: Retrieval ablation R0-R4.")
    parser.add_argument("--domain", default="all")
    parser.add_argument("--split", default="dev")
    parser.add_argument("--n", type=int, default=None)
    args = parser.parse_args()

    domains = ["it_agency", "machinery", "events"] if args.domain == "all" else [args.domain]
    out_dir = Path("reports/results")
    out_dir.mkdir(parents=True, exist_ok=True)
    tbl_dir = Path("reports/tables")
    tbl_dir.mkdir(parents=True, exist_ok=True)

    md_lines = [
        f"# E2 Retrieval Ablation ({args.split})",
        "",
        "| Domain | Arm | R@1 | R@3 | R@5 | R@10 | MRR | nDCG@10 | Hard-Neg Conf |",
        "|---|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for d in domains:
        req_path = Path("data/synthetic") / d / "requests.jsonl"
        if not req_path.exists():
            print(f"SKIP {d}: {req_path} missing (run P2 generation first)")
            continue
        res = evaluate_domain(d, args.split, args.n)
        (out_dir / f"E2_{d}_{args.split}.json").write_text(
            json.dumps(res, indent=2), encoding="utf-8"
        )
        for arm, m in res["arms"].items():
            md_lines.append(
                f"| `{d}` | {arm} | {m['recall@1']:.3f} | {m['recall@3']:.3f} | "
                f"{m['recall@5']:.3f} | {m['recall@10']:.3f} | {m['mrr']:.3f} | "
                f"{m['ndcg@10']:.3f} | {m['hard_neg_confusion']:.3f} |"
            )

    (tbl_dir / "E2_retrieval.md").write_text("\n".join(md_lines) + "\n", encoding="utf-8")
    print(f"Wrote {tbl_dir / 'E2_retrieval.md'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
