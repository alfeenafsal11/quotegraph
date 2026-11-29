"""Requirement extraction agent (LLM -> Pydantic-validated Needs)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from quotegraph.core.llm_client import LLMClient
from quotegraph.core.schema import Needs, ParsedDoc

_PROMPT_PATH = Path(__file__).resolve().parents[1] / "prompts" / "extraction.md"


def extract(
    parsed: ParsedDoc,
    client: LLMClient | Any,
    few_shot_examples: list[dict[str, Any]] | None = None,
) -> Needs:
    """Extract structured Needs from a ParsedDoc using LLMClient."""
    system = _PROMPT_PATH.read_text(encoding="utf-8").strip()

    if few_shot_examples:
        for ex in few_shot_examples:
            split = ex.get("split")
            if split is not None and split != "stream_train":
                raise ValueError(
                    f"Few-shot example leakage: expected split='stream_train', got {split!r}"
                )
        ex_blocks = []
        for idx, ex in enumerate(few_shot_examples, start=1):
            ex_blocks.append(
                f"Example {idx} Input:\n{ex['text']}\nExample {idx} Output:\n{ex['output_json']}"
            )
        system = system + "\n\nFew-shot examples:\n" + "\n\n".join(ex_blocks)

    user = f"Client Request:\n{parsed.text_md}"
    return client.generate_json(system, user, Needs, temperature=0.0)
