"""Selector agent: constrains LLM item choices strictly to retrieved candidates."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from quotegraph.core.llm_client import LLMClient
from quotegraph.core.schema import Candidate, Needs, SelectionResult

_PROMPT_PATH = Path(__file__).resolve().parents[1] / "prompts" / "selector.md"


def select_items(
    needs: Needs,
    candidates_by_need: list[list[Candidate]],
    client: LLMClient | Any,
    graph_context: str = "",
) -> tuple[dict[str, int], list[str]]:
    """Select item_ids from retrieved candidates per need, rejecting invented IDs."""
    if not needs.items:
        return {}, []

    system = _PROMPT_PATH.read_text(encoding="utf-8").strip()
    allowed_by_idx: dict[int, set[str]] = {}
    prompt_needs = []
    for idx, need in enumerate(needs.items):
        cands = candidates_by_need[idx] if idx < len(candidates_by_need) else []
        allowed_by_idx[idx] = {c.item_id for c in cands} | {"UNMATCHED"}
        prompt_needs.append(
            {
                "need_index": idx,
                "mention": need.mention,
                "qty": need.qty or 1,
                "candidates": [{"item_id": c.item_id, "text": c.text} for c in cands],
            }
        )

    user_parts = [f"Needs and Candidates:\n{json.dumps(prompt_needs, indent=2)}"]
    if graph_context:
        user_parts.append(f"Knowledge Graph Context (2-hop):\n{graph_context}")

    res = client.generate_json(
        system, "\n\n".join(user_parts), SelectionResult, temperature=0.0
    )

    selected: dict[str, int] = {}
    unmatched: list[str] = []
    seen_indices: set[int] = set()

    for choice in res.selections:
        idx = choice.need_index
        if idx < 0 or idx >= len(needs.items) or idx in seen_indices:
            continue
        seen_indices.add(idx)
        allowed = allowed_by_idx.get(idx, {"UNMATCHED"})
        if choice.item_id == "UNMATCHED" or choice.item_id not in allowed:
            unmatched.append(needs.items[idx].mention)
        else:
            selected[choice.item_id] = selected.get(choice.item_id, 0) + max(1, choice.qty)

    for idx, need in enumerate(needs.items):
        if idx not in seen_indices:
            unmatched.append(need.mention)

    return selected, unmatched
