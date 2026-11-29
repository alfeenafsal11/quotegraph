"""Tests for P7 (PDF export + episode logging) and P8 (bounded negotiation zero floor violations)."""

from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path

import pymupdf

from quotegraph.agents.negotiation_agent import (
    ConcessionStep,
    NegotiationReply,
    ObjectionClassification,
    negotiate_counter,
    select_bounded_concession,
)
from quotegraph.core.schema import DraftProposalText, Episode, Needs, OrderContext
from quotegraph.kg.builder import build_graph, load_domain
from quotegraph.kg.resolver import resolve
from quotegraph.memory.episodes import EpisodeStore, compute_context_tags, compute_edit_ops
from quotegraph.pricing.engine import price
from quotegraph.pricing.pdf_export import render_quote_pdf
from tests.fakes import FakeLLM

MINI_PATH = Path(__file__).parent / "fixtures" / "mini_domain.yaml"


def test_p7_pdf_totals_equal_quote_json_and_episode_logged(tmp_path: Path) -> None:
    spec = load_domain(MINI_PATH)
    graph = build_graph(spec)
    ctx = OrderContext(segment="smb", deadline_days=14)
    draft_q = price(resolve({"A1": 4}, graph), ctx, spec)
    approved_q = price(resolve({"A1": 5}, graph), ctx, spec)

    proposal = DraftProposalText(
        subject="Quote for Core Implementation",
        email_body=f"Total is {approved_q.total} USD.",
        proposal_summary="Core Implementation proposal.",
        cited_clause_ids=["C1"],
    )
    pdf_path = render_quote_pdf(approved_q, proposal, spec.clauses, tmp_path / "prop.pdf")
    assert pdf_path.exists()

    doc = pymupdf.open(str(pdf_path))
    pdf_text = "\n".join(page.get_text("text") for page in doc)
    doc.close()
    assert str(approved_q.total) in pdf_text
    assert str(approved_q.subtotal) in pdf_text

    ep_store = EpisodeStore(tmp_path / "ep.sqlite")
    ops = compute_edit_ops(draft_q, approved_q)
    assert any(op.op == "SET_QTY" and op.target == "A1" for op in ops)
    ep = Episode(
        id="EP-P7-001",
        domain="mini_domain",
        request_id="R-001",
        needs=Needs(),
        context_tags=compute_context_tags(Needs(), draft_q, ctx),
        draft_quote=draft_q,
        approved_quote=approved_q,
        edit_ops=ops,
        outcome="Won",
        ts=datetime.now(timezone.utc).isoformat(),
    )
    ep_store.save(ep)
    assert ep_store.count("mini_domain") == 1
    ep_store.close()


def test_p8_bounded_negotiation_zero_floor_violations() -> None:
    spec = load_domain(MINI_PATH)
    graph = build_graph(spec)
    res = resolve({"A1": 1}, graph)
    ctx = OrderContext(segment="smb", deadline_days=14)
    ladder = [
        ConcessionStep(kind="discount", value="early_sign", description="10% early sign"),
        ConcessionStep(kind="onboarding_waiver", value="loyalty", description="8% loyalty"),
    ]

    # Sweep floor margins from 0.10 to 0.50: bounded negotiation NEVER violates floor
    for floor_pct in range(10, 55, 5):
        floor = Decimal(floor_pct) / Decimal("100")
        q, step, escalated = select_bounded_concession(res, ctx, spec, ladder, floor)
        if not escalated:
            assert q.margin >= floor
        else:
            # Escalated when no concession meets floor
            assert step is None

    # Full negotiate_counter with FakeLLM
    fake = FakeLLM(
        responses=[
            ObjectionClassification(category="price", rationale="Client asked for 10% off"),
            NegotiationReply(reply_text="We can offer 10% early sign; total is 215.10 USD."),
        ]
    )
    obj, new_q, step, escalated, reply = negotiate_counter(
        "Too expensive, can you do 10% off?",
        res,
        ctx,
        spec,
        ladder,
        Decimal("0.15"),
        fake,
    )
    assert obj.category == "price"
    assert not escalated
    assert new_q.margin >= Decimal("0.15")
    assert str(new_q.total) in reply
