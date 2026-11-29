"""Data quality and gold-recomputation validators for all 3 synthetic domains."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from quotegraph.core.schema import OrderContext
from quotegraph.kg.builder import build_graph, load_domain, validate_graph
from quotegraph.kg.resolver import resolve
from quotegraph.pricing.engine import price

DOMAINS = ["it_agency", "machinery", "events"]


@pytest.mark.parametrize("domain", DOMAINS)
def test_domain_catalog_and_requests_valid(domain: str) -> None:
    dom_dir = Path("data/synthetic") / domain
    assert dom_dir.exists(), f"Missing synthetic domain directory: {dom_dir}"

    spec = load_domain(dom_dir)
    graph = build_graph(spec)
    validate_graph(graph)

    # Structural targets
    assert len(spec.items) == 100
    assert len({it.id for it in spec.items}) == 100
    assert len({it.name for it in spec.items}) == 100

    req_edges = [r for r in spec.relations if r.type == "REQUIRES"]
    excl_edges = [r for r in spec.relations if r.type == "EXCLUDES"]
    bundle_edges = [r for r in spec.relations if r.type == "BUNDLES_WITH"]
    assert len(req_edges) >= 35
    assert 12 <= len(excl_edges) // 2 <= 15
    assert 8 <= len(bundle_edges) <= 10
    assert len(spec.tier_rules) >= 35
    assert 10 <= len(spec.clauses) <= 15

    # Requests validation
    req_path = dom_dir / "requests.jsonl"
    assert req_path.exists()
    records = [
        json.loads(line)
        for line in req_path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    assert len(records) == 150

    splits = [r["split"] for r in records]
    assert splits.count("stream_train") == 60
    assert splits.count("dev") == 30
    assert splits.count("test") == 60

    depth_ge2 = sum(1 for r in records if r["gold"]["depth"] >= 2)
    excl_traps = sum(1 for r in records if r["gold"]["has_exclusion_trap"])
    bundle_or_tier = sum(
        1
        for r in records
        if any(
            ln["bundle_discount_pct"] != "0" or ln["tier_discount_pct"] != "0"
            for ln in r["gold"]["quote"]["lines"]
        )
    )
    assert depth_ge2 / len(records) >= 0.30
    assert bundle_or_tier / len(records) >= 0.15
    assert excl_traps / len(records) >= 0.10

    # D-005: dev (30) + test (60) fully rendered; stream_train >= 8 rendered few-shot rows
    dev_rendered = [r for r in records if r["split"] == "dev" and r["text"] is not None]
    test_rendered = [r for r in records if r["split"] == "test" and r["text"] is not None]
    train_rendered = [r for r in records if r["split"] == "stream_train" and r["text"] is not None]
    assert len(dev_rendered) == 30
    assert len(test_rendered) == 60
    assert len(train_rendered) >= 8

    # Verbatim mentions (where text exists), PDFs, and exact gold quote recomputation
    for rec in records:
        text = rec["text"]
        if text is not None:
            for g_item in rec["gold"]["items"]:
                assert g_item["mention"] is not None and g_item["mention"] in text, (
                    f"{rec['id']}: mention {g_item['mention']!r} not verbatim in text"
                )
            if rec["style"] == "pdf_table":
                assert rec["pdf"] is not None
                pdf_file = dom_dir / rec["pdf"]
                assert pdf_file.exists() and pdf_file.stat().st_size > 0

        sel = {g["item_id"]: g["qty"] for g in rec["gold"]["items"]}
        re_res = resolve(sel, graph)
        assert re_res.final_items == rec["gold"]["final_items"]

        ctx = OrderContext.model_validate(rec["context"])
        re_quote = price(re_res, ctx, spec).model_dump(mode="json")
        assert re_quote == rec["gold"]["quote"], f"{rec['id']}: gold quote mismatch"
