"""Unit tests for v1.4 completion additions: --template-render, E4 loop, make_tables."""

from __future__ import annotations

import json
import random
from pathlib import Path

from quotegraph.core.schema import DraftProposalText, OrderContext
from quotegraph.kg.builder import load_domain
from scripts.eval_pipeline import evaluate_e4
from scripts.generate_requests import _render_request_template
from scripts.make_tables import generate_all_tables
from tests.fakes import FakeLLM

MINI_PATH = Path(__file__).parent / "fixtures" / "mini_domain.yaml"


def test_template_render_all_5_styles_verbatim_mentions() -> None:
    spec = load_domain(MINI_PATH)
    items_by_id = {it.id: it for it in spec.items}
    sel = {"A1": 3, "B1": 2}
    ctx = OrderContext(segment="smb", deadline_days=10)
    rng = random.Random(42)

    for style in ("clean_email", "casual_email", "noisy_thread", "bullet_list", "pdf_table"):
        text, mentions = _render_request_template(
            "mini_domain", style, sel, ctx, items_by_id, rng
        )
        assert "[Name]" not in text
        assert "10 days" in text
        for iid in sel:
            assert mentions[iid] in text


def test_e4_faithfulness_loop_with_fake_llm(tmp_path: Path, monkeypatch) -> None:
    # Create a tiny synthetic domain directory with 1 rendered test request
    spec = load_domain(MINI_PATH)
    dom_dir = tmp_path / "data" / "synthetic" / "mini_domain"
    dom_dir.mkdir(parents=True)
    dumped = spec.model_dump(mode="json")
    (dom_dir / "catalog.json").write_text(json.dumps(dumped["items"]), encoding="utf-8")
    (dom_dir / "relations.json").write_text(json.dumps(dumped["relations"]), encoding="utf-8")
    (dom_dir / "clauses.json").write_text(json.dumps(dumped["clauses"]), encoding="utf-8")
    (dom_dir / "rules.json").write_text(
        json.dumps(
            {
                "currency": dumped["currency"],
                "tier_rules": dumped["tier_rules"],
                "discount_rules": dumped["discount_rules"],
                "tax_rules": dumped["tax_rules"],
                "max_order_discount_pct": dumped["max_order_discount_pct"],
                "rush_deadline_days": dumped["rush_deadline_days"],
                "rush_surcharge_pct": dumped["rush_surcharge_pct"],
                "margin_floor": dumped["margin_floor"],
            }
        ),
        encoding="utf-8",
    )
    req_row = {
        "id": "M-R-0001",
        "split": "test",
        "style": "clean_email",
        "text": "Need 1 Support Retainer.",
        "pdf": None,
        "context": {"segment": "smb", "deadline_days": 14, "early_sign": False, "loyalty": False, "currency": "USD"},
        "gold": {"items": [{"item_id": "B1", "qty": 1, "mention": "Support Retainer"}]},
    }
    (dom_dir / "requests.jsonl").write_text(json.dumps(req_row) + "\n", encoding="utf-8")

    monkeypatch.chdir(tmp_path)
    # First call (max_retries=0) emits unverified 999.99; second call (retry) emits verified 44.00
    fake = FakeLLM(
        responses=[
            DraftProposalText(
                subject="Quote",
                email_body="Total 999.99 USD.",
                proposal_summary="Summary 999.99",
                cited_clause_ids=["C1"],
            ),
            DraftProposalText(
                subject="Quote",
                email_body="Total 44.00 USD.",
                proposal_summary="Subtotal 40.00, tax 4.00, total 44.00.",
                cited_clause_ids=["C1"],
            ),
        ]
    )
    res = evaluate_e4("mini_domain", "test", fake, n_limit=1)
    assert res["violation_rate_before"] == 1.0
    assert res["violation_rate_after"] == 0.0
    assert res["clause_citation_validity"] == 1.0
    assert res["section_coverage"] == 1.0


def test_make_tables_generates_md_tex_and_png(tmp_path: Path) -> None:
    res_dir = tmp_path / "results"
    tbl_dir = tmp_path / "tables"
    res_dir.mkdir()
    manifest_p = tmp_path / "MANIFEST.json"
    manifest_p.write_text(
        json.dumps(
            {
                "domains": {
                    "it_agency": {
                        "items": 100,
                        "requires": 40,
                        "excludes_pairs": 14,
                        "bundles": 9,
                        "requests": 150,
                        "rendered_requests": 150,
                        "depth_ge2": 50,
                    }
                }
            }
        ),
        encoding="utf-8",
    )
    (res_dir / "E2_it_agency_test.json").write_text(
        json.dumps(
            {
                "domain": "it_agency",
                "arms": {
                    "R4": {"recall@1": 0.8, "recall@3": 0.9, "recall@5": 0.95, "recall@10": 0.98, "mrr": 0.86, "ndcg@10": 0.89}
                },
            }
        ),
        encoding="utf-8",
    )
    (res_dir / "E3_it_agency_gold_test.json").write_text(
        json.dumps(
            {
                "domain": "it_agency",
                "seed_mode": "gold",
                "arms": {
                    "A4": {
                        "dep_recall": 1.0,
                        "dep_recall_by_depth": {"1": 1.0, "2": 1.0, "3": 1.0},
                        "silent_excl_violations": 0,
                        "total_em": 1.0,
                        "mape": 0.0,
                    }
                },
            }
        ),
        encoding="utf-8",
    )
    (res_dir / "E4_faithfulness.json").write_text(
        json.dumps(
            {
                "it_agency": {
                    "n": 10,
                    "violation_rate_before": 0.2,
                    "violation_rate_after": 0.0,
                    "clause_citation_validity": 1.0,
                    "section_coverage": 1.0,
                }
            }
        ),
        encoding="utf-8",
    )

    written = generate_all_tables(res_dir, tbl_dir, manifest_p)
    names = {p.name for p in written}
    assert {"T1_dataset_stats.md", "T1_dataset_stats.tex", "T2_retrieval.md", "T3_pipeline.md", "T4_faithfulness.md", "F2_dep_recall_by_depth.png"}.issubset(names)
    assert (tbl_dir / "F2_dep_recall_by_depth.png").stat().st_size > 0
