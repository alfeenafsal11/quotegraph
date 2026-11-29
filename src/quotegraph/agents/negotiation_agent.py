"""Bounded negotiation agent: LLM classifies objection & drafts; Python enforces floor."""

from __future__ import annotations

from decimal import Decimal
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, Field

from quotegraph.agents.writer_agent import check_numeric_faithfulness
from quotegraph.core.llm_client import LLMClient
from quotegraph.core.schema import DomainSpec, OrderContext, Quote, Resolution
from quotegraph.pricing.engine import price

_PROMPT_PATH = Path(__file__).resolve().parents[1] / "prompts" / "negotiation.md"


class ObjectionClassification(BaseModel):
    category: Literal["price", "scope", "timeline", "terms"]
    rationale: str


class ConcessionStep(BaseModel):
    kind: Literal["discount", "payment_terms", "onboarding_waiver", "scope_swap"]
    value: str
    description: str


class NegotiationReply(BaseModel):
    reply_text: str


def select_bounded_concession(
    resolution: Resolution,
    order_ctx: OrderContext,
    spec: DomainSpec,
    ladder: list[ConcessionStep],
    floor_margin: Decimal,
) -> tuple[Quote, ConcessionStep | None, bool]:
    """Select the first concession lever in Python that keeps margin >= floor_margin."""
    base_quote = price(resolution, order_ctx, spec)
    for step in ladder:
        cand_ctx = order_ctx.model_copy(deep=True)
        if step.kind == "discount":
            cand_ctx.early_sign = True
        elif step.kind == "payment_terms":
            pass
        elif step.kind == "onboarding_waiver":
            cand_ctx.loyalty = True
        elif step.kind == "scope_swap":
            pass

        cand_quote = price(resolution, cand_ctx, spec)
        if cand_quote.margin >= floor_margin and not cand_quote.below_floor:
            return cand_quote, step, False

    return base_quote, None, True


def negotiate_counter(
    client_message: str,
    resolution: Resolution,
    order_ctx: OrderContext,
    spec: DomainSpec,
    ladder: list[ConcessionStep],
    floor_margin: Decimal,
    client: LLMClient | Any,
) -> tuple[ObjectionClassification, Quote, ConcessionStep | None, bool, str]:
    """Classify objection, pick floor-safe lever in Python, and draft faithful reply."""
    sys_cls = _PROMPT_PATH.read_text(encoding="utf-8").strip()
    obj = client.generate_json(
        sys_cls, f"Client message:\n{client_message}", ObjectionClassification, temperature=0.0
    )

    new_quote, chosen_step, escalate = select_bounded_concession(
        resolution, order_ctx, spec, ladder, floor_margin
    )

    if escalate or chosen_step is None:
        return (
            obj,
            new_quote,
            None,
            True,
            f"Escalated to HITL: no concession keeps margin >= {floor_margin}. Current total: {new_quote.total}.",
        )

    reply_sys = (
        "You are a B2B sales representative replying to a client objection. "
        "Use ONLY numbers present in the verified Quote JSON. Return JSON {\"reply_text\": ...}."
    )
    reply_usr = (
        f"Objection: {obj.category}\n"
        f"Approved concession: {chosen_step.description}\n"
        f"Verified Quote Total: {new_quote.total} {new_quote.currency} (Subtotal: {new_quote.subtotal}, Tax: {new_quote.tax_total})"
    )
    reply_out = client.generate_json(reply_sys, reply_usr, NegotiationReply, temperature=0.0)
    violations = check_numeric_faithfulness(reply_out.reply_text, new_quote)
    if violations:
        safe_reply = (
            f"We can offer: {chosen_step.description}. "
            f"Updated quote total is {new_quote.total} {new_quote.currency}."
        )
        return obj, new_quote, chosen_step, False, safe_reply
    return obj, new_quote, chosen_step, False, reply_out.reply_text
