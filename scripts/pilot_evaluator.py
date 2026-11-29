"""D-015: Automated 10-request capability pilot for the evaluation provider before E1."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

_SRC = Path(__file__).resolve().parents[1] / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from quotegraph.agents.extraction_agent import extract
from quotegraph.agents.selector_agent import select_items
from quotegraph.core.config import load_settings
from quotegraph.core.llm_client import LLMClient, LLMResponseError
from quotegraph.core.util import set_seed
from quotegraph.ingest.parser import parse, parse_text
from quotegraph.kg.builder import load_domain
from quotegraph.retrieval.index import DomainIndex
from quotegraph.retrieval.retriever import Retriever
from quotegraph.retrieval.embedder import SentenceTransformerEmbedder
from quotegraph.retrieval.reranker import CrossEncoderReranker


def _mention_match(pred: str, gold: str) -> bool:
    p, g = pred.lower().strip(), gold.lower().strip()
    if not p or not g:
        return False
    return p in g or g in p or len(set(p.split()) & set(g.split())) >= max(1, len(g.split()) // 2)


def main() -> int:
    parser = argparse.ArgumentParser(description="D-015 Evaluator capability pilot (--n 10).")
    parser.add_argument("--domain", default="it_agency")
    parser.add_argument("--n", type=int, default=10)
    args = parser.parse_args()

    dom_dir = Path("data/synthetic") / args.domain
    req_path = dom_dir / "requests.jsonl"
    if not req_path.exists():
        print(f"REFUSED: {req_path} does not exist yet. Generate {args.domain} first.")
        return 2

    records = [
        json.loads(line)
        for line in req_path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    dev_rows = [r for r in records if r["split"] == "dev" and r["text"] is not None][: args.n]
    if not dev_rows:
        print(f"REFUSED: {args.domain} has 0 rendered dev rows in {req_path}.")
        return 2

    settings = load_settings()
    set_seed(settings.seed)
    client = LLMClient(settings)
    spec = load_domain(dom_dir)
    embedder = SentenceTransformerEmbedder(
        settings.retrieval.embedding_model,
        settings.retrieval.query_instruction_prefix,
    )
    reranker = CrossEncoderReranker(settings.retrieval.reranker_model)
    idx = DomainIndex(spec, embedder, chroma_dir=settings.memory.chroma_dir)
    retriever = Retriever(idx, reranker=reranker)

    schema_valid = 0
    total_calls = 0
    tp = fp = fn = 0
    sel_hits = sel_total = 0

    try:
        for rec in dev_rows:
            parsed = (
                parse(dom_dir / rec["pdf"])
                if rec["style"] == "pdf_table" and rec["pdf"]
                else parse_text(rec["text"], source=rec["id"])
            )
            total_calls += 1
            try:
                needs = extract(parsed, client)
                schema_valid += 1
            except LLMResponseError:
                fn += len(rec["gold"]["items"])
                continue

            gold_items = rec["gold"]["items"]
            matched: set[int] = set()
            for pred in needs.items:
                found = next(
                    (i for i, g in enumerate(gold_items) if i not in matched and _mention_match(pred.mention, g["mention"])),
                    None,
                )
                if found is not None:
                    matched.add(found)
                    tp += 1
                else:
                    fp += 1
            fn += len(gold_items) - len(matched)

            cands_per_need = [retriever.search(n.mention, k=5, mode="R4") for n in needs.items]
            total_calls += 1
            try:
                selected, _ = select_items(needs, cands_per_need, client)
                schema_valid += 1
            except LLMResponseError:
                sel_total += len(gold_items)
                continue

            gold_ids = {g["item_id"] for g in gold_items}
            sel_total += len(gold_ids)
            sel_hits += len(gold_ids & set(selected))
    finally:
        client.close()

    prec = tp / max(1, tp + fp)
    rec_s = tp / max(1, tp + fn)
    f1 = 2 * prec * rec_s / max(1e-9, prec + rec_s)
    schema_rate = schema_valid / max(1, total_calls)
    repairs_per_call = client.counters.repair_retries / max(1, client.counters.live_calls)
    sel_rate = sel_hits / max(1, sel_total)

    md = "\n".join(
        [
            f"# Evaluator Capability Pilot (`{args.domain}` dev, n={len(dev_rows)})",
            "",
            f"- **Provider:** `{settings.env.llm_provider}`",
            f"- **Model:** `{settings.env.llm_model}`",
            f"- **Schema-valid rate:** `{schema_rate:.3f}` ({schema_valid}/{total_calls})",
            f"- **Repair retries per call:** `{repairs_per_call:.3f}`",
            f"- **Item-mention F1:** `{f1:.3f}` (P={prec:.3f}, R={rec_s:.3f})",
            f"- **Selection match rate:** `{sel_rate:.3f}` ({sel_hits}/{sel_total})",
            f"- **Counters:** `{client.counters.model_dump()}`",
        ]
    )
    out = Path("reports/pilot_evaluator.md")
    out.write_text(md + "\n", encoding="utf-8")
    print(f"Wrote {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
