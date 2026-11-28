"""Tests for KG loader, builder, structural validators, and subgraph expansion."""

from __future__ import annotations

from decimal import Decimal
from pathlib import Path

import pytest

from quotegraph.core.schema import Clause, DomainSpec, Item, Relation, TaxRule, TierRule
from quotegraph.kg.builder import GraphValidationError, build_graph, load_domain, validate_graph
from quotegraph.kg.subgraph import expand, to_context_text

MINI_PATH = Path(__file__).parent / "fixtures" / "mini_domain.yaml"


def _base_spec() -> DomainSpec:
    return DomainSpec(
        domain="test_broken",
        items=[
            Item(
                id="I1",
                name="Item 1",
                description="D1",
                category="Cat",
                unit="u",
                unit_price=Decimal("10.00"),
                unit_cost=Decimal("5.00"),
                tax_class="std",
            ),
            Item(
                id="I2",
                name="Item 2",
                description="D2",
                category="Cat",
                unit="u",
                unit_price=Decimal("20.00"),
                unit_cost=Decimal("10.00"),
                tax_class="std",
            ),
        ],
        tax_rules=[TaxRule(tax_class="std", rate_pct=Decimal("10.0"))],
    )


def test_load_and_validate_mini_domain() -> None:
    spec = load_domain(MINI_PATH)
    graph = build_graph(spec)
    validate_graph(graph)
    assert graph.graph["domain"] == "mini_domain"


def test_validate_rejects_cycle() -> None:
    spec = _base_spec()
    spec.relations = [
        Relation(type="REQUIRES", src="I1", dst="I2"),
        Relation(type="REQUIRES", src="I2", dst="I1"),
    ]
    with pytest.raises(GraphValidationError, match="Cycle detected in REQUIRES"):
        validate_graph(build_graph(spec))


def test_validate_rejects_dangling_reference() -> None:
    spec = _base_spec()
    spec.relations = [Relation(type="REQUIRES", src="I1", dst="MISSING")]
    with pytest.raises(GraphValidationError, match="Dangling reference"):
        validate_graph(build_graph(spec))


def test_validate_rejects_asymmetric_excludes() -> None:
    spec = _base_spec()
    spec.relations = [Relation(type="EXCLUDES", src="I1", dst="I2")]
    with pytest.raises(GraphValidationError, match="Asymmetric EXCLUDES"):
        validate_graph(build_graph(spec))


def test_validate_rejects_item_excludes_own_dependency() -> None:
    spec = _base_spec()
    spec.relations = [
        Relation(type="REQUIRES", src="I1", dst="I2"),
        Relation(type="EXCLUDES", src="I1", dst="I2"),
        Relation(type="EXCLUDES", src="I2", dst="I1"),
    ]
    with pytest.raises(GraphValidationError, match="Item excludes its own dependency"):
        validate_graph(build_graph(spec))


def test_validate_rejects_non_increasing_tier_brackets() -> None:
    spec = _base_spec()
    spec.tier_rules = [
        TierRule(
            item_id="I1",
            brackets=[(10, Decimal("5.0")), (10, Decimal("10.0"))],
        )
    ]
    with pytest.raises(GraphValidationError, match="Non-increasing tier brackets"):
        validate_graph(build_graph(spec))


def test_validate_rejects_min_qty_gt_max_qty() -> None:
    spec = _base_spec()
    spec.items[0].min_qty = 5
    spec.items[0].max_qty = 3
    with pytest.raises(GraphValidationError, match="Invalid quantity bounds"):
        validate_graph(build_graph(spec))


def test_subgraph_expand_and_context_deterministic() -> None:
    spec = load_domain(MINI_PATH)
    graph = build_graph(spec)
    sub1 = expand(graph, ["A1"], hops=2)
    sub2 = expand(graph, ["A1"], hops=2)
    txt1 = to_context_text(sub1, max_tokens=800)
    txt2 = to_context_text(sub2, max_tokens=800)
    assert txt1 == txt2
    assert "A1" in txt1 and "A2" in txt1 and "B1" in txt1
    assert "C1" in txt1


def test_subgraph_expand_hops_1_vs_2() -> None:
    spec = load_domain(MINI_PATH)
    graph = build_graph(spec)
    sub1 = expand(graph, ["A1"], hops=1)
    sub2 = expand(graph, ["A1"], hops=2)
    items_1 = {n for n, d in sub1.nodes(data=True) if d.get("kind") == "Item"}
    items_2 = {n for n, d in sub2.nodes(data=True) if d.get("kind") == "Item"}
    # Hop 1 from A1 reaches A2, A3, B2; Hop 2 additionally reaches B1 (via A2)
    assert "B1" not in items_1
    assert "B1" in items_2
    assert items_1.issubset(items_2)


def test_subgraph_to_context_text_truncation_never_cuts_mid_record() -> None:
    spec = load_domain(MINI_PATH)
    graph = build_graph(spec)
    sub = expand(graph, ["A1"], hops=2)
    full_lines = to_context_text(sub, max_tokens=800).splitlines()
    truncated = to_context_text(sub, max_tokens=40)
    assert len(truncated) <= 40 * 4
    trunc_lines = truncated.splitlines()
    assert len(trunc_lines) < len(full_lines)
    assert trunc_lines == full_lines[: len(trunc_lines)]
    assert truncated == to_context_text(sub, max_tokens=40)


def test_validate_rejects_missing_tax_class() -> None:
    spec = _base_spec()
    spec.items[0].tax_class = "unconfigured_tax"
    with pytest.raises(GraphValidationError, match="Missing TaxRule for tax_class"):
        validate_graph(build_graph(spec))


def test_validate_rejects_unknown_tier_item_or_category() -> None:
    spec1 = _base_spec()
    spec1.tier_rules = [TierRule(item_id="NO_SUCH_ITEM", brackets=[(5, Decimal("5.0"))])]
    with pytest.raises(GraphValidationError, match="Dangling reference in TierRule"):
        validate_graph(build_graph(spec1))

    spec2 = _base_spec()
    spec2.tier_rules = [TierRule(category="NO_SUCH_CAT", brackets=[(5, Decimal("5.0"))])]
    with pytest.raises(GraphValidationError, match="Unknown category in TierRule"):
        validate_graph(build_graph(spec2))


def test_validate_rejects_unknown_clause_applies_to() -> None:
    spec = _base_spec()
    spec.clauses = [
        Clause(id="C_BAD", title="Bad", text="Text", applies_to=["NO_SUCH_ITEM"])
    ]
    with pytest.raises(GraphValidationError, match="Dangling reference in GOVERNED_BY"):
        validate_graph(build_graph(spec))


def test_load_domain_directory_round_trip(tmp_path: Path) -> None:
    import json
    from quotegraph.core.schema import OrderContext
    from quotegraph.kg.resolver import resolve
    from quotegraph.pricing.engine import price

    yaml_spec = load_domain(MINI_PATH)
    dom_dir = tmp_path / "mini_domain"
    dom_dir.mkdir()
    dumped = yaml_spec.model_dump(mode="json")

    (dom_dir / "catalog.json").write_text(json.dumps(dumped["items"], indent=2), encoding="utf-8")
    (dom_dir / "relations.json").write_text(json.dumps(dumped["relations"], indent=2), encoding="utf-8")
    (dom_dir / "clauses.json").write_text(json.dumps(dumped["clauses"], indent=2), encoding="utf-8")
    rules_payload = {
        "currency": dumped["currency"],
        "tier_rules": dumped["tier_rules"],
        "discount_rules": dumped["discount_rules"],
        "tax_rules": dumped["tax_rules"],
        "max_order_discount_pct": dumped["max_order_discount_pct"],
        "rush_deadline_days": dumped["rush_deadline_days"],
        "rush_surcharge_pct": dumped["rush_surcharge_pct"],
        "margin_floor": dumped["margin_floor"],
    }
    (dom_dir / "rules.json").write_text(json.dumps(rules_payload, indent=2), encoding="utf-8")

    dir_spec = load_domain(dom_dir)
    assert dir_spec == yaml_spec

    ctx = OrderContext(segment="smb", deadline_days=3, early_sign=True)
    q_yaml = price(resolve({"A1": 5, "A3": 2}, build_graph(yaml_spec)), ctx, yaml_spec)
    q_dir = price(resolve({"A1": 5, "A3": 2}, build_graph(dir_spec)), ctx, dir_spec)
    assert q_dir == q_yaml
