"""Live LLM smoke test: one live call followed by an identical cached call."""

from __future__ import annotations

import shutil
import sys
from pathlib import Path

_SRC = Path(__file__).resolve().parents[1] / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from pydantic import BaseModel, Field

from quotegraph.core.config import load_settings
from quotegraph.core.llm_client import LLMClient
from quotegraph.core.util import set_seed


class SmokeResponse(BaseModel):
    status: str
    items: list[str] = Field(min_length=1)


def main() -> int:
    settings = load_settings()
    set_seed(settings.seed)

    provider = settings.env.llm_provider
    model = settings.env.llm_model

    if provider == "gemini" and settings.env.gemini_api_key is None:
        print("NOT RUN: GEMINI_API_KEY is not set in .env or environment.")
        return 2
    if provider == "openai_compatible" and settings.env.openai_api_key is None:
        print("NOT RUN: OPENAI_API_KEY is not set in .env or environment.")
        return 2

    smoke_cache = Path("data/stores/llm_cache_smoke")
    if smoke_cache.exists():
        shutil.rmtree(smoke_cache)
    settings.llm.cache_dir = smoke_cache

    client = LLMClient(settings)
    try:
        system = "You are a JSON API. Return only valid JSON matching the schema."
        user = 'Return status "ok" and items ["smoke_item"].'
        res1 = client.generate_json(system, user, SmokeResponse, temperature=0.0)
        res2 = client.generate_json(system, user, SmokeResponse, temperature=0.0)
        assert res1 == res2
    finally:
        client.close()

    print(f"provider={provider} model={model}")
    print(f"validated_output={res1.model_dump_json()}")
    print(
        f"counters: live_calls={client.counters.live_calls} "
        f"cache_hits={client.counters.cache_hits} "
        f"repair_retries={client.counters.repair_retries} "
        f"prompt_tokens={client.counters.prompt_tokens} "
        f"completion_tokens={client.counters.completion_tokens}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
