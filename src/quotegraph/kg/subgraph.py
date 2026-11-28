"""Deterministic k-hop subgraph expansion and compact LLM context formatting."""

from __future__ import annotations

import networkx as nx


def expand(graph: nx.MultiDiGraph, seeds: list[str], hops: int = 2) -> nx.MultiDiGraph:
    """Expand a deterministic k-hop undirected neighborhood around seed nodes."""
    visited: set[str] = {s for s in seeds if s in graph}
    frontier = set(visited)
    for _ in range(hops):
        next_frontier: set[str] = set()
        for node in sorted(frontier):
            for nbr in graph.successors(node):
                if nbr not in visited:
                    next_frontier.add(nbr)
            for nbr in graph.predecessors(node):
                if nbr not in visited:
                    next_frontier.add(nbr)
        visited |= next_frontier
        frontier = next_frontier
        if not frontier:
            break
    return graph.subgraph(sorted(visited)).copy()


def to_context_text(subgraph: nx.MultiDiGraph, max_tokens: int = 800) -> str:
    """Render a subgraph into a deterministic, compact text block for LLM context."""
    lines: list[str] = []

    items = sorted(
        n for n, d in subgraph.nodes(data=True) if d.get("kind") == "Item"
    )
    if items:
        lines.append("ITEMS:")
        for n in items:
            item = subgraph.nodes[n]["item"]
            lines.append(
                f"- {item.id}: {item.name} ({item.category}, {item.unit}, "
                f"min={item.min_qty}, max={item.max_qty})"
            )

    edges = sorted(
        (u, v, d.get("rel_type", k), d)
        for u, v, k, d in subgraph.edges(keys=True, data=True)
    )
    rel_lines: list[str] = []
    for u, v, rel_type, data in edges:
        if rel_type in {"REQUIRES", "EXCLUDES", "BUNDLES_WITH"}:
            rel = data.get("relation")
            extra = ""
            if rel is not None and rel_type == "REQUIRES":
                extra = f" [{rel.qty_rule}:{rel.qty}, agg={rel.aggregate}]"
            elif rel is not None and rel_type == "BUNDLES_WITH" and rel.bundle_discount_pct:
                extra = f" [bundle_discount={rel.bundle_discount_pct}%]"
            rel_lines.append(f"- {u} --{rel_type}--> {v}{extra}")
    if rel_lines:
        lines.append("RELATIONS:")
        lines.extend(rel_lines)

    tiers = sorted(
        n for n, d in subgraph.nodes(data=True) if d.get("kind") == "TierRule"
    )
    if tiers:
        lines.append("TIERS:")
        for t in tiers:
            rule = subgraph.nodes[t]["rule"]
            target = rule.item_id or f"category:{rule.category}"
            brackets = ", ".join(f"{q}+:{pct}%" for q, pct in rule.brackets)
            lines.append(f"- {target}: {brackets}")

    clauses = sorted(
        n for n, d in subgraph.nodes(data=True) if d.get("kind") == "Clause"
    )
    if clauses:
        lines.append("CLAUSES:")
        for c in clauses:
            cl = subgraph.nodes[c]["clause"]
            lines.append(f"- {cl.id} ({cl.title}): {cl.text}")

    max_chars = max_tokens * 4
    kept: list[str] = []
    current_len = 0
    for line in lines:
        added_len = len(line) + (1 if kept else 0)
        if current_len + added_len > max_chars:
            break
        kept.append(line)
        current_len += added_len
    return "\n".join(kept)
