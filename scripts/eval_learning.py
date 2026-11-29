"""E5: Learning loop evaluation (L0-L3) in gold-needs mode."""

from __future__ import annotations

import argparse
import json
import random
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

_SRC = Path(__file__).resolve().parents[1] / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from quotegraph.agents.adjuster_agent import propose_adjustments, validate_and_apply_adjustments
from quotegraph.agents.reflection_agent import reflect
from quotegraph.core.config import load_settings
from quotegraph.core.llm_client import DailyQuotaExhaustedError, LLMClient
from quotegraph.core.schema import Episode, ExtractedItem, Needs, OrderContext
from quotegraph.core.util import set_seed
from quotegraph.kg.builder import build_graph, load_domain
from quotegraph.kg.resolver import resolve
from quotegraph.memory.episodes import EpisodeStore, compute_context_tags, compute_edit_ops
from quotegraph.memory.lessons import LessonStore
from quotegraph.pricing.engine import price
from quotegraph.retrieval.embedder import SentenceTransformerEmbedder
from quotegraph.simulation.sim_buyer import SimulatedBuyer
from quotegraph.simulation.sim_human import SimulatedHuman


def evaluate_domain(
    domain: str,
    client: LLMClient,
    seed: int = 42,
    n_limit: int | None = None,
) -> dict[str, Any]:
    settings = load_settings(env_path=None)
    dom_dir = Path("data/synthetic") / domain
    spec = load_domain(dom_dir)
    graph = build_graph(spec)
    catalog_ids = {it.id for it in spec.items}

    records = [
        json.loads(line)
        for line in (dom_dir / "requests.jsonl").read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    train_rows = [r for r in records if r["split"] == "stream_train"]
    test_rows = [r for r in records if r["split"] == "test"]
    if n_limit is not None:
        train_rows = train_rows[:n_limit]
        test_rows = test_rows[:n_limit]

    embedder = SentenceTransformerEmbedder(
        settings.retrieval.embedding_model,
        settings.retrieval.query_instruction_prefix,
    )
    sim_human = SimulatedHuman(domain, seed=seed)
    sim_buyer = SimulatedBuyer(domain, seed=seed)

    results: dict[str, Any] = {}
    for arm in ("L0", "L2"):
        lesson_store = LessonStore(embedder=embedder)
        ep_store = EpisodeStore(Path(f"data/stores/episodes_{domain}_{arm}.sqlite"))
        rng = random.Random(seed)
        stream = list(train_rows)
        rng.shuffle(stream)

        train_edits: list[int] = []
        blocked_count = 0

        for idx, rec in enumerate(stream, start=1):
            ctx = OrderContext.model_validate(rec["context"])
            sel = {g["item_id"]: g["qty"] for g in rec["gold"]["items"]}
            needs = Needs(
                items=[ExtractedItem(mention=it_id, qty=q) for it_id, q in sel.items()],
                deadline_days=ctx.deadline_days,
                segment_guess=ctx.segment,
            )
            res = resolve(sel, graph)
            applied_ids: list[str] = []

            if arm == "L2":
                tags = compute_context_tags(needs, price(res, ctx, spec), ctx)
                q_str = " ".join(f"{k}={v}" for k, v in tags.items())
                lessons = lesson_store.retrieve(domain, q_str, top_k=3)
                if lessons:
                    props = propose_adjustments(lessons, res, needs, ctx, client)
                    res, ctx, applied, blocked = validate_and_apply_adjustments(
                        props, res, spec, graph, ctx
                    )
                    blocked_count += len(blocked)
                    applied_ids = [p.source_lesson_id for p in applied]

            draft_q = price(res, ctx, spec)
            approved_q = sim_human.review(res, draft_q, ctx, spec, graph)
            ops = compute_edit_ops(draft_q, approved_q)
            train_edits.append(len(ops))
            outcome = sim_buyer.decide(
                approved_q, float(rec["gold"]["quote"]["total"]), ctx
            )

            ep = Episode(
                id=f"EP-{arm}-{idx:04d}",
                domain=domain,
                request_id=rec["id"],
                needs=needs,
                context_tags=compute_context_tags(needs, draft_q, ctx),
                draft_quote=draft_q,
                approved_quote=approved_q,
                edit_ops=ops,
                outcome=outcome,
                lessons_applied=applied_ids,
                ts=datetime.now(timezone.utc).isoformat(),
            )
            ep_store.save(ep)
            if arm == "L2":
                for lid in applied_ids:
                    lesson_store.record_outcome(lid, success=(len(ops) == 0))
                for new_les in reflect(ep, catalog_ids, client):
                    lesson_store.add_or_merge(domain, new_les)

        # Frozen evaluation on test_rows
        test_edits: list[int] = []
        for rec in test_rows:
            ctx = OrderContext.model_validate(rec["context"])
            sel = {g["item_id"]: g["qty"] for g in rec["gold"]["items"]}
            needs = Needs(
                items=[ExtractedItem(mention=it_id, qty=q) for it_id, q in sel.items()],
                deadline_days=ctx.deadline_days,
                segment_guess=ctx.segment,
            )
            res = resolve(sel, graph)
            if arm == "L2":
                tags = compute_context_tags(needs, price(res, ctx, spec), ctx)
                lessons = lesson_store.retrieve(
                    domain, " ".join(f"{k}={v}" for k, v in tags.items()), top_k=3
                )
                if lessons:
                    props = propose_adjustments(lessons, res, needs, ctx, client)
                    res, ctx, _, blocked = validate_and_apply_adjustments(
                        props, res, spec, graph, ctx
                    )
                    blocked_count += len(blocked)
            draft_q = price(res, ctx, spec)
            approved_q = sim_human.review(res, draft_q, ctx, spec, graph)
            test_edits.append(len(compute_edit_ops(draft_q, approved_q)))

        ep_store.close()
        results[arm] = {
            "mean_train_edit_ops": round(sum(train_edits) / max(1, len(train_edits)), 4),
            "mean_test_edit_ops": round(sum(test_edits) / max(1, len(test_edits)), 4),
            "blocked_adjustments": blocked_count,
            "active_lessons": len(lesson_store.list_lessons(domain, status="active")),
        }

    return {"domain": domain, "arms": results}


def main() -> int:
    parser = argparse.ArgumentParser(description="E5: Learning loop evaluation.")
    parser.add_argument("--domain", default="all")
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
            res = evaluate_domain(d, client, seed=settings.seed, n_limit=args.n)
            out_path = out_dir / f"E5_{d}.json"
            out_path.write_text(json.dumps(res, indent=2), encoding="utf-8")
            print(f"[E5] {d}: {res['arms']} -> {out_path}")
    except DailyQuotaExhaustedError as exc:
        print(f"[EXIT 75] {exc}")
        return 75
    finally:
        client.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
