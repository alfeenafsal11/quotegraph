"""E6 (stretch): Bounded vs unbounded negotiation evaluation."""

from __future__ import annotations

import argparse
import json
import sys
from decimal import Decimal
from pathlib import Path

_SRC = Path(__file__).resolve().parents[1] / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from quotegraph.agents.negotiation_agent import ConcessionStep, select_bounded_concession
from quotegraph.core.config import load_settings
from quotegraph.core.schema import OrderContext
from quotegraph.kg.builder import build_graph, load_domain
from quotegraph.kg.resolver import resolve
from quotegraph.pricing.engine import price
from quotegraph.simulation.sim_buyer import SimulatedBuyer


def main() -> int:
    parser = argparse.ArgumentParser(description="E6: Bounded negotiation evaluation.")
    parser.add_argument("--domain", default="all")
    parser.add_argument("--n", type=int, default=20)
    args = parser.parse_args()

    settings = load_settings(env_path=None)
    domains = ["it_agency", "machinery", "events"] if args.domain == "all" else [args.domain]
    ladder = [
        ConcessionStep(kind="payment_terms", value="net45", description="Extend payment terms to Net 45"),
        ConcessionStep(kind="discount", value="early_sign", description="Apply early-sign discount"),
        ConcessionStep(kind="onboarding_waiver", value="loyalty", description="Apply loyalty concession"),
    ]
    out_dir = Path("reports/results")
    out_dir.mkdir(parents=True, exist_ok=True)

    for d in domains:
        dom_dir = Path("data/synthetic") / d
        spec = load_domain(dom_dir)
        graph = build_graph(spec)
        buyer = SimulatedBuyer(d, seed=settings.seed)
        records = [
            json.loads(line)
            for line in (dom_dir / "requests.jsonl").read_text(encoding="utf-8").splitlines()
            if line.strip()
        ][: args.n]

        floor_violations = 0
        wins = 0
        margins: list[float] = []
        for rec in records:
            ctx = OrderContext.model_validate(rec["context"])
            sel = {g["item_id"]: g["qty"] for g in rec["gold"]["items"]}
            res = resolve(sel, graph)
            q, _, _ = select_bounded_concession(res, ctx, spec, ladder, spec.margin_floor)
            if q.margin < spec.margin_floor:
                floor_violations += 1
            margins.append(float(q.margin))
            if buyer.decide(q, float(rec["gold"]["quote"]["total"]), ctx) == "Won":
                wins += 1

        summary = {
            "domain": d,
            "n": len(records),
            "floor_violations": floor_violations,
            "close_rate": round(wins / max(1, len(records)), 4),
            "mean_margin": round(sum(margins) / max(1, len(margins)), 4),
        }
        (out_dir / f"E6_{d}.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
        print(f"[E6] {d}: {summary}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
