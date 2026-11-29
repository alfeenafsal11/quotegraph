"""Tests for P6 episodes, edit_ops, lesson lifecycle, validators, and blocked adjustments."""

from __future__ import annotations

from decimal import Decimal
from pathlib import Path

from quotegraph.agents.adjuster_agent import validate_and_apply_adjustments
from quotegraph.agents.reflection_agent import validate_lesson
from quotegraph.core.schema import AdjustmentProposal, Lesson, Needs, OrderContext, Quote, QuoteLine
from quotegraph.kg.builder import build_graph, load_domain
from quotegraph.kg.resolver import resolve
from quotegraph.memory.episodes import EpisodeStore, compute_context_tags, compute_edit_ops
from quotegraph.memory.lessons import LessonStore, lesson_utility
from quotegraph.pricing.engine import price
from tests.test_retrieval import FakeEmbedder

MINI_PATH = Path(__file__).parent / "fixtures" / "mini_domain.yaml"


def test_edit_ops_and_context_tags() -> None:
    spec = load_domain(MINI_PATH)
    g = build_graph(spec)
    ctx = OrderContext(segment="enterprise", deadline_days=3)
    q1 = price(resolve({"B1": 1}, g), ctx, spec)
    q2 = price(resolve({"B1": 3, "A3": 2}, g), ctx, spec)

    ops = compute_edit_ops(q1, q2)
    op_types = {op.op for op in ops}
    assert "SET_QTY" in op_types
    assert "ADD_ITEM" in op_types

    tags = compute_context_tags(Needs(), q1, ctx)
    assert tags["segment"] == "enterprise"
    assert tags["deadline_bucket"] == "tight"


def test_lesson_lifecycle_promotion_utility_and_pruning() -> None:
    store = LessonStore(embedder=FakeEmbedder(), promotion_threshold=2, prune_min_trials=5, prune_min_utility=0.30)
    prop = AdjustmentProposal(
        type="add_item",
        params={"item_id": "X1", "qty": 1},
        source_lesson_id="L1",
        rationale="Add security token",
    )
    l1 = Lesson(id="L1", condition_tags={"segment": "enterprise"}, action=prop, rationale="Add security token for enterprise", status="candidate")
    saved1 = store.add_or_merge("mini_domain", l1)
    assert saved1.status == "candidate"
    assert store.retrieve("mini_domain", "segment=enterprise") == []

    # Second corroborating episode promotes to active
    l2 = Lesson(id="L2", condition_tags={"segment": "enterprise"}, action=prop, rationale="Add security token for enterprise", status="candidate")
    saved2 = store.add_or_merge("mini_domain", l2)
    assert saved2.status == "active"
    assert saved2.evidence_count == 2
    assert len(store.retrieve("mini_domain", "segment=enterprise")) == 1

    # 5 failed trials prune the lesson: u = (0 + 1) / (5 + 2) = 1/7 = 0.143 < 0.30
    for _ in range(5):
        store.record_outcome("L1", success=False)
    assert lesson_utility(saved2) < 0.30
    assert saved2.status == "pruned"
    assert store.retrieve("mini_domain", "segment=enterprise") == []


def test_lesson_validator_and_blocked_unsafe_adjustments() -> None:
    catalog_ids = {"A1", "B1", "X1"}
    bad_id = Lesson(
        id="LB",
        condition_tags={},
        action=AdjustmentProposal(type="add_item", params={"item_id": "UNKNOWN", "qty": 1}, source_lesson_id="LB", rationale="bad"),
        rationale="Episode EP-0001 had UNKNOWN",
        status="candidate",
    )
    ok, _ = validate_lesson(bad_id, catalog_ids)
    assert not ok

    # Unsafe adjustment: discount exceeding cap and unknown item
    spec = load_domain(MINI_PATH)
    g = build_graph(spec)
    res = resolve({"B1": 1}, g)
    ctx = OrderContext(segment="smb", deadline_days=14)
    proposals = [
        AdjustmentProposal(type="add_item", params={"item_id": "FAKE_ID", "qty": 1}, source_lesson_id="L1", rationale="bad item"),
        AdjustmentProposal(type="apply_discount", params={"pct": "99.0"}, source_lesson_id="L2", rationale="huge disc"),
    ]
    _, _, applied, blocked = validate_and_apply_adjustments(proposals, res, spec, g, ctx)
    assert applied == []
    assert len(blocked) == 2
