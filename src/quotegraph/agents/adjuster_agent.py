"""Adjuster agent: maps retrieved lessons to Python-validated AdjustmentProposals."""

from __future__ import annotations

import json
from decimal import Decimal
from pathlib import Path
from typing import Any

import networkx as nx
from pydantic import BaseModel, Field

from quotegraph.core.llm_client import LLMClient
from quotegraph.core.schema import (
    AdjustmentProposal,
    DomainSpec,
    Lesson,
    Needs,
    OrderContext,
    Resolution,
)
from quotegraph.kg.resolver import resolve
from quotegraph.pricing.engine import price

_PROMPT_PATH = Path(__file__).resolve().parents[1] / "prompts" / "adjuster.md"


class AdjustmentOutput(BaseModel):
    proposals: list[AdjustmentProposal] = Field(default_factory=list)


def propose_adjustments(
    lessons: list[Lesson],
    resolution: Resolution,
    needs: Needs,
    order_ctx: OrderContext,
    client: LLMClient | Any,
) -> list[AdjustmentProposal]:
    """Ask LLM to map retrieved active lessons to typed AdjustmentProposals."""
    if not lessons:
        return []
    system = _PROMPT_PATH.read_text(encoding="utf-8").strip()
    user = json.dumps(
        {
            "lessons": [l.model_dump(mode="json") for l in lessons],
            "current_items": resolution.final_items,
            "context": order_ctx.model_dump(mode="json"),
            "deadline_days": needs.deadline_days,
        },
        indent=2,
    )
    out = client.generate_json(system, user, AdjustmentOutput, temperature=0.0)
    return out.proposals


def validate_and_apply_adjustments(
    proposals: list[AdjustmentProposal],
    resolution: Resolution,
    spec: DomainSpec,
    graph: nx.MultiDiGraph,
    order_ctx: OrderContext,
) -> tuple[Resolution, OrderContext, list[AdjustmentProposal], list[str]]:
    """Validate each proposal against catalog, stacking cap, and margin floor."""
    catalog_ids = {it.id for it in spec.items}
    cur_sel = dict(resolution.final_items)
    cur_ctx = order_ctx.model_copy(deep=True)
    applied: list[AdjustmentProposal] = []
    blocked: list[str] = []

    for prop in proposals:
        cand_sel = dict(cur_sel)
        cand_ctx = cur_ctx.model_copy(deep=True)
        p = prop.params

        if prop.type == "add_item":
            iid = p.get("item_id")
            qty = int(p.get("qty", 1))
            if iid not in catalog_ids or qty < 1:
                blocked.append(f"Blocked add_item: invalid item_id={iid} qty={qty}")
                continue
            cand_sel[iid] = max(cand_sel.get(iid, 0), qty)
        elif prop.type == "set_qty":
            iid = p.get("item_id")
            qty = int(p.get("qty", 1))
            if iid not in catalog_ids or qty < 1:
                blocked.append(f"Blocked set_qty: invalid item_id={iid} qty={qty}")
                continue
            cand_sel[iid] = qty
        elif prop.type == "apply_discount":
            pct = Decimal(str(p.get("pct", "0")))
            if pct < 0 or pct > spec.max_order_discount_pct:
                blocked.append(
                    f"Blocked apply_discount: pct={pct} exceeds cap {spec.max_order_discount_pct}"
                )
                continue
            cand_ctx.early_sign = True
        elif prop.type == "set_surcharge":
            pct = Decimal(str(p.get("pct", "0")))
            if pct < 0 or pct > Decimal("50"):
                blocked.append(f"Blocked set_surcharge: pct={pct} out of bounds")
                continue
            cand_ctx.deadline_days = min(cand_ctx.deadline_days or 999, spec.rush_deadline_days - 1)
        elif prop.type == "add_term":
            pass
        else:
            blocked.append(f"Blocked unknown proposal type: {prop.type}")
            continue

        # Re-resolve and check margin floor before accepting
        cand_res = resolve(cand_sel, graph)
        cand_quote = price(cand_res, cand_ctx, spec)
        if cand_quote.below_floor:
            blocked.append(
                f"Blocked {prop.type}: margin {cand_quote.margin} < floor {spec.margin_floor}"
            )
            continue

        cur_sel = cand_res.final_items
        cur_ctx = cand_ctx
        applied.append(prop)

    final_res = resolve(cur_sel, graph)
    return final_res, cur_ctx, applied, blocked
