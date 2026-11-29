"""Reciprocal Rank Fusion (RRF)."""

from __future__ import annotations

from collections import defaultdict


def reciprocal_rank_fusion(
    ranked_lists: list[list[str]],
    k: int = 60,
) -> list[tuple[str, float]]:
    """Fuse ranked ID lists via RRF (sum 1 / (k + rank)), ties broken by ID ascending."""
    scores: dict[str, float] = defaultdict(float)
    for rlist in ranked_lists:
        for rank_idx, doc_id in enumerate(rlist, start=1):
            scores[doc_id] += 1.0 / (k + rank_idx)
    return sorted(scores.items(), key=lambda pair: (-pair[1], pair[0]))
