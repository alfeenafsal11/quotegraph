"""Simulated buyer with logistic win/loss model."""

from __future__ import annotations

import math
import random
from pathlib import Path
from typing import Any, Literal

import yaml

from quotegraph.core.schema import OrderContext, Quote

OutcomeType = Literal["Won", "Lost_Price", "Lost_Scope", "Ghosted"]


class SimulatedBuyer:
    """Evaluates an approved Quote against buyer_profiles.yaml."""

    def __init__(self, domain: str, seed: int = 42, base_dir: Path = Path("data/synthetic")) -> None:
        bp_path = base_dir / domain / "sim" / "buyer_profiles.yaml"
        self.cfg: dict[str, Any] = yaml.safe_load(bp_path.read_text(encoding="utf-8"))
        self.segments: dict[str, Any] = self.cfg.get("segments", {})
        self.rng = random.Random(seed)

    def decide(
        self,
        quote: Quote,
        reference_total: float,
        order_ctx: OrderContext,
        scope_fit: float = 1.0,
    ) -> OutcomeType:
        prof = self.segments.get(order_ctx.segment, self.segments.get("smb", {}))
        res_ratio = float(prof.get("reservation_ratio", 1.15))
        w_price = float(prof.get("price_weight", -2.0))
        w_scope = float(prof.get("scope_weight", 1.5))
        w_dl = float(prof.get("deadline_weight", 1.2))

        price_ratio = float(quote.total) / max(1.0, reference_total * res_ratio)
        dl_fit = 1.0 if (order_ctx.deadline_days is None or order_ctx.deadline_days >= 5) else 0.7

        price_term = w_price * (price_ratio - 1.0)
        scope_term = w_scope * (scope_fit - 0.5)
        dl_term = w_dl * (dl_fit - 0.5)
        logit = price_term + scope_term + dl_term
        p_win = 1.0 / (1.0 + math.exp(-max(-20.0, min(20.0, logit))))

        if self.rng.random() < p_win:
            return "Won"
        if price_term < scope_term and price_term < dl_term:
            return "Lost_Price"
        if scope_term < dl_term:
            return "Lost_Scope"
        return "Ghosted"
