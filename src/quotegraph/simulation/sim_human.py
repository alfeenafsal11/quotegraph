"""Simulated HITL reviewer applying hidden house policies (p = 0.9)."""

from __future__ import annotations

import random
from pathlib import Path
from typing import Any

import networkx as nx
import yaml

from quotegraph.core.schema import DomainSpec, OrderContext, Quote, Resolution
from quotegraph.kg.resolver import resolve
from quotegraph.pricing.engine import price


class SimulatedHuman:
    """Applies hidden_policies.yaml with p=0.9 to produce an approved Quote."""

    def __init__(self, domain: str, seed: int = 42, base_dir: Path = Path("data/synthetic")) -> None:
        sim_path = base_dir / domain / "sim" / "hidden_policies.yaml"
        self.cfg: dict[str, Any] = yaml.safe_load(sim_path.read_text(encoding="utf-8"))
        self.apply_prob = float(self.cfg.get("apply_probability", 0.9))
        self.policies: list[dict[str, Any]] = self.cfg.get("policies", [])
        self.rng = random.Random(seed)

    def review(
        self,
        draft_res: Resolution,
        draft_quote: Quote,
        order_ctx: OrderContext,
        spec: DomainSpec,
        graph: nx.MultiDiGraph,
    ) -> Quote:
        sel = dict(draft_res.final_items)
        ctx = order_ctx.model_copy(deep=True)

        for pol in self.policies:
            cond = pol.get("condition", {})
            act = pol.get("action", {})
            matches = True
            if "segment" in cond and ctx.segment != cond["segment"]:
                matches = False
            if "segment_in" in cond and ctx.segment not in cond["segment_in"]:
                matches = False
            if "min_subtotal" in cond and float(draft_quote.subtotal) < float(cond["min_subtotal"]):
                matches = False
            if "item_id" in cond and sel.get(cond["item_id"], 999999) > int(cond.get("max_qty", 0)):
                matches = False
            if "max_deadline_days" in cond and (
                ctx.deadline_days is None or ctx.deadline_days > int(cond["max_deadline_days"])
            ):
                matches = False

            if not matches or self.rng.random() > self.apply_prob:
                continue

            atype = act.get("type")
            if atype == "add_item":
                iid = act["item_id"]
                sel[iid] = max(sel.get(iid, 0), int(act.get("qty", 1)))
            elif atype == "set_qty":
                iid = act["item_id"]
                if iid in sel:
                    sel[iid] = int(act["qty"])
            elif atype == "set_surcharge":
                ctx.deadline_days = min(ctx.deadline_days or 999, spec.rush_deadline_days - 1)
            elif atype == "cap_discount":
                ctx.early_sign = False
                ctx.loyalty = False

        new_res = resolve(sel, graph)
        return price(new_res, ctx, spec)
