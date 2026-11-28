"""Knowledge graph loader, builder, and structural validator."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import networkx as nx
import yaml

from quotegraph.core.schema import DomainSpec, Item


class GraphValidationError(ValueError):
    """Raised when a domain knowledge graph violates structural invariants."""


def load_domain(path: Path | str) -> DomainSpec:
    """Load a DomainSpec from a YAML/JSON file or a domain data directory."""
    p = Path(path)
    if p.is_dir():
        catalog_data = json.loads((p / "catalog.json").read_text(encoding="utf-8"))
        relations_data = json.loads((p / "relations.json").read_text(encoding="utf-8"))
        rules_data = json.loads((p / "rules.json").read_text(encoding="utf-8"))
        clauses_path = p / "clauses.json"
        clauses_data = (
            json.loads(clauses_path.read_text(encoding="utf-8"))
            if clauses_path.exists()
            else []
        )
        merged: dict[str, Any] = {
            "domain": p.name,
            "items": catalog_data,
            "relations": relations_data,
            "clauses": clauses_data,
            **rules_data,
        }
        return DomainSpec.model_validate(merged)

    raw_text = p.read_text(encoding="utf-8")
    if p.suffix.lower() in {".yaml", ".yml"}:
        data = yaml.safe_load(raw_text)
    else:
        data = json.loads(raw_text)
    return DomainSpec.model_validate(data)


def build_graph(spec: DomainSpec) -> nx.MultiDiGraph:
    """Compile a DomainSpec deterministically into a NetworkX MultiDiGraph."""
    graph = nx.MultiDiGraph()
    graph.graph["domain"] = spec.domain
    graph.graph["spec"] = spec

    items_by_id: dict[str, Item] = {}
    for item in spec.items:
        items_by_id[item.id] = item
        graph.add_node(
            item.id,
            kind="Item",
            item=item,
            category=item.category,
            min_qty=item.min_qty,
            max_qty=item.max_qty,
        )

    for rule in spec.discount_rules:
        graph.add_node(f"discount:{rule.id}", kind="DiscountRule", rule=rule)

    for tax_rule in spec.tax_rules:
        graph.add_node(f"tax:{tax_rule.tax_class}", kind="TaxRule", rule=tax_rule)

    for clause in spec.clauses:
        c_node = f"clause:{clause.id}"
        graph.add_node(c_node, kind="Clause", clause=clause)
        for target_id in clause.applies_to:
            graph.add_edge(target_id, c_node, key="GOVERNED_BY", rel_type="GOVERNED_BY")

    for idx, tier_rule in enumerate(spec.tier_rules):
        t_node = f"tier:{idx}"
        graph.add_node(t_node, kind="TierRule", rule=tier_rule)
        if tier_rule.item_id is not None:
            graph.add_edge(
                tier_rule.item_id, t_node, key="TIERS_TO", rel_type="TIERS_TO"
            )
        elif tier_rule.category is not None:
            for item in spec.items:
                if item.category == tier_rule.category:
                    graph.add_edge(
                        item.id, t_node, key="TIERS_TO", rel_type="TIERS_TO"
                    )

    for rel in spec.relations:
        graph.add_edge(rel.src, rel.dst, key=rel.type, rel_type=rel.type, relation=rel)

    return graph


def validate_graph(graph: nx.MultiDiGraph) -> None:
    """Validate structural invariants of the compiled knowledge graph."""
    item_nodes = {
        n for n, data in graph.nodes(data=True) if data.get("kind") == "Item"
    }
    item_categories = {
        graph.nodes[n]["item"].category for n in item_nodes
    }
    tax_classes = {
        data["rule"].tax_class
        for _, data in graph.nodes(data=True)
        if data.get("kind") == "TaxRule"
    }

    # 1. Item quantity bounds and tax_class coverage
    for n in sorted(item_nodes):
        item: Item = graph.nodes[n]["item"]
        if item.min_qty < 1:
            raise GraphValidationError(
                f"Invalid quantity bounds for {item.id}: min_qty ({item.min_qty}) < 1"
            )
        if item.max_qty is not None and item.min_qty > item.max_qty:
            raise GraphValidationError(
                f"Invalid quantity bounds for {item.id}: "
                f"min_qty ({item.min_qty}) > max_qty ({item.max_qty})"
            )
        if item.tax_class not in tax_classes:
            raise GraphValidationError(
                f"Missing TaxRule for tax_class '{item.tax_class}' on item '{item.id}'"
            )

    # 2. Tier brackets strictly increasing & tier item_id/category referential integrity
    for n, data in graph.nodes(data=True):
        if data.get("kind") == "TierRule":
            rule = data["rule"]
            if rule.item_id is not None and rule.item_id not in item_nodes:
                raise GraphValidationError(
                    f"Dangling reference in TierRule: item_id '{rule.item_id}' not found"
                )
            if rule.category is not None and rule.category not in item_categories:
                raise GraphValidationError(
                    f"Unknown category in TierRule: category '{rule.category}' not found"
                )
            brackets = rule.brackets
            if not brackets:
                raise GraphValidationError(
                    f"Non-increasing tier brackets in {n}: brackets cannot be empty"
                )
            for i in range(len(brackets) - 1):
                if brackets[i][0] >= brackets[i + 1][0]:
                    raise GraphValidationError(
                        f"Non-increasing tier brackets in {n}: "
                        f"{brackets[i][0]} >= {brackets[i + 1][0]}"
                    )

    # 3. Referential integrity for edges
    requires_edges: list[tuple[str, str]] = []
    excludes_edges: set[tuple[str, str]] = set()

    for u, v, key, data in graph.edges(keys=True, data=True):
        rel_type = data.get("rel_type", key)
        if rel_type in {"REQUIRES", "EXCLUDES", "BUNDLES_WITH"}:
            if u not in item_nodes:
                raise GraphValidationError(
                    f"Dangling reference in {rel_type}: source '{u}' not in catalog"
                )
            if v not in item_nodes:
                raise GraphValidationError(
                    f"Dangling reference in {rel_type}: target '{v}' not in catalog"
                )
            if rel_type == "REQUIRES":
                requires_edges.append((u, v))
            elif rel_type == "EXCLUDES":
                excludes_edges.add((u, v))
        elif rel_type == "GOVERNED_BY":
            if u not in item_nodes:
                raise GraphValidationError(
                    f"Dangling reference in GOVERNED_BY: item '{u}' not in catalog"
                )

    # 4. REQUIRES must be acyclic
    req_dg = nx.DiGraph()
    req_dg.add_nodes_from(item_nodes)
    req_dg.add_edges_from(requires_edges)
    if not nx.is_directed_acyclic_graph(req_dg):
        cycle = nx.find_cycle(req_dg)
        raise GraphValidationError(f"Cycle detected in REQUIRES graph: {cycle}")

    # 5. EXCLUDES must be symmetric and never between an item and its transitive dependency
    for u, v in sorted(excludes_edges):
        if u == v:
            raise GraphValidationError(
                f"Item excludes its own dependency (self-exclusion): {u} -> {v}"
            )
        if (v, u) not in excludes_edges:
            raise GraphValidationError(
                f"Asymmetric EXCLUDES edge: ({u}, {v}) exists without ({v}, {u})"
            )
        transitive_deps = nx.descendants(req_dg, u)
        if v in transitive_deps:
            raise GraphValidationError(
                f"Item excludes its own dependency: '{u}' transitively requires '{v}'"
            )
