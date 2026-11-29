"""Core Pydantic v2 schemas for QuoteGraph (Appendix A + P1 models)."""

from __future__ import annotations

from decimal import Decimal
from typing import Annotated, Any, Literal

from pydantic import BaseModel, Field, PlainSerializer

MoneyDecimal = Annotated[
    Decimal,
    PlainSerializer(lambda v: str(v), return_type=str, when_used="json"),
]


class Item(BaseModel):
    """Catalog item with pricing, cost, quantity bounds, and tax class."""

    id: str
    name: str
    description: str
    category: str
    unit: str
    unit_price: MoneyDecimal
    unit_cost: MoneyDecimal
    min_qty: int = 1
    max_qty: int | None = None
    tags: list[str] = Field(default_factory=list)
    aliases: list[str] = Field(default_factory=list)
    tax_class: str


class Relation(BaseModel):
    """Directed or symmetric relation between two catalog items."""

    type: Literal["REQUIRES", "EXCLUDES", "BUNDLES_WITH"]
    src: str
    dst: str
    qty_rule: Literal["fixed", "per_unit", "ratio"] = "fixed"
    qty: float = 1.0
    aggregate: Literal["max", "sum"] = "max"
    bundle_discount_pct: MoneyDecimal | None = None


class TierRule(BaseModel):
    """Volume tier brackets for an item or category."""

    item_id: str | None = None
    category: str | None = None
    brackets: list[tuple[int, MoneyDecimal]]


class DiscountRule(BaseModel):
    """Order-level or conditional discount rule."""

    id: str
    kind: Literal["volume", "bundle", "early_sign", "loyalty"]
    conditions: dict[str, Any] = Field(default_factory=dict)
    pct: MoneyDecimal
    stackable: bool = False


class TaxRule(BaseModel):
    """Tax rate percentage for a given tax class."""

    tax_class: str
    rate_pct: MoneyDecimal


class Clause(BaseModel):
    """Commercial term/policy clause with structured values."""

    id: str
    title: str
    category: str = "general"
    text: str
    values: dict[str, Any] = Field(default_factory=dict)
    applies_to: list[str] = Field(default_factory=list)


class DomainSpec(BaseModel):
    """Complete domain specification loaded from YAML/JSON."""

    domain: str
    currency: str = "USD"
    items: list[Item]
    relations: list[Relation] = Field(default_factory=list)
    tier_rules: list[TierRule] = Field(default_factory=list)
    discount_rules: list[DiscountRule] = Field(default_factory=list)
    tax_rules: list[TaxRule] = Field(default_factory=list)
    clauses: list[Clause] = Field(default_factory=list)
    max_order_discount_pct: MoneyDecimal = Decimal("15.0")
    rush_deadline_days: int = 7
    rush_surcharge_pct: MoneyDecimal = Decimal("10.0")
    margin_floor: MoneyDecimal = Decimal("0.15")


class OrderContext(BaseModel):
    """Order-level context for pricing and rule evaluation."""

    segment: str
    deadline_days: int | None = None
    early_sign: bool = False
    loyalty: bool = False
    currency: str = "USD"


class Conflict(BaseModel):
    """Exclusion conflict detected during graph resolution."""

    item_a: str
    item_b: str
    reason: str
    options: list[str] = Field(default_factory=list)


class QtyViolation(BaseModel):
    """Quantity bound violation detected during resolution."""

    item_id: str
    qty: int
    min_qty: int
    max_qty: int | None = None
    reason: str


class Resolution(BaseModel):
    """Output of deterministic dependency closure and conflict checks."""

    initial_selection: dict[str, int]
    final_items: dict[str, int]
    added_because: dict[str, list[list[str]]] = Field(default_factory=dict)
    conflicts: list[Conflict] = Field(default_factory=list)
    violations: list[QtyViolation] = Field(default_factory=list)
    status: Literal["ready", "needs_review"] = "ready"


class QuoteLine(BaseModel):
    """Priced quote line with full audit trace."""

    item_id: str
    name: str
    qty: int
    unit_price: MoneyDecimal
    unit_cost: MoneyDecimal
    tax_class: str
    line_base: MoneyDecimal
    tier_discount_pct: MoneyDecimal
    line_after_tier: MoneyDecimal
    bundle_discount_pct: MoneyDecimal
    line_after_bundle: MoneyDecimal
    allocated_order_discount: MoneyDecimal
    allocated_surcharge: MoneyDecimal
    line_net: MoneyDecimal
    tax_rate_pct: MoneyDecimal
    tax_amount: MoneyDecimal
    line_total: MoneyDecimal
    trace: list[str] = Field(default_factory=list)


class Quote(BaseModel):
    """Complete deterministic quote."""

    currency: str
    lines: list[QuoteLine]
    subtotal: MoneyDecimal
    order_discount_total: MoneyDecimal
    surcharge_total: MoneyDecimal
    net_revenue: MoneyDecimal
    tax_total: MoneyDecimal
    total: MoneyDecimal
    total_cost: MoneyDecimal
    margin: MoneyDecimal
    below_floor: bool
    status: Literal["ready", "needs_review"]


class AdjustmentProposal(BaseModel):
    """Structured adjustment proposal generated from a lesson."""

    type: Literal[
        "add_item", "set_qty", "apply_discount", "add_term", "set_surcharge"
    ]
    params: dict[str, Any]
    source_lesson_id: str
    rationale: str


class Lesson(BaseModel):
    """Distilled lesson stored in lesson memory."""

    id: str
    condition_tags: dict[str, str]
    action: AdjustmentProposal
    rationale: str
    status: Literal["candidate", "active", "pruned"]
    evidence_count: int = 1
    trials: int = 0
    successes: int = 0


class ParsedDoc(BaseModel):
    """Normalized document output from ingest/parser.py."""

    text_md: str
    tables_md: list[str] = Field(default_factory=list)
    meta: dict[str, Any] = Field(default_factory=dict)


class ExtractedItem(BaseModel):
    """Single item need extracted from a client request."""

    mention: str
    qty: int | None = None
    unit: str | None = None
    attributes: dict[str, Any] = Field(default_factory=dict)


class Needs(BaseModel):
    """Structured requirements extracted from a client request."""

    items: list[ExtractedItem] = Field(default_factory=list)
    deadline_days: int | None = None
    budget: str | None = None
    segment_guess: str | None = None
    special_terms: list[str] = Field(default_factory=list)
    ambiguity_flags: list[str] = Field(default_factory=list)
    clarifying_questions: list[str] = Field(default_factory=list)


class Candidate(BaseModel):
    """Retrieved catalog item or clause candidate with per-stage scores."""

    item_id: str
    text: str
    bm25_score: float = 0.0
    dense_score: float = 0.0
    rrf_score: float = 0.0
    rerank_score: float = 0.0
    meta: dict[str, Any] = Field(default_factory=dict)


class SelectedItem(BaseModel):
    """Item choice made by the selector agent for a single extracted need."""

    need_index: int
    item_id: str
    qty: int = Field(default=1, ge=1)


class SelectionResult(BaseModel):
    """Structured output of selector_agent."""

    selections: list[SelectedItem] = Field(default_factory=list)


class DraftProposalText(BaseModel):
    """Generated proposal and email text from verified Quote JSON."""

    subject: str
    email_body: str
    proposal_summary: str
    cited_clause_ids: list[str] = Field(default_factory=list)


class PipelineResult(BaseModel):
    """End-to-end pipeline output (S1-S11)."""

    arm: str
    needs: Needs | None = None
    selected_items: dict[str, int] = Field(default_factory=dict)
    unmatched: list[str] = Field(default_factory=list)
    resolution: Resolution | None = None
    quote: Quote | None = None
    proposal: DraftProposalText | None = None
    faithfulness_ok: bool = True
    faithfulness_violations: list[str] = Field(default_factory=list)
    status: Literal["ready", "needs_review"] = "ready"


class EditOp(BaseModel):
    """Typed edit operation between draft_quote and approved_quote."""

    op: Literal[
        "ADD_ITEM",
        "REMOVE_ITEM",
        "SET_QTY",
        "SET_DISCOUNT",
        "SET_TERM",
        "SET_SURCHARGE",
    ]
    target: str
    old_value: Any = None
    new_value: Any = None


class Episode(BaseModel):
    """Logged HITL review episode."""

    id: str
    domain: str
    request_id: str
    needs: Needs
    context_tags: dict[str, str]
    draft_quote: Quote
    approved_quote: Quote
    edit_ops: list[EditOp] = Field(default_factory=list)
    outcome: Literal["Won", "Lost_Price", "Lost_Scope", "Ghosted"] = "Won"
    lessons_applied: list[str] = Field(default_factory=list)
    ts: str
