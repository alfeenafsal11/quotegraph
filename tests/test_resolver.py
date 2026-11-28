"""Tests for deterministic transitive-closure resolver and conflict detection."""

from __future__ import annotations

from decimal import Decimal
from pathlib import Path

from quotegraph.core.schema import DomainSpec, Item, Relation, TaxRule
from quotegraph.kg.builder import build_graph, load_domain, validate_graph
from quotegraph.kg.resolver import resolve

MINI_PATH = Path(__file__).parent / "fixtures" / "mini_domain.yaml"


def test_depth_3_chain_and_provenance() -> None:
    graph = build_graph(load_domain(MINI_PATH))
    res = resolve({"A1": 5}, graph)
    # A1(5) -> A2(5, per_unit) -> B1(ceil(5/4)=2, ratio=4) -> X1(1, fixed)
    assert res.final_items == {"A1": 5, "A2": 5, "B1": 2, "X1": 1}
    assert res.status == "ready"
    assert ["A1", "A2"] in res.added_because["A2"]
    assert ["A1", "A2", "B1"] in res.added_because["B1"]
    assert ["A1", "A2", "B1", "X1"] in res.added_because["X1"]


def test_ratio_qty_ceil() -> None:
    graph = build_graph(load_domain(MINI_PATH))
    res_exact = resolve({"A2": 4}, graph)
    assert res_exact.final_items["B1"] == 1
    res_ceil = resolve({"A2": 5}, graph)
    assert res_ceil.final_items["B1"] == 2


def test_multi_parent_aggregate_max_and_sum() -> None:
    items = [
        Item(
            id=i,
            name=i,
            description=i,
            category="C",
            unit="u",
            unit_price=Decimal("10"),
            unit_cost=Decimal("5"),
            tax_class="t",
        )
        for i in ["P1", "P2", "D_MAX", "D_SUM"]
    ]
    rels = [
        Relation(type="REQUIRES", src="P1", dst="D_MAX", qty_rule="fixed", qty=2, aggregate="max"),
        Relation(type="REQUIRES", src="P2", dst="D_MAX", qty_rule="fixed", qty=5, aggregate="max"),
        Relation(type="REQUIRES", src="P1", dst="D_SUM", qty_rule="fixed", qty=2, aggregate="sum"),
        Relation(type="REQUIRES", src="P2", dst="D_SUM", qty_rule="fixed", qty=5, aggregate="sum"),
    ]
    graph = build_graph(
        DomainSpec(
            domain="agg",
            items=items,
            relations=rels,
            tax_rules=[TaxRule(tax_class="t", rate_pct=Decimal("0"))],
        )
    )
    validate_graph(graph)
    res = resolve({"P1": 1, "P2": 1}, graph)
    assert res.final_items["D_MAX"] == 5
    assert res.final_items["D_SUM"] == 7


def test_excludes_conflict_returns_needs_review() -> None:
    graph = build_graph(load_domain(MINI_PATH))
    res = resolve({"A3": 2, "B2": 1}, graph)
    assert res.status == "needs_review"
    assert len(res.conflicts) == 1
    assert {res.conflicts[0].item_a, res.conflicts[0].item_b} == {"A3", "B2"}


def test_qty_violations_never_clamped() -> None:
    graph = build_graph(load_domain(MINI_PATH))
    # A3 has min_qty=2, max_qty=10
    res_low = resolve({"A3": 1}, graph)
    assert res_low.final_items["A3"] == 1
    assert res_low.status == "needs_review"
    assert len(res_low.violations) == 1
    assert res_low.violations[0].item_id == "A3"

    res_high = resolve({"A3": 12}, graph)
    assert res_high.final_items["A3"] == 12
    assert res_high.status == "needs_review"
    assert len(res_high.violations) == 1


def test_closure_idempotent_and_superset() -> None:
    graph = build_graph(load_domain(MINI_PATH))
    r1 = resolve({"A1": 3}, graph)
    r2 = resolve(r1.final_items, graph)
    assert r1.final_items == r2.final_items
    assert set(r1.initial_selection).issubset(set(r1.final_items))
