"""Faithfulness tamper tests and writer isolation checks (P5)."""

from __future__ import annotations

from pathlib import Path

from quotegraph.agents.writer_agent import check_numeric_faithfulness, write_proposal
from quotegraph.core.schema import DraftProposalText, OrderContext
from quotegraph.kg.builder import build_graph, load_domain
from quotegraph.kg.resolver import resolve
from quotegraph.pricing.engine import price
from tests.fakes import FakeLLM

MINI_PATH = Path(__file__).parent / "fixtures" / "mini_domain.yaml"


def test_tamper_detection_catches_100_pct_injected_numbers() -> None:
    spec = load_domain(MINI_PATH)
    res = resolve({"B1": 1}, build_graph(spec))
    quote = price(res, OrderContext(segment="smb", deadline_days=14), spec)
    clauses = spec.clauses

    tampered_numbers = ["999.99", "12345", "18.5%", "42.00", "777"]
    for bad_num in tampered_numbers:
        text = f"Your quote total is {quote.total} with a special fee of {bad_num}."
        violations = check_numeric_faithfulness(text, quote, clauses)
        assert bad_num.rstrip("%") in [v.rstrip("%") for v in violations], (
            f"Failed to catch tampered number {bad_num}"
        )


def test_writer_regenerates_on_unfaithful_draft_and_succeeds() -> None:
    spec = load_domain(MINI_PATH)
    res = resolve({"B1": 1}, build_graph(spec))
    quote = price(res, OrderContext(segment="smb", deadline_days=14), spec)

    fake = FakeLLM(
        responses=[
            DraftProposalText(
                subject="Quote",
                email_body="Total is 999.99 USD.",
                proposal_summary="Summary 999.99",
            ),
            DraftProposalText(
                subject="Quote",
                email_body=f"Total is {quote.total} USD (subtotal {quote.subtotal}, tax {quote.tax_total}).",
                proposal_summary=f"Support Retainer x {quote.lines[0].qty}: {quote.total}",
            ),
        ]
    )
    draft, ok, violations = write_proposal(quote, spec.clauses, fake, max_retries=2)
    assert ok is True
    assert violations == []
    assert fake.counters.live_calls == 2
    assert "999.99" not in draft.email_body


def test_writer_never_receives_raw_catalog_prices() -> None:
    spec = load_domain(MINI_PATH)
    # Quote only includes B1 (40.00), NOT A3 (200.00) or A1 (100.00)
    res = resolve({"B1": 1}, build_graph(spec))
    quote = price(res, OrderContext(segment="smb", deadline_days=14), spec)
    fake = FakeLLM(
        responses=[
            DraftProposalText(
                subject="Quote",
                email_body=f"Total is {quote.total}.",
                proposal_summary=f"Subtotal {quote.subtotal}.",
            )
        ]
    )
    write_proposal(quote, [], fake)
    prompt_sent = fake.calls[0]["user"]
    assert "200.00" not in prompt_sent
    assert "Dedicated Appliance" not in prompt_sent
