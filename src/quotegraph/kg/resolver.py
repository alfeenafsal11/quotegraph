"""Deterministic transitive-closure resolver and conflict detector."""

from __future__ import annotations

import math
from collections import defaultdict

import networkx as nx

from quotegraph.core.schema import Conflict, Item, QtyViolation, Relation, Resolution


def _compute_required_qty(parent_qty: int, rel: Relation) -> int:
    if rel.qty_rule == "fixed":
        return int(math.ceil(rel.qty))
    if rel.qty_rule == "per_unit":
        return int(math.ceil(rel.qty * parent_qty))
    if rel.qty_rule == "ratio":
        if rel.qty <= 0:
            raise ValueError(f"ratio qty_rule requires qty > 0, got {rel.qty}")
        return int(math.ceil(parent_qty / rel.qty))
    raise ValueError(f"Unknown qty_rule: {rel.qty_rule}")


def resolve(selection: dict[str, int], graph: nx.MultiDiGraph) -> Resolution:
    """Compute transitive REQUIRES closure, provenance, conflicts, and qty violations."""
    item_nodes = {
        n: data["item"]
        for n, data in graph.nodes(data=True)
        if data.get("kind") == "Item"
    }

    for item_id in selection:
        if item_id not in item_nodes:
            raise ValueError(f"Unknown item_id in selection: {item_id}")

    initial = {k: int(v) for k, v in selection.items() if int(v) > 0}
    quantities: dict[str, int] = dict(initial)
    paths: dict[str, list[list[str]]] = {k: [[k]] for k in initial}

    # Pre-index REQUIRES edges
    req_out: dict[str, list[Relation]] = defaultdict(list)
    excludes_pairs: set[tuple[str, str]] = set()
    for u, v, key, data in graph.edges(keys=True, data=True):
        rel_type = data.get("rel_type", key)
        if rel_type == "REQUIRES":
            req_out[u].append(data["relation"])
        elif rel_type == "EXCLUDES":
            a, b = sorted((u, v))
            excludes_pairs.add((a, b))

    # Fixpoint transitive closure
    changed = True
    while changed:
        changed = False
        incoming_max: dict[str, list[int]] = defaultdict(list)
        incoming_sum: dict[str, list[int]] = defaultdict(list)
        new_paths: dict[str, list[list[str]]] = defaultdict(list)

        for parent_id in sorted(quantities):
            parent_qty = quantities[parent_id]
            for rel in req_out.get(parent_id, []):
                req_q = _compute_required_qty(parent_qty, rel)
                if req_q <= 0:
                    continue
                if rel.aggregate == "sum":
                    incoming_sum[rel.dst].append(req_q)
                else:
                    incoming_max[rel.dst].append(req_q)
                for p in paths.get(parent_id, [[parent_id]]):
                    cand_path = p + [rel.dst]
                    if cand_path not in new_paths[rel.dst]:
                        new_paths[rel.dst].append(cand_path)

        all_targets = sorted(set(incoming_max) | set(incoming_sum))
        for dst in all_targets:
            max_part = max(incoming_max[dst]) if incoming_max[dst] else 0
            sum_part = sum(incoming_sum[dst]) if incoming_sum[dst] else 0
            req_total = max_part + sum_part
            target_qty = max(initial.get(dst, 0), req_total)
            if quantities.get(dst, 0) != target_qty:
                quantities[dst] = target_qty
                changed = True
            for p in new_paths[dst]:
                if p not in paths.get(dst, []):
                    paths.setdefault(dst, []).append(p)

    # Provenance for auto-added (or closure-augmented) items
    added_because: dict[str, list[list[str]]] = {}
    for item_id in sorted(quantities):
        dep_paths = [p for p in paths.get(item_id, []) if len(p) > 1]
        if dep_paths:
            added_because[item_id] = sorted(dep_paths)

    # Detect EXCLUDES conflicts (never silently resolve)
    conflicts: list[Conflict] = []
    present = sorted(quantities)
    for i, a in enumerate(present):
        for b in present[i + 1 :]:
            if (a, b) in excludes_pairs:
                conflicts.append(
                    Conflict(
                        item_a=a,
                        item_b=b,
                        reason=f"{a} and {b} are mutually exclusive",
                        options=[f"Remove {a}", f"Remove {b}"],
                    )
                )

    # Detect min/max quantity violations (never clamp)
    violations: list[QtyViolation] = []
    for item_id in present:
        qty = quantities[item_id]
        item: Item = item_nodes[item_id]
        if qty < item.min_qty:
            violations.append(
                QtyViolation(
                    item_id=item_id,
                    qty=qty,
                    min_qty=item.min_qty,
                    max_qty=item.max_qty,
                    reason=f"{item_id} qty {qty} is below min_qty {item.min_qty}",
                )
            )
        elif item.max_qty is not None and qty > item.max_qty:
            violations.append(
                QtyViolation(
                    item_id=item_id,
                    qty=qty,
                    min_qty=item.min_qty,
                    max_qty=item.max_qty,
                    reason=f"{item_id} qty {qty} exceeds max_qty {item.max_qty}",
                )
            )

    status = "needs_review" if (conflicts or violations) else "ready"
    return Resolution(
        initial_selection=initial,
        final_items={k: quantities[k] for k in sorted(quantities)},
        added_because=added_because,
        conflicts=conflicts,
        violations=violations,
        status=status,
    )
