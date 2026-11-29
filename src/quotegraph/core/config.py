"""Typed configuration loader combining config/settings.yaml and .env."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Literal

import yaml
from dotenv import load_dotenv
from pydantic import BaseModel, Field, SecretStr


class LLMConfig(BaseModel):
    """LLM runtime, retry, and disk-cache settings."""

    temperature: float = 0.0
    max_repair_retries: int = 2
    max_backoff_retries: int = 3
    backoff_base_seconds: float = 1.0
    timeout_seconds: float = 60.0
    cache_dir: Path = Path("data/stores/llm_cache")


class RetrievalConfig(BaseModel):
    """Retrieval and reranking hyperparameters."""

    embedding_model: str = "BAAI/bge-small-en-v1.5"
    query_instruction_prefix: str = (
        "Represent this sentence for searching relevant passages: "
    )
    reranker_model: str = "BAAI/bge-reranker-base"
    dense_top_k: int = 20
    bm25_top_k: int = 20
    rrf_k: int = 60
    rrf_top_k: int = 15
    rerank_top_k: int = 5


class PricingConfig(BaseModel):
    """Deterministic pricing defaults."""

    rounding_mode: str = "ROUND_HALF_UP"
    max_order_discount_pct: str = "20.0"
    default_margin_floor: str = "0.15"
    rush_deadline_days: int = 7
    rush_surcharge_pct: str = "10.0"
    stacking_default: bool = False


class MemoryConfig(BaseModel):
    """Episodic and lesson memory thresholds and paths."""

    promotion_evidence_threshold: int = 2
    merge_similarity_threshold: float = 0.90
    prune_min_trials: int = 5
    prune_min_utility: float = 0.30
    lesson_top_k: int = 3
    episodes_db_path: Path = Path("data/stores/episodes.sqlite")
    chroma_dir: Path = Path("data/stores/chroma")


class EnvConfig(BaseModel):
    """Environment-sourced provider and secret configuration."""

    llm_provider: Literal["gemini", "openai_compatible", "ollama"] = "gemini"
    llm_model: str = "gemini-2.5-flash"
    gemini_api_key: SecretStr | None = None
    openai_api_key: SecretStr | None = None
    openai_base_url: str = "https://api.openai.com/v1"
    ollama_base_url: str = "http://localhost:11434"
    llm_thinking_budget: int | None = None


class ProviderCap(BaseModel):
    """Configured rate/daily caps for a provider."""

    tpd_cap: int | None = None
    rpd_cap: int | None = None
    tpm_cap: int | None = None
    daily_neurons_cap: int | None = None
    neurons_per_call: float | None = None


class Settings(BaseModel):
    """Top-level QuoteGraph settings."""

    seed: int = 42
    llm: LLMConfig = Field(default_factory=LLMConfig)
    retrieval: RetrievalConfig = Field(default_factory=RetrievalConfig)
    pricing: PricingConfig = Field(default_factory=PricingConfig)
    memory: MemoryConfig = Field(default_factory=MemoryConfig)
    providers: dict[str, ProviderCap] = Field(default_factory=dict)
    env: EnvConfig = Field(default_factory=EnvConfig)


def _opt_secret(value: str | None) -> SecretStr | None:
    if value is None or value.strip() == "":
        return None
    return SecretStr(value.strip())


def load_settings(
    config_path: Path | str = Path("config/settings.yaml"),
    env_path: Path | str | None = Path(".env"),
) -> Settings:
    """Load YAML settings and overlay LLM_ENV_FILE (or .env) variables."""
    env_file_override = os.getenv("LLM_ENV_FILE")
    if env_file_override:
        p_override = Path(env_file_override.strip())
        if not p_override.exists():
            raise FileNotFoundError(f"LLM_ENV_FILE not found: {p_override}")
        load_dotenv(dotenv_path=p_override, override=True)
    elif env_path is not None and Path(env_path).exists():
        load_dotenv(dotenv_path=Path(env_path), override=False)

    yaml_data: dict = {}
    cfg_file = Path(config_path)
    if cfg_file.exists():
        with cfg_file.open("r", encoding="utf-8") as fh:
            loaded = yaml.safe_load(fh)
            if isinstance(loaded, dict):
                yaml_data = loaded

    timeout_env = os.getenv("LLM_TIMEOUT_S")
    if timeout_env is not None and timeout_env.strip() != "":
        yaml_data.setdefault("llm", {})["timeout_seconds"] = float(timeout_env.strip())

    tb_env = os.getenv("LLM_THINKING_BUDGET")
    thinking_budget = int(tb_env.strip()) if tb_env is not None and tb_env.strip() != "" else None

    env_cfg = EnvConfig(
        llm_provider=os.getenv("LLM_PROVIDER", "gemini").strip(),  # type: ignore[arg-type]
        llm_model=os.getenv("LLM_MODEL", "gemini-2.5-flash").strip(),
        gemini_api_key=_opt_secret(os.getenv("GEMINI_API_KEY")),
        openai_api_key=_opt_secret(os.getenv("OPENAI_API_KEY")),
        openai_base_url=os.getenv(
            "OPENAI_BASE_URL", "https://api.openai.com/v1"
        ).strip(),
        ollama_base_url=os.getenv("OLLAMA_BASE_URL", "http://localhost:11434").strip(),
        llm_thinking_budget=thinking_budget,
    )

    return Settings(**yaml_data, env=env_cfg)
