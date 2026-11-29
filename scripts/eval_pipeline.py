"""E3 & E4: End-to-end pipeline ablation (A0-A4) and writer faithfulness evaluation."""

from __future__ import annotations

import argparse
import json
import sys
from decimal import Decimal
from pathlib import Path
from typing import Any

_SRC = Path(__file__).resolve().parents[1] / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from quotegraph.core.config import load_settings
from quotegraph.core.llm_client import DailyQuotaExhaustedError, LLMClient
from quotegraph.core.schema import OrderContext
from quotegraph.core.util import set_seed
from quotegraph.ingest.parser import parse, parse_text
from quotegraph.kg.builder import build_graph, load_domain
from quotegraph.pipeline import ArmType, SeedMode, run_pipeline
from quotegraph.retrieval.embedder import SentenceTransformerEmbedder
from quotegraph.retrieval.index import DomainIndex
from quotegraph.retrieval.reranker import CrossEncoderReranker
from quotegraph.retrieval.retriever import Retriever


def evaluate_e3(
    domain: str,
    split: str,
    seed_mode: SeedMode,
    arms: list[ArmType],
    client: LLMClient,
    n_limit: int | None = None,
) -> dict[str, Any]:
    settings = load_settings(env_path=None)
    dom_dir = Path("data/synthetic") / domain
    spec = load_domain(dom_dir)
    graph = build_graph(spec)

    embedder = SentenceTransformerEmbedder(
        settings.retrieval.embedding_model,
        settings.retrieval.query_instruction_prefix,
    )
    reranker = CrossEncoderReranker(settings.retrieval.reranker_model)
    idx = DomainIndex(spec, embedder, chroma_dir=settings.memory.chroma_dir)
    retriever = Retriever(idx, reranker=reranker)

    records = [
        json.loads(line)
        for line in (dom_dir / "requests.jsonl").read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    eval_rows = [r for r in records if r["split"] == split and r["text"] is not None]
    if n_limit is not None:
        eval_rows = eval_rows[:n_limit]

    arm_metrics: dict[str, Any] = {}
    for arm in arms:
        if seed_mode == "gold" and arm == "A0":
            continue
        dep_tp = dep_fn = total_em = n_eval = 0
        silent_excl = 0
        abs_pct_err_sum = 0.0

        for rec in eval_rows:
            n_eval += 1
            parsed = (
                parse(dom_dir / rec["pdf"])
                if rec["style"] == "pdf_table" and rec["pdf"]
                else parse_text(rec["text"], source=rec["id"])
            )
            ctx = OrderContext.model_validate(rec["context"])
            gold_sel = {g["item_id"]: g["qty"] for g in rec["gold"]["items"]}
            res = run_pipeline(
                parsed=parsed,
                spec=spec,
                graph=graph,
                retriever=retriever,
                client=client,
                order_ctx=ctx,
                arm=arm,
                seed_mode=seed_mode,
                gold_items=gold_sel if seed_mode == "gold" else None,
                run_writer=False,
            )

            gold_closure = {c["item_id"] for c in rec["gold"]["closure"]}
            pred_final = set(res.quote.lines[i].item_id for i in range(len(res.quote.lines))) if res.quote else set()
            dep_tp += len(gold_closure & pred_final)
            dep_fn += len(gold_closure - pred_final)

            if rec["gold"]["has_exclusion_trap"] and res.status != "needs_review":
                silent_excl += 1

            gold_tot = Decimal(rec["gold"]["quote"]["total"])
            pred_tot = res.quote.total if res.quote else Decimal("0.00")
            if abs(pred_tot - gold_tot) <= Decimal("0.01"):
                total_em += 1
            if gold_tot > 0:
                abs_pct_err_sum += float(abs(pred_tot - gold_tot) / gold_tot)

        arm_metrics[arm] = {
            "n": n_eval,
            "dep_recall": round(dep_tp / max(1, dep_tp + dep_fn), 4),
            "silent_excl_violations": silent_excl,
            "total_em": round(total_em / max(1, n_eval), 4),
            "mape": round(abs_pct_err_sum / max(1, n_eval), 4),
        }

    return {"domain": domain, "split": split, "seed_mode": seed_mode, "arms": arm_metrics}


def main() -> int:
    parser = argparse.ArgumentParser(description="E3/E4: Pipeline & faithfulness eval.")
    parser.add_argument("--domain", default="all")
    parser.add_argument("--split", default="test")
    parser.add_argument("--seed-mode", default="gold", choices=["gold", "e2e", "both"])
    parser.add_argument("--n", type=int, default=None)
    parser.add_argument("--faithfulness-only", action="store_true")
    args = parser.parse_args()

    settings = load_settings()
    set_seed(settings.seed)
    client = LLMClient(settings)
    domains = ["it_agency", "machinery", "events"] if args.domain == "all" else [args.domain]
    out_dir = Path("reports/results")
    out_dir.mkdir(parents=True, exist_ok=True)

    modes: list[SeedMode] = ["gold", "e2e"] if args.seed_mode == "both" else [args.seed_mode]  # type: ignore[list-item]
    arms: list[ArmType] = ["A0", "A1", "A2", "A3", "A4"]

    try:
        for d in domains:
            for m in modes:
                res = evaluate_e3(d, args.split, m, arms, client, args.n)
                out_path = out_dir / f"E3_{d}_{m}_{args.split}.json"
                out_path.write_text(json.dumps(res, indent=2), encoding="utf-8")
                print(f"[E3] {d} ({m}): {res['arms']} -> {out_path}")
    except DailyQuotaExhaustedError as exc:
        print(f"[EXIT 75] {exc}")
        return 75
    finally:
        client.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
