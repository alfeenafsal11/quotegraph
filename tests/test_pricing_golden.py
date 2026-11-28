"""Hand-computed golden pricing tests (>= 15 cases, arithmetic documented)."""

from __future__ import annotations

from decimal import Decimal
from pathlib import Path

from quotegraph.core.schema import DiscountRule, DomainSpec, Item, OrderContext, Resolution, TaxRule
from quotegraph.kg.builder import build_graph, load_domain
from quotegraph.kg.resolver import resolve
from quotegraph.pricing.engine import price

MINI_PATH = Path(__file__).parent / "fixtures" / "mini_domain.yaml"
CTX_DEFAULT = OrderContext(segment="smb", deadline_days=14)


def _res(items: dict[str, int]) -> Resolution:
    return Resolution(initial_selection=items, final_items=items)


def test_g01_single_item_basic() -> None:
    # B1 qty=1 @ 40.00 = 40.00; no tier/bundle/disc/rush; svc tax 10% = 4.00; total = 44.00
    spec = load_domain(MINI_PATH)
    q = price(_res({"B1": 1}), CTX_DEFAULT, spec)
    assert q.subtotal == Decimal("40.00")
    assert q.tax_total == Decimal("4.00")
    assert q.total == Decimal("44.00")


def test_g02_tier_boundary_below() -> None:
    # A1 qty=4 (bracket=5): 4 * 100.00 = 400.00; tier 0%; tax 10% = 40.00; total = 440.00
    spec = load_domain(MINI_PATH)
    q = price(_res({"A1": 4}), CTX_DEFAULT, spec)
    assert q.lines[0].tier_discount_pct == Decimal("0")
    assert q.subtotal == Decimal("400.00")
    assert q.total == Decimal("440.00")


def test_g03_tier_boundary_exact_item_overrides_category() -> None:
    # A1 qty=5 (bracket=5): item tier 10% overrides Services 5%
    # 5 * 100.00 = 500.00; -10% = 450.00; tax 10% = 45.00; total = 495.00
    spec = load_domain(MINI_PATH)
    q = price(_res({"A1": 5}), CTX_DEFAULT, spec)
    assert q.lines[0].tier_discount_pct == Decimal("10.0")
    assert q.subtotal == Decimal("450.00")
    assert q.total == Decimal("495.00")


def test_g04_tier_boundary_above() -> None:
    # A1 qty=6: item tier 10%; 6 * 100 = 600; -10% = 540.00; tax 10% = 54.00; total = 594.00
    spec = load_domain(MINI_PATH)
    q = price(_res({"A1": 6}), CTX_DEFAULT, spec)
    assert q.subtotal == Decimal("540.00")
    assert q.total == Decimal("594.00")


def test_g05_category_tier_fallback() -> None:
    # A2 qty=5 (Services category tier 5%): 5 * 50.00 = 250.00; -5% = 237.50; tax 10% = 23.75; total = 261.25
    spec = load_domain(MINI_PATH)
    q = price(_res({"A2": 5}), CTX_DEFAULT, spec)
    assert q.lines[0].tier_discount_pct == Decimal("5.0")
    assert q.subtotal == Decimal("237.50")
    assert q.tax_total == Decimal("23.75")
    assert q.total == Decimal("261.25")


def test_g06_complete_bundle_applies_to_both() -> None:
    # A1 qty=1 (100.00, svc 10%) + A3 qty=2 (400.00, hw 20%), BUNDLES_WITH 10% on BOTH:
    # A1: 100 * 0.90 = 90.00, tax 9.00
    # A3: 400 * 0.90 = 360.00, tax 72.00
    # subtotal = 450.00, tax = 81.00, total = 531.00
    spec = load_domain(MINI_PATH)
    q = price(_res({"A1": 1, "A3": 2}), CTX_DEFAULT, spec)
    assert q.subtotal == Decimal("450.00")
    assert q.tax_total == Decimal("81.00")
    assert q.total == Decimal("531.00")


def test_g07_incomplete_bundle_no_discount() -> None:
    # A1 qty=1 alone (A3 absent): 100.00; tax 10% = 10.00; total = 110.00
    spec = load_domain(MINI_PATH)
    q = price(_res({"A1": 1}), CTX_DEFAULT, spec)
    assert q.lines[0].bundle_discount_pct == Decimal("0")
    assert q.total == Decimal("110.00")


def test_g08_multi_bundle_max_no_stacking() -> None:
    # Intentional priced conflict (A3 EXCLUDES B2): bypasses resolve() to test price() multi-bundle max rule
    # A1(1) + A3(2) + B2(1):
    # A1 in (A1,A3 @ 10%) and (A1,B2 @ 5%) -> max(10%, 5%) = 10% -> 90.00, tax 9.00
    # A3 in (A1,A3 @ 10%) -> 360.00, tax 72.00
    # B2 in (A1,B2 @ 5%) -> 80 * 0.95 = 76.00, tax 7.60
    # subtotal = 526.00, tax = 88.60, total = 614.60
    spec = load_domain(MINI_PATH)
    q = price(_res({"A1": 1, "A3": 2, "B2": 1}), CTX_DEFAULT, spec)
    assert q.subtotal == Decimal("526.00")
    assert q.tax_total == Decimal("88.60")
    assert q.total == Decimal("614.60")


def test_g09_order_discount_early_sign() -> None:
    # B1 qty=1 (40.00), early_sign 10%: disc = 4.00, net = 36.00, tax 10% = 3.60, total = 39.60
    spec = load_domain(MINI_PATH)
    ctx = OrderContext(segment="smb", deadline_days=14, early_sign=True)
    q = price(_res({"B1": 1}), ctx, spec)
    assert q.order_discount_total == Decimal("4.00")
    assert q.net_revenue == Decimal("36.00")
    assert q.total == Decimal("39.60")


def test_g10_order_discount_cap_hit() -> None:
    # A1 qty=1 (100.00), early_sign 10% + loyalty 8% = 18% -> capped at 15%:
    # disc = 15.00, net = 85.00, tax 10% = 8.50, total = 93.50
    spec = load_domain(MINI_PATH)
    ctx = OrderContext(segment="smb", deadline_days=14, early_sign=True, loyalty=True)
    q = price(_res({"A1": 1}), ctx, spec)
    assert q.order_discount_total == Decimal("15.00")
    assert q.net_revenue == Decimal("85.00")
    assert q.total == Decimal("93.50")


def test_g11_rush_surcharge_no_discount() -> None:
    # A1 qty=1 (100.00), deadline_days=3 < 7 -> rush 10%:
    # surcharge = 10.00, net = 110.00, tax 10% = 11.00, total = 121.00
    spec = load_domain(MINI_PATH)
    ctx = OrderContext(segment="smb", deadline_days=3)
    q = price(_res({"A1": 1}), ctx, spec)
    assert q.surcharge_total == Decimal("10.00")
    assert q.net_revenue == Decimal("110.00")
    assert q.tax_total == Decimal("11.00")
    assert q.total == Decimal("121.00")


def test_g12_rush_surcharge_on_discounted_subtotal_and_taxed() -> None:
    # A1 qty=1 (100.00), early_sign 10% + rush 10%:
    # disc = 10.00, discounted_subtotal = 90.00
    # surcharge = 90.00 * 10% = 9.00, net = 99.00, tax 10% = 9.90, total = 108.90
    spec = load_domain(MINI_PATH)
    ctx = OrderContext(segment="smb", deadline_days=5, early_sign=True)
    q = price(_res({"A1": 1}), ctx, spec)
    assert q.order_discount_total == Decimal("10.00")
    assert q.surcharge_total == Decimal("9.00")
    assert q.net_revenue == Decimal("99.00")
    assert q.tax_total == Decimal("9.90")
    assert q.total == Decimal("108.90")


def test_g13_mixed_tax_classes_discount_and_rush() -> None:
    # A1(1, 100.00, svc 10%) + X1(1, 25.00, hw 20%), early_sign 10% + rush 10%:
    # subtotal = 125.00; disc = 12.50 (A1: -10.00, X1: -2.50) -> 90.00, 22.50 (sum 112.50)
    # surcharge = 112.50 * 10% = 11.25 (A1: +9.00, X1: +2.25)
    # A1 net = 99.00, tax 10% = 9.90, line_total = 108.90
    # X1 net = 24.75, tax 20% = 4.95, line_total = 29.70
    # total = 138.60
    spec = load_domain(MINI_PATH)
    ctx = OrderContext(segment="smb", deadline_days=2, early_sign=True)
    q = price(_res({"A1": 1, "X1": 1}), ctx, spec)
    assert q.subtotal == Decimal("125.00")
    assert q.order_discount_total == Decimal("12.50")
    assert q.surcharge_total == Decimal("11.25")
    assert q.net_revenue == Decimal("123.75")
    assert q.tax_total == Decimal("14.85")
    assert q.total == Decimal("138.60")


def test_g14_largest_remainder_tie_break_by_item_id() -> None:
    # Two items P_A (10.10, svc 10%) and P_B (10.10, svc 10%), 5% early_sign:
    # subtotal = 20.20; order_discount_total = 20.20 * 5% = 1.01
    # Exact share = 50.5 cents each -> tie broken by item_id: P_A gets 0.51, P_B gets 0.50
    # P_A net = 9.59, tax = 0.96, total = 10.55
    # P_B net = 9.60, tax = 0.96, total = 10.56
    # quote total = 21.11
    spec = DomainSpec(
        domain="tie",
        items=[
            Item(id="P_A", name="A", description="A", category="C", unit="u", unit_price=Decimal("10.10"), unit_cost=Decimal("5.00"), tax_class="svc"),
            Item(id="P_B", name="B", description="B", category="C", unit="u", unit_price=Decimal("10.10"), unit_cost=Decimal("5.00"), tax_class="svc"),
        ],
        discount_rules=[DiscountRule(id="d5", kind="early_sign", pct=Decimal("5.0"))],
        tax_rules=[TaxRule(tax_class="svc", rate_pct=Decimal("10.0"))],
    )
    ctx = OrderContext(segment="smb", early_sign=True)
    q = price(_res({"P_A": 1, "P_B": 1}), ctx, spec)
    assert q.lines[0].item_id == "P_A"
    assert q.lines[0].allocated_order_discount == Decimal("0.51")
    assert q.lines[1].allocated_order_discount == Decimal("0.50")
    assert q.total == Decimal("21.11")


def test_g15_resolved_depth_3_chain_priced() -> None:
    # resolve({"A1": 5}) -> A1:5, A2:5, B1:2, X1:1
    # A1(5): 500 * 0.90 = 450.00, tax 10% = 45.00
    # A2(5): 250 * 0.95 = 237.50, tax 10% = 23.75
    # B1(2): 80.00, tax 10% = 8.00
    # X1(1): 25.00, tax 20% = 5.00
    # subtotal = 792.50, tax = 81.75, total = 874.25
    spec = load_domain(MINI_PATH)
    res = resolve({"A1": 5}, build_graph(spec))
    q = price(res, CTX_DEFAULT, spec)
    assert q.subtotal == Decimal("792.50")
    assert q.tax_total == Decimal("81.75")
    assert q.total == Decimal("874.25")


def test_g16_margin_below_floor_flags_needs_review() -> None:
    # A1 cost=60, price=100; early_sign 10% + loyalty 8% -> capped 15%, net=85, cost=60
    # margin = (85 - 60)/85 = 25/85 = 0.2941 (>= 0.15 -> ready)
    # With margin_floor=0.35 -> below_floor=True, status="needs_review"
    spec = load_domain(MINI_PATH)
    spec.margin_floor = Decimal("0.35")
    ctx = OrderContext(segment="smb", early_sign=True, loyalty=True)
    q = price(_res({"A1": 1}), ctx, spec)
    assert q.margin == Decimal("0.2941")
    assert q.below_floor is True
    assert q.status == "needs_review"


def test_g17_rush_boundary_deadline_6() -> None:
    # A1 qty=1 (100.00), deadline_days=6 (< 7 -> rush 10% = 10.00):
    # net = 110.00, tax 10% = 11.00, total = 121.00
    spec = load_domain(MINI_PATH)
    ctx = OrderContext(segment="smb", deadline_days=6)
    q = price(_res({"A1": 1}), ctx, spec)
    assert q.surcharge_total == Decimal("10.00")
    assert q.net_revenue == Decimal("110.00")
    assert q.total == Decimal("121.00")


def test_g18_rush_boundary_deadline_7_no_rush() -> None:
    # A1 qty=1 (100.00), deadline_days=7 (not < 7 -> 0% rush):
    # net = 100.00, tax 10% = 10.00, total = 110.00
    spec = load_domain(MINI_PATH)
    ctx = OrderContext(segment="smb", deadline_days=7)
    q = price(_res({"A1": 1}), ctx, spec)
    assert q.surcharge_total == Decimal("0.00")
    assert q.net_revenue == Decimal("100.00")
    assert q.total == Decimal("110.00")


def test_g20_oracle_no_rush_no_discount() -> None:
    # Reviewer-computed oracle: resolve({A1:5, A3:2}) -> A1:5, A3:2, A2:5, B1:2, X1:1
    # A1 500 -> 450 (item tier 10%) -> 405.00 (bundle A1-A3 10%, multiplicative)
    # A3 400 -> 360.00 (bundle); A2 250 -> 237.50 (category tier 5%); B1 80.00; X1 25.00
    # subtotal 1107.50; tax A1 40.50, A3 72.00, A2 23.75, B1 8.00, X1 5.00 = 149.25; TOTAL 1256.75
    spec = load_domain(MINI_PATH)
    res = resolve({"A1": 5, "A3": 2}, build_graph(spec))
    assert res.final_items == {"A1": 5, "A2": 5, "A3": 2, "B1": 2, "X1": 1}
    assert res.conflicts == []
    assert res.status == "ready"
    q = price(res, OrderContext(segment="smb", deadline_days=14), spec)
    assert q.subtotal == Decimal("1107.50")
    assert q.tax_total == Decimal("149.25")
    assert q.total == Decimal("1256.75")


def test_g21_oracle_cap_rush_mixed_tax() -> None:
    # Reviewer-computed oracle: resolve({A1:5, A3:2}), deadline=3, early_sign=True, loyalty=True
    # order discount: 18% capped at 15% -> 1107.50 * 0.15 = 166.125 -> 166.13
    # discount alloc: A1 60.75, A3 54.00, A2 35.63, B1 12.00, X1 3.75
    # surcharge: 941.37 * 10% = 94.137 -> 94.14; alloc: A1 34.43, A3 30.60, A2 20.19, B1 6.80, X1 2.12
    # nets: A1 378.68, A3 336.60, A2 222.06, B1 74.80, X1 23.37 (sum 1035.51)
    # tax: A1 37.87, A3 67.32, A2 22.21, B1 7.48, X1 4.67 = 139.55; TOTAL 1175.06
    spec = load_domain(MINI_PATH)
    res = resolve({"A1": 5, "A3": 2}, build_graph(spec))
    ctx = OrderContext(segment="smb", deadline_days=3, early_sign=True, loyalty=True)
    q = price(res, ctx, spec)
    by_id = {ln.item_id: ln for ln in q.lines}
    assert q.subtotal == Decimal("1107.50")
    assert q.order_discount_total == Decimal("166.13")
    assert by_id["A2"].allocated_order_discount == Decimal("35.63")
    assert q.surcharge_total == Decimal("94.14")
    assert by_id["A1"].allocated_surcharge == Decimal("34.43")
    assert by_id["A2"].allocated_surcharge == Decimal("20.19")
    assert q.net_revenue == Decimal("1035.51")
    assert q.tax_total == Decimal("139.55")
    assert q.total == Decimal("1175.06")


def test_g19_rush_boundary_deadline_none_no_rush() -> None:
    # A1 qty=1 (100.00), deadline_days=None (no rush):
    # net = 100.00, tax 10% = 10.00, total = 110.00
    spec = load_domain(MINI_PATH)
    ctx = OrderContext(segment="smb", deadline_days=None)
    q = price(_res({"A1": 1}), ctx, spec)
    assert q.surcharge_total == Decimal("0.00")
    assert q.net_revenue == Decimal("100.00")
    assert q.total == Decimal("110.00")


def test_g20_oracle_no_rush_no_discount() -> None:
    # Reviewer-computed oracle: resolve({A1:5, A3:2}) -> A1:5, A3:2, A2:5, B1:2, X1:1
    # A1 500 -> 450 (item tier 10%) -> 405.00 (bundle A1-A3 10%, multiplicative)
    # A3 400 -> 360.00 (bundle); A2 250 -> 237.50 (category tier 5%); B1 80.00; X1 25.00
    # subtotal 1107.50; tax A1 40.50, A3 72.00, A2 23.75, B1 8.00, X1 5.00 = 149.25; TOTAL 1256.75
    spec = load_domain(MINI_PATH)
    res = resolve({"A1": 5, "A3": 2}, build_graph(spec))
    assert res.final_items == {"A1": 5, "A2": 5, "A3": 2, "B1": 2, "X1": 1}
    assert res.conflicts == []
    assert res.status == "ready"
    q = price(res, OrderContext(segment="smb", deadline_days=14), spec)
    assert q.subtotal == Decimal("1107.50")
    assert q.tax_total == Decimal("149.25")
    assert q.total == Decimal("1256.75")


def test_g21_oracle_cap_rush_mixed_tax() -> None:
    # Reviewer-computed oracle: resolve({A1:5, A3:2}), deadline=3, early_sign=True, loyalty=True
    # order discount: 18% capped at 15% -> 1107.50 * 0.15 = 166.125 -> 166.13
    # discount alloc: A1 60.75, A3 54.00, A2 35.63, B1 12.00, X1 3.75
    # surcharge: 941.37 * 10% = 94.137 -> 94.14; alloc: A1 34.43, A3 30.60, A2 20.19, B1 6.80, X1 2.12
    # nets: A1 378.68, A3 336.60, A2 222.06, B1 74.80, X1 23.37 (sum 1035.51)
    # tax: A1 37.87, A3 67.32, A2 22.21, B1 7.48, X1 4.67 = 139.55; TOTAL 1175.06
    spec = load_domain(MINI_PATH)
    res = resolve({"A1": 5, "A3": 2}, build_graph(spec))
    ctx = OrderContext(segment="smb", deadline_days=3, early_sign=True, loyalty=True)
    q = price(res, ctx, spec)
    by_id = {ln.item_id: ln for ln in q.lines}
    assert q.subtotal == Decimal("1107.50")
    assert q.order_discount_total == Decimal("166.13")
    assert by_id["A2"].allocated_order_discount == Decimal("35.63")
    assert q.surcharge_total == Decimal("94.14")
    assert by_id["A1"].allocated_surcharge == Decimal("34.43")
    assert by_id["A2"].allocated_surcharge == Decimal("20.19")
    assert q.net_revenue == Decimal("1035.51")
    assert q.tax_total == Decimal("139.55")
    assert q.total == Decimal("1175.06")
