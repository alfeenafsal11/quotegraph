"""Writer agent and deterministic numeric-faithfulness validator."""

from __future__ import annotations

import json
import re
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any

from quotegraph.core.llm_client import LLMClient
from quotegraph.core.schema import Clause, DraftProposalText, Quote

_PROMPT_PATH = Path(__file__).resolve().parents[1] / "prompts" / "writer.md"
_NUM_RE = re.compile(r"(?<![A-Za-z0-9_-])\d[\d,]*(?:\.\d+)?%?(?![A-Za-z0-9_-])")


def _normalize_num(token: str) -> str:
    clean = token.rstrip("%").replace(",", "")
    try:
        d = Decimal(clean)
        # Normalize trailing zeros for comparison (e.g., 10.0 == 10)
        s = format(d.normalize(), "f")
        if "." in s:
            s = s.rstrip("0").rstrip(".")
        return s or "0"
    except InvalidOperation:
        return clean


def _collect_quote_numbers(quote: Quote, clauses: list[Clause]) -> set[str]:
    allowed: set[str] = set()

    def _walk(obj: Any) -> None:
        if isinstance(obj, dict):
            for k, v in obj.items():
                if k == "trace":
                    continue
                _walk(v)
        elif isinstance(obj, list):
            for v in obj:
                _walk(v)
        elif isinstance(obj, (int, float, Decimal)):
            allowed.add(_normalize_num(str(obj)))
        elif isinstance(obj, str):
            for m in _NUM_RE.findall(obj):
                allowed.add(_normalize_num(m))

    _walk(quote.model_dump(mode="json"))
    for cl in clauses:
        for v in cl.values.values():
            for m in _NUM_RE.findall(str(v)):
                allowed.add(_normalize_num(m))
        for m in _NUM_RE.findall(cl.text):
            allowed.add(_normalize_num(m))
    return allowed


def check_numeric_faithfulness(
    text: str,
    quote: Quote,
    clauses: list[Clause] | None = None,
    extra_allow: set[str] | None = None,
) -> list[str]:
    """Return any numeric tokens in text that do not exist in Quote JSON or allowed clauses."""
    allowed = _collect_quote_numbers(quote, clauses or [])
    if extra_allow:
        allowed |= {_normalize_num(x) for x in extra_allow}

    violations: list[str] = []
    for raw_tok in _NUM_RE.findall(text):
        norm = _normalize_num(raw_tok)
        if norm not in allowed:
            violations.append(raw_tok)
    return violations


def write_proposal(
    quote: Quote,
    clauses: list[Clause],
    client: LLMClient | Any,
    max_retries: int = 2,
) -> tuple[DraftProposalText, bool, list[str]]:
    """Generate proposal/email text from verified Quote JSON and check faithfulness."""
    system = _PROMPT_PATH.read_text(encoding="utf-8").strip()
    quote_payload = quote.model_dump(mode="json")
    # Strip internal trace strings to keep prompt focused on verified numbers
    for ln in quote_payload.get("lines", []):
        ln.pop("trace", None)

    clauses_payload = [
        {"id": c.id, "title": c.title, "text": c.text, "values": c.values}
        for c in clauses
    ]
    user = (
        f"Verified Quote JSON:\n{json.dumps(quote_payload, separators=(',', ':'))}\n\n"
        f"Applicable Clauses:\n{json.dumps(clauses_payload, separators=(',', ':'))}"
    )

    last_draft: DraftProposalText | None = None
    last_violations: list[str] = []

    for attempt in range(max_retries + 1):
        prompt_user = user
        if attempt > 0 and last_violations:
            prompt_user += (
                f"\n\nYour previous draft contained unverified numbers {last_violations} "
                "that are NOT in the Quote JSON. Remove or replace them using ONLY numbers "
                "present in the Quote JSON."
            )
        draft = client.generate_json(
            system,
            prompt_user,
            DraftProposalText,
            temperature=0.0,
            max_completion_tokens=1500,
        )
        combined_text = f"{draft.subject}\n{draft.email_body}\n{draft.proposal_summary}"
        violations = check_numeric_faithfulness(combined_text, quote, clauses)
        last_draft = draft
        last_violations = violations
        if not violations:
            return draft, True, []

    assert last_draft is not None
    return last_draft, False, last_violations
