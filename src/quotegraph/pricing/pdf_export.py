"""ReportLab proposal PDF generator consuming verified Quote JSON."""

from __future__ import annotations

from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from quotegraph.core.schema import Clause, DraftProposalText, Quote


def render_quote_pdf(
    quote: Quote,
    proposal: DraftProposalText | None,
    clauses: list[Clause],
    out_path: Path | str,
) -> Path:
    """Render a commercial proposal PDF whose totals match Quote JSON exactly."""
    p = Path(out_path)
    p.parent.mkdir(parents=True, exist_ok=True)
    doc = SimpleDocTemplate(str(p), pagesize=letter)
    styles = getSampleStyleSheet()

    story = [
        Paragraph("Commercial Quotation Proposal", styles["Title"]),
        Spacer(1, 10),
    ]
    if proposal is not None:
        story.append(Paragraph(f"<b>Subject:</b> {proposal.subject}", styles["Normal"]))
        story.append(Spacer(1, 6))
        story.append(Paragraph(proposal.proposal_summary, styles["Normal"]))
        story.append(Spacer(1, 10))

    rows = [["Item ID", "Description", "Qty", "Unit Price", "Line Net", "Tax", "Line Total"]]
    for ln in quote.lines:
        rows.append(
            [
                ln.item_id,
                ln.name,
                str(ln.qty),
                f"{ln.unit_price}",
                f"{ln.line_net}",
                f"{ln.tax_amount}",
                f"{ln.line_total}",
            ]
        )

    tbl = Table(rows, colWidths=[70, 150, 35, 65, 65, 55, 70])
    tbl.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1e293b")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.whitesmoke),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 8),
                ("PADDING", (0, 0), (-1, -1), 4),
            ]
        )
    )
    story.append(tbl)
    story.append(Spacer(1, 10))

    summary_lines = [
        f"Subtotal: {quote.currency} {quote.subtotal}",
        f"Order Discount: -{quote.currency} {quote.order_discount_total}",
        f"Rush Surcharge: +{quote.currency} {quote.surcharge_total}",
        f"Tax Total: {quote.currency} {quote.tax_total}",
        f"<b>Grand Total: {quote.currency} {quote.total}</b>",
    ]
    for sl in summary_lines:
        story.append(Paragraph(sl, styles["Normal"]))

    if clauses:
        story.append(Spacer(1, 10))
        story.append(Paragraph("Terms & Conditions", styles["Heading3"]))
        for cl in clauses:
            story.append(Paragraph(f"<b>{cl.id} ({cl.title}):</b> {cl.text}", styles["Normal"]))

    doc.build(story)
    return p
