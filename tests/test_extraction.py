"""Tests for P3 ingestion parser and requirement extraction agent."""

from __future__ import annotations

from pathlib import Path

import pytest
from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.platypus import Paragraph, SimpleDocTemplate, Table, TableStyle
from reportlab.lib.styles import getSampleStyleSheet

from quotegraph.agents.extraction_agent import extract
from quotegraph.core.schema import ExtractedItem, Needs
from quotegraph.ingest.parser import parse, parse_text
from tests.fakes import FakeLLM


def test_parse_txt_and_eml(tmp_path: Path) -> None:
    txt_p = tmp_path / "req.txt"
    txt_p.write_text("Need 3 API sprints.", encoding="utf-8")
    doc = parse(txt_p)
    assert "3 API sprints" in doc.text_md
    assert doc.meta["format"] == "txt"

    eml_p = tmp_path / "req.eml"
    eml_p.write_text(
        "Subject: Quote Request\nFrom: buyer@example.com\n\nPlease quote 2 servers.",
        encoding="utf-8",
    )
    eml_doc = parse(eml_p)
    assert "Quote Request" in eml_doc.text_md
    assert "2 servers" in eml_doc.text_md
    assert eml_doc.meta["format"] == "eml"


def test_parse_synthetic_pdf_with_table(tmp_path: Path) -> None:
    pdf_p = tmp_path / "rfq.pdf"
    doc = SimpleDocTemplate(str(pdf_p), pagesize=letter)
    styles = getSampleStyleSheet()
    tbl = Table(
        [
            ["Item", "Qty", "Unit"],
            ["REST API Build", "4", "sprint"],
            ["QA Automation", "2", "sprint"],
        ],
        colWidths=[250, 60, 100],
    )
    tbl.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.5, colors.grey)]))
    story = [
        Paragraph("Please quote the following items:", styles["Normal"]),
        tbl,
    ]
    doc.build(story)

    parsed = parse(pdf_p, use_docling=False)
    assert parsed.meta["backend"] == "pymupdf"
    assert "REST API Build" in parsed.text_md
    assert len(parsed.tables_md) >= 1
    assert "REST API Build" in parsed.tables_md[0]


def test_extract_ambiguity_flags_when_qty_missing() -> None:
    fake = FakeLLM(
        responses=[
            Needs(
                items=[ExtractedItem(mention="cloud hosting", qty=None, unit="month")],
                ambiguity_flags=["Missing quantity for cloud hosting"],
                clarifying_questions=["How many months of cloud hosting do you need?"],
            )
        ]
    )
    parsed = parse_text("We need cloud hosting for our app.")
    needs = extract(parsed, fake)
    assert needs.items[0].qty is None
    assert len(needs.ambiguity_flags) == 1
    assert len(needs.clarifying_questions) == 1


def test_extract_rejects_non_train_few_shot() -> None:
    fake = FakeLLM(responses=[Needs()])
    parsed = parse_text("Need 1 audit.")
    with pytest.raises(ValueError, match="Few-shot example leakage"):
        extract(parsed, fake, few_shot_examples=[{"split": "test", "text": "x", "output_json": "{}"}])
