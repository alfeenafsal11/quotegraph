"""Document ingestion and normalization (.txt, .eml, .pdf -> ParsedDoc)."""

from __future__ import annotations

import email
from email import policy
from pathlib import Path
from typing import Any

from quotegraph.core.schema import ParsedDoc


def parse_text(text: str, source: str = "inline") -> ParsedDoc:
    """Wrap raw text as a normalized ParsedDoc."""
    return ParsedDoc(text_md=text.strip(), tables_md=[], meta={"source": source, "format": "txt"})


def _parse_eml(path: Path) -> ParsedDoc:
    raw = path.read_bytes()
    msg = email.message_from_bytes(raw, policy=policy.default)
    meta: dict[str, Any] = {
        "source": str(path),
        "format": "eml",
        "subject": str(msg.get("subject", "")),
        "from": str(msg.get("from", "")),
        "to": str(msg.get("to", "")),
        "date": str(msg.get("date", "")),
    }
    body_parts: list[str] = []
    if msg.is_multipart():
        for part in msg.walk():
            if part.get_content_type() == "text/plain":
                body_parts.append(part.get_content())
    else:
        body_parts.append(str(msg.get_content()))
    header_md = f"Subject: {meta['subject']}\nFrom: {meta['from']}\n\n" if meta["subject"] else ""
    return ParsedDoc(
        text_md=(header_md + "\n".join(body_parts)).strip(),
        tables_md=[],
        meta=meta,
    )


def _parse_pdf_pymupdf(path: Path) -> ParsedDoc:
    import pymupdf

    doc = pymupdf.open(str(path))
    pages_text: list[str] = []
    tables_md: list[str] = []
    try:
        for page in doc:
            pages_text.append(page.get_text("text").strip())
            if hasattr(page, "find_tables"):
                finder = page.find_tables()
                for tbl in getattr(finder, "tables", []):
                    rows = tbl.extract()
                    if not rows:
                        continue
                    hdr = [str(c or "").strip() for c in rows[0]]
                    md_rows = [
                        "| " + " | ".join(hdr) + " |",
                        "| " + " | ".join(["---"] * len(hdr)) + " |",
                    ]
                    for r in rows[1:]:
                        md_rows.append(
                            "| " + " | ".join(str(c or "").strip() for c in r) + " |"
                        )
                    tables_md.append("\n".join(md_rows))
    finally:
        doc.close()

    combined_text = "\n\n".join(p for p in pages_text if p)
    if tables_md:
        combined_text = combined_text + "\n\n" + "\n\n".join(tables_md)
    return ParsedDoc(
        text_md=combined_text.strip(),
        tables_md=tables_md,
        meta={"source": str(path), "format": "pdf", "backend": "pymupdf"},
    )


def _parse_pdf_docling(path: Path) -> ParsedDoc:
    from docling.document_converter import DocumentConverter  # type: ignore[import-not-found]

    converter = DocumentConverter()
    result = converter.convert(str(path))
    md = result.document.export_to_markdown()
    return ParsedDoc(
        text_md=md.strip(),
        tables_md=[],
        meta={"source": str(path), "format": "pdf", "backend": "docling"},
    )


def parse(path: Path | str, use_docling: bool = False) -> ParsedDoc:
    """Parse a .txt, .md, .eml, or .pdf file into a normalized ParsedDoc."""
    p = Path(path)
    suffix = p.suffix.lower()
    if suffix in {".txt", ".md"}:
        return parse_text(p.read_text(encoding="utf-8"), source=str(p))
    if suffix == ".eml":
        return _parse_eml(p)
    if suffix == ".pdf":
        if use_docling:
            return _parse_pdf_docling(p)
        return _parse_pdf_pymupdf(p)
    raise ValueError(f"Unsupported document format: {suffix}")
