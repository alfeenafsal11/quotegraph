"""Hypothesis property tests for resolver and pricing engine (1,000 examples each)."""

from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path

from hypothesis import event, given, settings, strategies as st

from quotegraph.core.schema import DomainSpec, Item, OrderContext, Relation, Resolution
from quotegraph.kg.builder import build_graph, load_domain, validate_graph
from quotegraph.kg.resolver import resolve
from quotegraph.pricing.engine import price

MINI_PATH = Path(__file__).parent / "fixtures" / "mini_domain.yaml"
MINI_SPEC = load_domain(MINI_PATH)
MINI_GRAPH = build_graph(MINI_SPEC)

PROP_SETTINGS = settings(max_examples=1000, deadline=None)


@st.composite
def valid_selections(draw: st.DrawFn) -> dict[str, int]:
    # Sample 1 to 4 distinct items from mini_domain with positive quantities
    ids = draw(
        st.lists(
            st.sampled_from(["A1", "A2", "A3", "B1", "B2", "X1"]),
            min_size=1,
            max_size=4,
            unique=True,
        )
    )
    return {i: draw(st.integers(min_value=1, max_value=25)) for i in ids}


@st.composite
def order_contexts(draw: st.DrawFn) -> OrderContext:
    return OrderContext(
        segment=draw(st.sampled_from(["startup", "smb", "enterprise"])),
        deadline_days=draw(st.one_of(st.none(), st.integers(min_value=1, max_value=30))),
        early_sign=draw(st.booleans()),
        loyalty=draw(st.booleans()),
    )


@PROP_SETTINGS
@given(sel=valid_selections(), ctx=order_contexts())
def test_prop_total_non_negative(sel: dict[str, int], ctx: OrderContext) -> None:
    q = price(Resolution(initial_selection=sel, final_items=sel), ctx, MINI_SPEC)
    assert q.total >= Decimal("0.00")


@PROP_SETTINGS
@given(sel=valid_selections(), ctx=order_contexts())
def test_prop_line_sums_equal_subtotal_exactly(
    sel: dict[str, int], ctx: OrderContext
) -> None:
    q = price(Resolution(initial_selection=sel, final_items=sel), ctx, MINI_SPEC)
    assert sum((ln.line_after_bundle for ln in q.lines), Decimal("0.00")) == q.subtotal


@PROP_SETTINGS
@given(sel=valid_selections(), ctx=order_contexts())
def test_prop_order_discount_within_cap(
    sel: dict[str, int], ctx: OrderContext
) -> None:
    q = price(Resolution(initial_selection=sel, final_items=sel), ctx, MINI_SPEC)
    max_allowed = (q.subtotal * MINI_SPEC.max_order_discount_pct / Decimal("100")).quantize(
        Decimal("0.01"), rounding=ROUND_HALF_UP
    )
    assert q.order_discount_total <= max_allowed


@PROP_SETTINGS
@given(
    item_id=st.sampled_from(["A1", "A2", "A3", "B1", "B2", "X1"]),
    q1=st.integers(min_value=1, max_value=50),
    delta=st.integers(min_value=1, max_value=20),
    ctx=order_contexts(),
)
def test_prop_raising_qty_never_lowers_pre_discount_line(
    item_id: str, q1: int, delta: int, ctx: OrderContext
) -> None:
    q2 = q1 + delta
    quote1 = price(Resolution(initial_selection={item_id: q1}, final_items={item_id: q1}), ctx, MINI_SPEC)
    quote2 = price(Resolution(initial_selection={item_id: q2}, final_items={item_id: q2}), ctx, MINI_SPEC)
    assert quote2.lines[0].line_base >= quote1.lines[0].line_base


@PROP_SETTINGS
@given(sel=valid_selections())
def test_prop_closure_idempotent(sel: dict[str, int]) -> None:
    r1 = resolve(sel, MINI_GRAPH)
    r2 = resolve(r1.final_items, MINI_GRAPH)
    assert r1.final_items == r2.final_items


@PROP_SETTINGS
@given(sel=valid_selections())
def test_prop_closure_superset_of_selection(sel: dict[str, int]) -> None:
    r = resolve(sel, MINI_GRAPH)
    assert set(sel).issubset(set(r.final_items))
    for k, v in sel.items():
        assert r.final_items[k] >= v


@PROP_SETTINGS
@given(data=st.data())
def test_prop_closure_terminates_on_random_dags(data: st.DataObject) -> None:
    n_items = data.draw(st.integers(min_value=2, max_value=8))
    ids = [f"N{i}" for i in range(n_items)]
    items = [
        Item(
            id=nid,
            name=nid,
            description=nid,
            category="C",
            unit="u",
            unit_price=Decimal("10.00"),
            unit_cost=Decimal("5.00"),
            tax_class="t",
        )
        for nid in ids
    ]
    rels: list[Relation] = []
    # Only edges i -> j with i < j guarantees a DAG
    for i in range(n_items):
        for j in range(i + 1, n_items):
            if data.draw(st.booleans()):
                rule = data.draw(st.sampled_from(["fixed", "per_unit", "ratio"]))
                qty_val = float(data.draw(st.integers(min_value=1, max_value=4)))
                agg = data.draw(st.sampled_from(["max", "sum"]))
                rels.append(
                    Relation(
                        type="REQUIRES",
                        src=ids[i],
                        dst=ids[j],
                        qty_rule=rule,
                        qty=qty_val,
                        aggregate=agg,
                    )
                )
    g = build_graph(DomainSpec(domain="dag", items=items, relations=rels))
    validate_graph(g)
    seed_id = data.draw(st.sampled_from(ids))
    seed_qty = data.draw(st.integers(min_value=1, max_value=5))
    res = resolve({seed_id: seed_qty}, g)
    assert seed_id in res.final_items


@PROP_SETTINGS
@given(sel=valid_selections(), ctx=order_contexts())
def test_prop_allocations_sum_exactly_no_cent_drift(
    sel: dict[str, int], ctx: OrderContext
) -> None:
    q = price(Resolution(initial_selection=sel, final_items=sel), ctx, MINI_SPEC)
    if any(ln.bundle_discount_pct > 0 for ln in q.lines):
        event("active_bundle")
    if ctx.early_sign and ctx.loyalty:
        event("order_discount_cap_hit")
    if q.surcharge_total > 0:
        event("rush_surcharge")
    if any(ln.qty in {5, 10} and ln.tier_discount_pct > 0 for ln in q.lines):
        event("tier_boundary")
    if len(q.lines) >= 2 and (q.order_discount_total > 0 or q.surcharge_total > 0):
        event("multi_item_largest_remainder")

    sum_disc = sum((ln.allocated_order_discount for ln in q.lines), Decimal("0.00"))
    sum_sur = sum((ln.allocated_surcharge for ln in q.lines), Decimal("0.00"))
    sum_net = sum((ln.line_net for ln in q.lines), Decimal("0.00"))
    sum_tax = sum((ln.tax_amount for ln in q.lines), Decimal("0.00"))
    sum_tot = sum((ln.line_total for ln in q.lines), Decimal("0.00"))

    assert sum_disc == q.order_discount_total
    assert sum_sur == q.surcharge_total
    assert sum_net == q.net_revenue
    assert sum_tax == q.tax_total
    assert sum_tot == q.total
    assert q.net_revenue + q.tax_total == q.total
