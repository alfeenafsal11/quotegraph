"""Reflection agent: distills validated Lessons from HITL edit diffs and outcomes."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field

from quotegraph.core.llm_client import LLMClient
from quotegraph.core.schema import Episode, Lesson

_PROMPT_PATH = Path(__file__).resolve().parents[1] / "prompts" / "reflection.md"
_EP_ID_RE = re.compile(r"\b(?:EP|IT|MC|EV)-R?-\d+\b", re.IGNORECASE)


class ReflectionOutput(BaseModel):
    lessons: list[Lesson] = Field(default_factory=list, max_length=2)


def validate_lesson(
    lesson: Lesson,
    catalog_ids: set[str],
    forbidden_tokens: set[str] | None = None,
) -> tuple[bool, str]:
    """Validate a distilled Lesson against schema, leakage, and value-range rules."""
    text_blob = f"{lesson.rationale} {json.dumps(lesson.action.params)}"
    if _EP_ID_RE.search(text_blob):
        return False, "Lesson contains episode/request ID"
    if forbidden_tokens:
        low = text_blob.lower()
        for tok in forbidden_tokens:
            if tok and tok.lower() in low:
                return False, f"Lesson leaks forbidden token: {tok}"

    atype = lesson.action.type
    params = lesson.action.params
    if atype in {"add_item", "set_qty"}:
        iid = params.get("item_id")
        if iid not in catalog_ids:
            return False, f"Unknown catalog item_id in lesson: {iid}"
        qty = params.get("qty", 1)
        if not isinstance(qty, int) or qty < 1 or qty > 1000:
            return False, f"Invalid qty in lesson: {qty}"
    elif atype in {"apply_discount", "set_surcharge"}:
        pct = float(params.get("pct", params.get("max_pct", -1)))
        if pct < 0 or pct > 50:
            return False, f"Out-of-range percentage in lesson: {pct}"

    return True, "ok"


def reflect(
    episode: Episode,
    catalog_ids: set[str],
    client: LLMClient | Any,
    forbidden_tokens: set[str] | None = None,
) -> list[Lesson]:
    """Distill 0-2 validated Lessons from an Episode."""
    if not episode.edit_ops and episode.outcome == "Won":
        return []

    system = _PROMPT_PATH.read_text(encoding="utf-8").strip()
    user = json.dumps(
        {
            "domain": episode.domain,
            "context_tags": episode.context_tags,
            "edit_ops": [op.model_dump(mode="json") for op in episode.edit_ops],
            "outcome": episode.outcome,
            "lessons_applied": episode.lessons_applied,
        },
        indent=2,
    )
    out = client.generate_json(system, user, ReflectionOutput, temperature=0.0)
    valid: list[Lesson] = []
    for les in out.lessons[:2]:
        ok, _ = validate_lesson(les, catalog_ids, forbidden_tokens)
        if ok:
            valid.append(les)
    return valid
