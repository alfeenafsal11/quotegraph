"""Plain-Python quotation pipeline state machine supporting ablation arms A0-A4."""

from __future__ import annotations

from decimal import Decimal, InvalidOperation
from pathlib import Path
import re
from typing import Any, Callable, Literal

import networkx as nx
from pydantic import BaseModel, Field

from quotegraph.agents.extraction_agent import extract
from quotegraph.agents.selector_agent import select_items
from quotegraph.agents.writer_agent import write_proposal
from quotegraph.core.llm_client import LLMClient
from quotegraph.core.schema import (
    Clause,
    DomainSpec,
    ExtractedItem,
    Needs,
    OrderContext,
    ParsedDoc,
    PipelineResult,
    Quote,
    QuoteLine,
    Resolution,
    SelectedItem,
)
from quotegraph.kg.resolver import resolve
from quotegraph.kg.subgraph import expand, to_context_text
from quotegraph.pricing.engine import price
from quotegraph.retrieval.retriever import Retriever

ArmType = Literal["A0", "A1", "A2", "A3", "A4"]
SeedMode = Literal["e2e", "gold"]

_NAIVE_PROMPT_PATH = Path(__file__).resolve().parent / "prompts" / "naive_quote.md"


class NaiveQuoteOutput(BaseModel):
    selections: list[SelectedItem] = Field(default_factory=list)
    estimated_total: str = "0.00"


def _parse_estimated_total(raw: str) -> Decimal:
    cleaned = str(raw).replace(",", "")
    m = re.search(r"-?\d+(?:\.\d+)?", cleaned)
    if not m:
        return Decimal("0")
    try:
        return Decimal(m.group(0))
    except InvalidOperation:
        return Decimal("0")


def run_pipeline(
    parsed: ParsedDoc,
    spec: DomainSpec,
    graph: nx.MultiDiGraph,
    retriever: Retriever,
    client: LLMClient | Any,
    order_ctx: OrderContext,
    arm: ArmType = "A4",
    seed_mode: SeedMode = "e2e",
    gold_items: dict[str, int] | None = None,
    gold_needs: Needs | None = None,
    few_shot_examples: list[dict[str, Any]] | None = None,
    adjuster_hook: Callable[[Resolution, Needs, DomainSpec, OrderContext], Resolution] | None = None,
    run_writer: bool = True,
) -> PipelineResult:
    """Execute quote pipeline S1-S11 for arm A0..A4."""
    items_by_id = {it.id: it for it in spec.items}

    # S2: Needs
    if seed_mode == "gold" and gold_needs is not None:
        needs = gold_needs
    elif seed_mode == "gold" and gold_items is not None:
        needs = Needs(
            items=[
                ExtractedItem(mention=items_by_id[iid].name, qty=qty)
                for iid, qty in sorted(gold_items.items())
                if iid in items_by_id
            ]
        )
    else:
        needs = extract(parsed, client, few_shot_examples=few_shot_examples)

    # S3-S4: Retrieve & Select (or gold seeds)
    unmatched: list[str] = []
    if seed_mode == "gold" and gold_items is not None:
        selected = dict(gold_items)
    elif arm in {"A0", "A1"}:
        # Whole-request dense top-5
        cands = retriever.search(parsed.text_md[:1000], k=5, mode="R2")
        if arm == "A0":
            sys_p = _NAIVE_PROMPT_PATH.read_text(encoding="utf-8").strip()
            usr_p = (
                f"Request:\n{parsed.text_md}\n\nCandidates:\n"
                + "\n".join(f"- {c.item_id}: {c.text}" for c in cands)
            )
            naive_out = client.generate_json(sys_p, usr_p, NaiveQuoteOutput, temperature=0.0)
            allowed = {c.item_id for c in cands}
            selected = {
                s.item_id: max(1, s.qty)
                for s in naive_out.selections
                if s.item_id in allowed
            }
            est_tot = _parse_estimated_total(naive_out.estimated_total)
            dummy_quote = Quote(
                currency=spec.currency,
                lines=[
                    QuoteLine(
                        item_id=iid,
                        name=items_by_id[iid].name,
                        qty=q,
                        unit_price=items_by_id[iid].unit_price,
                        unit_cost=items_by_id[iid].unit_cost,
                        tax_class=items_by_id[iid].tax_class,
                        line_base=Decimal("0.00"),
                        tier_discount_pct=Decimal("0"),
                        line_after_tier=Decimal("0.00"),
                        bundle_discount_pct=Decimal("0"),
                        line_after_bundle=Decimal("0.00"),
                        allocated_order_discount=Decimal("0.00"),
                        allocated_surcharge=Decimal("0.00"),
                        line_net=Decimal("0.00"),
                        tax_rate_pct=Decimal("0"),
                        tax_amount=Decimal("0.00"),
                        line_total=Decimal("0.00"),
                    )
                    for iid, q in sorted(selected.items())
                ],
                subtotal=est_tot,
                order_discount_total=Decimal("0.00"),
                surcharge_total=Decimal("0.00"),
                net_revenue=est_tot,
                tax_total=Decimal("0.00"),
                total=est_tot,
                total_cost=Decimal("0.00"),
                margin=Decimal("0.0000"),
                below_floor=False,
                status="ready",
            )
            return PipelineResult(
                arm=arm,
                needs=needs,
                selected_items=selected,
                quote=dummy_quote,
                status="ready",
            )
        cands_per_need = [cands for _ in needs.items]
        selected, unmatched = select_items(needs, cands_per_need, client)
    else:
        # A2, A3, A4: Per-need query decomposition + R4
        cands_per_need = [
            retriever.search(n.mention, k=5, mode="R4") for n in needs.items
        ]
        graph_ctx = ""
        if arm in {"A3", "A4"}:
            seed_ids = [c.item_id for cands in cands_per_need for c in cands[:2]]
            sub = expand(graph, seed_ids, hops=2)
            graph_ctx = to_context_text(sub, max_tokens=600)
        selected, unmatched = select_items(
            needs, cands_per_need, client, graph_context=graph_ctx
        )

    # S5: Graph closure (A4 only) vs pass-through (A1-A3)
    if arm == "A4":
        resolution = resolve(selected, graph)
    else:
        resolution = Resolution(
            initial_selection=selected,
            final_items=selected,
            status="ready",
        )

    # S6-S7: Optional lesson adjuster hook (P6)
    if adjuster_hook is not None:
        resolution = adjuster_hook(resolution, needs, spec, order_ctx)

    # S8: Deterministic pricing
    quote = price(resolution, order_ctx, spec)
    status: Literal["ready", "needs_review"] = (
        "needs_review" if (quote.status == "needs_review" or unmatched) else "ready"
    )

    # S9-S10: Retrieve clauses + Writer + Faithfulness check
    proposal = None
    faith_ok = True
    faith_violations: list[str] = []
    if run_writer:
        clause_cands = retriever.search_clauses(parsed.text_md[:500], k=3)
        clauses_by_id = {c.id: c for c in spec.clauses}
        retrieved_clauses: list[Clause] = [
            clauses_by_id[cc.item_id]
            for cc in clause_cands
            if cc.item_id in clauses_by_id
        ]
        proposal, faith_ok, faith_violations = write_proposal(
            quote, retrieved_clauses, client
        )
        if not faith_ok:
            status = "needs_review"

    return PipelineResult(
        arm=arm,
        needs=needs,
        selected_items=selected,
        unmatched=unmatched,
        resolution=resolution,
        quote=quote,
        proposal=proposal,
        faithfulness_ok=faith_ok,
        faithfulness_violations=faith_violations,
        status=status,
    )
