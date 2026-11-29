"""End-to-end pipeline tests for arms A0-A4 using FakeLLM."""

from __future__ import annotations

from pathlib import Path

from quotegraph.core.schema import DraftProposalText, ExtractedItem, Needs, OrderContext, SelectedItem, SelectionResult
from quotegraph.ingest.parser import parse_text
from quotegraph.kg.builder import build_graph, load_domain
from quotegraph.pipeline import NaiveQuoteOutput, run_pipeline
from quotegraph.retrieval.index import DomainIndex
from quotegraph.retrieval.retriever import Retriever
from tests.fakes import FakeLLM
from tests.test_retrieval import FakeEmbedder, FakeReranker

MINI_PATH = Path(__file__).parent / "fixtures" / "mini_domain.yaml"


def test_pipeline_a4_invokes_closure_and_detects_conflict() -> None:
    spec = load_domain(MINI_PATH)
    graph = build_graph(spec)
    idx = DomainIndex(spec, embedder=FakeEmbedder(), chroma_dir=None)
    ret = Retriever(idx, reranker=FakeReranker(), dense_top_k=5, bm25_top_k=5, rrf_top_k=5)

    # Gold mode with A1:5 -> closure adds A2:5, B1:2, X1:1
    fake = FakeLLM(
        responses=[
            DraftProposalText(
                subject="Quote",
                email_body="Total is 874.25 USD.",
                proposal_summary="Subtotal 792.50, tax 81.75, total 874.25.",
            )
        ]
    )
    res = run_pipeline(
        parsed=parse_text("Need 5 Core Implementation sprints."),
        spec=spec,
        graph=graph,
        retriever=ret,
        client=fake,
        order_ctx=OrderContext(segment="smb", deadline_days=14),
        arm="A4",
        seed_mode="gold",
        gold_items={"A1": 5},
    )
    assert res.resolution is not None
    assert res.resolution.final_items == {"A1": 5, "A2": 5, "B1": 2, "X1": 1}
    assert res.quote is not None
    assert str(res.quote.total) == "874.25"
    assert res.faithfulness_ok is True

    # Conflict detection: A3 EXCLUDES B2
    res_conf = run_pipeline(
        parsed=parse_text("Need A3 and B2."),
        spec=spec,
        graph=graph,
        retriever=ret,
        client=FakeLLM(),
        order_ctx=OrderContext(segment="smb", deadline_days=14),
        arm="A4",
        seed_mode="gold",
        gold_items={"A3": 2, "B2": 1},
        run_writer=False,
    )
    assert res_conf.status == "needs_review"
    assert res_conf.resolution is not None and len(res_conf.resolution.conflicts) == 1


def test_pipeline_e2e_a0_vs_a4() -> None:
    spec = load_domain(MINI_PATH)
    graph = build_graph(spec)
    idx = DomainIndex(spec, embedder=FakeEmbedder(), chroma_dir=None)
    ret = Retriever(idx, reranker=FakeReranker(), dense_top_k=5, bm25_top_k=5, rrf_top_k=5)

    # A0: extract -> naive_quote (LLM computes wrong total 999.00)
    fake_a0 = FakeLLM(
        responses=[
            Needs(items=[ExtractedItem(mention="Support Retainer", qty=1)]),
            NaiveQuoteOutput(selections=[SelectedItem(need_index=0, item_id="B1", qty=1)], estimated_total="999.00"),
        ]
    )
    res_a0 = run_pipeline(
        parsed=parse_text("1 Support Retainer"),
        spec=spec,
        graph=graph,
        retriever=ret,
        client=fake_a0,
        order_ctx=OrderContext(segment="smb", deadline_days=14),
        arm="A0",
        seed_mode="e2e",
        run_writer=False,
    )
    assert str(res_a0.quote.total) == "999.00"  # type: ignore[union-attr]

    # A4: extract -> selector -> closure -> Python price (44.00)
    fake_a4 = FakeLLM(
        responses=[
            Needs(items=[ExtractedItem(mention="Support Retainer", qty=1)]),
            SelectionResult(selections=[SelectedItem(need_index=0, item_id="B1", qty=1)]),
        ]
    )
    res_a4 = run_pipeline(
        parsed=parse_text("1 Support Retainer"),
        spec=spec,
        graph=graph,
        retriever=ret,
        client=fake_a4,
        order_ctx=OrderContext(segment="smb", deadline_days=14),
        arm="A4",
        seed_mode="e2e",
        run_writer=False,
    )
    assert res_a4.quote is not None
    assert res_a4.resolution is not None
    assert res_a4.resolution.final_items == {"B1": 1, "X1": 1}
    assert str(res_a4.quote.total) == "74.00"


def test_pipeline_a0_dirty_estimated_total_strings() -> None:
    from decimal import Decimal

    spec = load_domain(MINI_PATH)
    graph = build_graph(spec)
    idx = DomainIndex(spec, embedder=FakeEmbedder(), chroma_dir=None)
    ret = Retriever(idx, reranker=FakeReranker(), dense_top_k=5, bm25_top_k=5, rrf_top_k=5)

    for raw_tot, expected in [("$1,250.50 USD", Decimal("1250.50")), ("N/A", Decimal("0"))]:
        fake = FakeLLM(
            responses=[
                Needs(items=[ExtractedItem(mention="Support Retainer", qty=1)]),
                NaiveQuoteOutput(
                    selections=[SelectedItem(need_index=0, item_id="B1", qty=1)],
                    estimated_total=raw_tot,
                ),
            ]
        )
        res = run_pipeline(
            parsed=parse_text("1 Support Retainer"),
            spec=spec,
            graph=graph,
            retriever=ret,
            client=fake,
            order_ctx=OrderContext(segment="smb", deadline_days=14),
            arm="A0",
            seed_mode="e2e",
            run_writer=False,
        )
        assert res.quote is not None
        assert res.quote.total == expected
