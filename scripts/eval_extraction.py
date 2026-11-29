"""E1: Requirement extraction evaluation script."""

from __future__ import annotations

import argparse
import json
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any

_SRC = Path(__file__).resolve().parents[1] / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from quotegraph.agents.extraction_agent import extract
from quotegraph.core.config import load_settings
from quotegraph.core.llm_client import DailyQuotaExhaustedError, LLMClient
from quotegraph.core.util import set_seed
from quotegraph.ingest.parser import parse, parse_text


def _mention_match(pred: str, gold: str) -> bool:
    p, g = pred.lower().strip(), gold.lower().strip()
    if not p or not g:
        return False
    if p in g or g in p:
        return True
    p_toks = set(p.split())
    g_toks = set(g.split())
    return len(p_toks & g_toks) / max(1, len(p_toks | g_toks)) >= 0.5


def evaluate_domain(
    domain: str,
    split: str,
    client: LLMClient,
    n_limit: int | None = None,
) -> dict[str, Any]:
    dom_dir = Path("data/synthetic") / domain
    records = [
        json.loads(line)
        for line in (dom_dir / "requests.jsonl").read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    few_shot = [
        {
            "split": r["split"],
            "text": r["text"],
            "output_json": json.dumps(
                {
                    "items": [
                        {"mention": g["mention"], "qty": g["qty"], "unit": None, "attributes": {}}
                        for g in r["gold"]["items"]
                    ],
                    "deadline_days": r["context"].get("deadline_days"),
                    "budget": r["context"].get("budget"),
                    "segment_guess": r["context"].get("segment"),
                    "special_terms": [],
                    "ambiguity_flags": [],
                    "clarifying_questions": [],
                }
            ),
        }
        for r in records
        if r["split"] == "stream_train" and r["text"] is not None
    ][:4]

    eval_rows = [r for r in records if r["split"] == split and r["text"] is not None]
    if n_limit is not None:
        eval_rows = eval_rows[:n_limit]

    tp = fp = fn = qty_exact = qty_total = dl_exact = dl_total = 0
    by_style: dict[str, dict[str, int]] = defaultdict(lambda: {"tp": 0, "fp": 0, "fn": 0})

    for rec in eval_rows:
        if rec["style"] == "pdf_table" and rec["pdf"]:
            parsed = parse(dom_dir / rec["pdf"])
        else:
            parsed = parse_text(rec["text"], source=rec["id"])

        needs = extract(parsed, client, few_shot_examples=few_shot)
        gold_items = rec["gold"]["items"]
        matched_gold: set[int] = set()
        style = rec["style"]

        for pred_it in needs.items:
            found_idx = next(
                (
                    gi
                    for gi, g in enumerate(gold_items)
                    if gi not in matched_gold and _mention_match(pred_it.mention, g["mention"])
                ),
                None,
            )
            if found_idx is not None:
                matched_gold.add(found_idx)
                tp += 1
                by_style[style]["tp"] += 1
                qty_total += 1
                if pred_it.qty == gold_items[found_idx]["qty"]:
                    qty_exact += 1
            else:
                fp += 1
                by_style[style]["fp"] += 1

        missed = len(gold_items) - len(matched_gold)
        fn += missed
        by_style[style]["fn"] += missed

        dl_total += 1
        if needs.deadline_days == rec["context"].get("deadline_days"):
            dl_exact += 1

    prec = tp / max(1, tp + fp)
    rec_score = tp / max(1, tp + fn)
    f1 = 2 * prec * rec_score / max(1e-9, prec + rec_score)

    return {
        "domain": domain,
        "split": split,
        "n": len(eval_rows),
        "item_precision": round(prec, 4),
        "item_recall": round(rec_score, 4),
        "item_f1": round(f1, 4),
        "qty_exact_match": round(qty_exact / max(1, qty_total), 4),
        "deadline_em": round(dl_exact / max(1, dl_total), 4),
        "by_style": dict(by_style),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="E1: Evaluate requirement extraction.")
    parser.add_argument("--domain", default="all")
    parser.add_argument("--split", default="test")
    parser.add_argument("--n", type=int, default=None)
    args = parser.parse_args()

    settings = load_settings()
    set_seed(settings.seed)
    client = LLMClient(settings)
    domains = ["it_agency", "machinery", "events"] if args.domain == "all" else [args.domain]
    out_dir = Path("reports/results")
    out_dir.mkdir(parents=True, exist_ok=True)

    try:
        for d in domains:
            res = evaluate_domain(d, args.split, client, args.n)
            out_path = out_dir / f"E1_{d}_{args.split}.json"
            out_path.write_text(json.dumps(res, indent=2), encoding="utf-8")
            print(f"[E1] {d}: F1={res['item_f1']} qty_em={res['qty_exact_match']} -> {out_path}")
    except DailyQuotaExhaustedError as exc:
        print(f"[EXIT 75] {exc}")
        return 75
    finally:
        client.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
