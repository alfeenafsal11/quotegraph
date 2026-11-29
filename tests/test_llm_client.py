"""Unit tests for config, SecretStr handling, and LLMClient."""

from __future__ import annotations

import json
from pathlib import Path

import httpx
import pytest
from pydantic import BaseModel, Field

from quotegraph.core.config import EnvConfig, LLMConfig, Settings, load_settings
from quotegraph.core.llm_client import LLMClient, LLMResponseError


class SampleSchema(BaseModel):
    item: str
    qty: int = Field(gt=0)


class OtherSchema(BaseModel):
    item: str
    qty: int


def _make_settings(
    tmp_path: Path,
    provider: str = "gemini",
    model: str = "gemini-2.5-flash",
    max_repair_retries: int = 2,
    max_backoff_retries: int = 3,
) -> Settings:
    return Settings(
        seed=42,
        llm=LLMConfig(
            temperature=0.0,
            max_repair_retries=max_repair_retries,
            max_backoff_retries=max_backoff_retries,
            backoff_base_seconds=0.5,
            cache_dir=tmp_path / "llm_cache",
        ),
        env=EnvConfig(
            llm_provider=provider,  # type: ignore[arg-type]
            llm_model=model,
            gemini_api_key="secret-gemini-key",  # type: ignore[arg-type]
            openai_api_key="secret-openai-key",  # type: ignore[arg-type]
            openai_base_url="https://api.example.com/v1",
            ollama_base_url="http://localhost:11434",
        ),
    )


def _gemini_ok(text: str, prompt_tok: int = 10, comp_tok: int = 5) -> httpx.Response:
    return httpx.Response(
        200,
        json={
            "candidates": [{"content": {"parts": [{"text": text}]}}],
            "usageMetadata": {
                "promptTokenCount": prompt_tok,
                "candidatesTokenCount": comp_tok,
            },
        },
    )


def test_secret_str_never_leaks_in_repr_or_logs(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    import logging

    settings = _make_settings(tmp_path)
    rendered = repr(settings) + str(settings)
    assert "secret-gemini-key" not in rendered
    assert "secret-openai-key" not in rendered

    with caplog.at_level(logging.DEBUG):
        client = LLMClient(
            settings,
            transport=httpx.MockTransport(lambda req: _gemini_ok('{"item": "x", "qty": 1}')),
        )
        client._logger.info("Using settings: %s", settings.env)
        client.generate_json("s", "u", SampleSchema)

    assert "secret-gemini-key" not in caplog.text
    assert "secret-openai-key" not in caplog.text


def test_cache_key_includes_model_and_schema(tmp_path: Path) -> None:
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return _gemini_ok('{"item": "widget", "qty": 3}')

    transport = httpx.MockTransport(handler)
    s1 = _make_settings(tmp_path, model="gemini-2.5-flash")
    c1 = LLMClient(s1, transport=transport)
    c1.generate_json("sys", "usr", SampleSchema)
    assert calls == 1

    # Different model must miss cache
    s2 = _make_settings(tmp_path, model="gemini-2.5-pro")
    c2 = LLMClient(s2, transport=transport)
    c2.generate_json("sys", "usr", SampleSchema)
    assert calls == 2

    # Different schema must miss cache
    c1.generate_json("sys", "usr", OtherSchema)
    assert calls == 3


def test_cache_hit_miss_and_key_dimensions(tmp_path: Path) -> None:
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return _gemini_ok('{"item": "widget", "qty": 3}')

    settings = _make_settings(tmp_path)
    client = LLMClient(settings, transport=httpx.MockTransport(handler))

    res1 = client.generate_json("sys", "usr", SampleSchema)
    assert res1 == SampleSchema(item="widget", qty=3)
    assert client.counters.live_calls == 1
    assert client.counters.cache_hits == 0

    # Identical call hits cache
    res2 = client.generate_json("sys", "usr", SampleSchema)
    assert res2 == res1
    assert client.counters.live_calls == 1
    assert client.counters.cache_hits == 1
    assert calls == 1

    # Different schema misses cache
    res3 = client.generate_json("sys", "usr", OtherSchema)
    assert res3 == OtherSchema(item="widget", qty=3)
    assert client.counters.live_calls == 2

    # Different provider misses cache
    s_oai = _make_settings(tmp_path, provider="openai_compatible", model="gemini-2.5-flash")
    c_oai = LLMClient(
        s_oai,
        transport=httpx.MockTransport(
            lambda req: httpx.Response(
                200,
                json={
                    "choices": [{"message": {"content": '{"item": "widget", "qty": 3}'}}],
                    "usage": {"prompt_tokens": 5, "completion_tokens": 5},
                },
            )
        ),
    )
    c_oai.generate_json("sys", "usr", SampleSchema)
    assert c_oai.counters.live_calls == 1

    # Different temperature misses cache
    client.generate_json("sys", "usr", SampleSchema, temperature=0.2)
    assert client.counters.live_calls == 3

    # Text generation cache hit/miss
    txt_client = LLMClient(
        settings,
        transport=httpx.MockTransport(lambda req: _gemini_ok("hello world")),
    )
    assert txt_client.generate_text("sys", "hello") == "hello world"
    assert txt_client.generate_text("sys", "hello") == "hello world"
    assert txt_client.counters.live_calls == 1
    assert txt_client.counters.cache_hits == 1


def test_repair_retry_passes_validation_error_and_caches_only_valid(
    tmp_path: Path,
) -> None:
    seen_bodies: list[dict] = []

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content.decode("utf-8"))
        seen_bodies.append(body)
        if len(seen_bodies) == 1:
            # Fails Pydantic validation: qty must be > 0
            return _gemini_ok('```json\n{"item": "widget", "qty": -2}\n```')
        return _gemini_ok('{"item": "widget", "qty": 2}')

    settings = _make_settings(tmp_path)
    client = LLMClient(settings, transport=httpx.MockTransport(handler))

    res = client.generate_json("sys", "usr", SampleSchema)
    assert res == SampleSchema(item="widget", qty=2)
    assert client.counters.live_calls == 2
    assert client.counters.repair_retries == 1

    # Verify the Pydantic error was fed back in the second call
    second_contents = seen_bodies[1]["contents"]
    repair_prompt = second_contents[-1]["parts"][0]["text"]
    assert "greater than 0" in repair_prompt or "qty" in repair_prompt

    # Subsequent identical call hits cache with the validated result
    res_cached = client.generate_json("sys", "usr", SampleSchema)
    assert res_cached == res
    assert client.counters.cache_hits == 1
    assert client.counters.live_calls == 2


def test_schema_rejection_after_max_retries_never_caches(tmp_path: Path) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return _gemini_ok("not valid json at all")

    settings = _make_settings(tmp_path, max_repair_retries=2)
    client = LLMClient(settings, transport=httpx.MockTransport(handler))

    with pytest.raises(LLMResponseError):
        client.generate_json("sys", "usr", SampleSchema)

    # 1 initial + 2 repair retries = 3 live calls
    assert client.counters.live_calls == 3
    assert client.counters.repair_retries == 2
    assert list((tmp_path / "llm_cache").glob("*.json")) == []


def test_backoff_on_rate_limit_and_exhaustion(tmp_path: Path) -> None:
    attempts = 0
    sleeps: list[float] = []

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal attempts
        attempts += 1
        if attempts == 1:
            return httpx.Response(429, text="rate limited")
        return _gemini_ok('{"item": "bolt", "qty": 5}')

    settings = _make_settings(tmp_path, max_backoff_retries=2)
    client = LLMClient(
        settings,
        transport=httpx.MockTransport(handler),
        sleep_fn=sleeps.append,
    )
    res = client.generate_json("sys", "usr", SampleSchema)
    assert res.qty == 5
    assert client.counters.backoff_retries == 1
    assert sleeps == [0.5]

    # Exhausting backoff retries raises LLMResponseError
    def always_429(request: httpx.Request) -> httpx.Response:
        return httpx.Response(429, text="still limited")

    client2 = LLMClient(
        _make_settings(tmp_path / "sub", max_backoff_retries=2),
        transport=httpx.MockTransport(always_429),
        sleep_fn=lambda _: None,
    )
    with pytest.raises(LLMResponseError):
        client2.generate_json("sys", "usr", SampleSchema)
    assert client2.counters.backoff_retries == 2


def test_all_three_provider_adapters_mocked_http(tmp_path: Path) -> None:
    # 1. Gemini adapter
    def gemini_handler(request: httpx.Request) -> httpx.Response:
        assert "generativelanguage.googleapis.com" in str(request.url)
        assert request.headers["x-goog-api-key"] == "secret-gemini-key"
        return _gemini_ok('{"item": "g", "qty": 1}', prompt_tok=12, comp_tok=4)

    c_gem = LLMClient(
        _make_settings(tmp_path / "g", provider="gemini"),
        transport=httpx.MockTransport(gemini_handler),
    )
    assert c_gem.generate_json("s", "u", SampleSchema).item == "g"
    assert c_gem.counters.prompt_tokens == 12

    # 2. OpenAI-compatible adapter
    def openai_handler(request: httpx.Request) -> httpx.Response:
        assert str(request.url) == "https://api.example.com/v1/chat/completions"
        assert request.headers["authorization"] == "Bearer secret-openai-key"
        body = json.loads(request.content.decode("utf-8"))
        assert body["response_format"]["type"] == "json_schema"
        return httpx.Response(
            200,
            json={
                "choices": [{"message": {"content": '{"item": "o", "qty": 2}'}}],
                "usage": {"prompt_tokens": 20, "completion_tokens": 8},
            },
        )

    c_oai = LLMClient(
        _make_settings(tmp_path / "o", provider="openai_compatible", model="gpt-4o-mini"),
        transport=httpx.MockTransport(openai_handler),
    )
    assert c_oai.generate_json("s", "u", SampleSchema).item == "o"
    assert c_oai.counters.completion_tokens == 8

    # 3. Ollama adapter
    def ollama_handler(request: httpx.Request) -> httpx.Response:
        assert str(request.url) == "http://localhost:11434/api/chat"
        body = json.loads(request.content.decode("utf-8"))
        assert body["stream"] is False
        assert "format" in body
        return httpx.Response(
            200,
            json={
                "message": {"content": '{"item": "l", "qty": 4}'},
                "prompt_eval_count": 15,
                "eval_count": 6,
            },
        )

    c_oll = LLMClient(
        _make_settings(tmp_path / "l", provider="ollama", model="llama3.1:8b"),
        transport=httpx.MockTransport(ollama_handler),
    )
    assert c_oll.generate_json("s", "u", SampleSchema).item == "l"
    assert c_oll.counters.prompt_tokens == 15


def test_openai_compatible_json_schema_fallback_to_json_object(tmp_path: Path) -> None:
    seen_bodies: list[dict] = []

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content.decode("utf-8"))
        seen_bodies.append(body)
        if len(seen_bodies) == 1:
            assert body["response_format"]["type"] == "json_schema"
            return httpx.Response(
                400,
                json={"error": {"message": "response_format json_schema not supported"}},
            )
        assert body["response_format"] == {"type": "json_object"}
        assert any("json" in m["content"].lower() for m in body["messages"])
        return httpx.Response(
            200,
            json={
                "choices": [{"message": {"content": '{"item": "fb", "qty": 7}'}}],
                "usage": {"prompt_tokens": 10, "completion_tokens": 5},
            },
        )

    client = LLMClient(
        _make_settings(tmp_path, provider="openai_compatible", model="llama-3.3-70b-versatile"),
        transport=httpx.MockTransport(handler),
    )
    res = client.generate_json("Be concise.", "Pick item.", SampleSchema)
    assert res == SampleSchema(item="fb", qty=7)
    assert len(seen_bodies) == 2


def test_openai_compatible_json_schema_fallback_memoized_per_provider_model(
    tmp_path: Path,
) -> None:
    seen_bodies: list[dict] = []

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content.decode("utf-8"))
        seen_bodies.append(body)
        if len(seen_bodies) == 1:
            return httpx.Response(
                400,
                json={"error": {"message": "response_format json_schema not supported"}},
            )
        return httpx.Response(
            200,
            json={
                "choices": [{"message": {"content": '{"item": "fb", "qty": 7}'}}],
                "usage": {"prompt_tokens": 10, "completion_tokens": 5},
            },
        )

    client = LLMClient(
        _make_settings(tmp_path, provider="openai_compatible", model="llama-3.3-70b-versatile"),
        transport=httpx.MockTransport(handler),
    )
    client.generate_json("Be concise.", "Pick item 1.", SampleSchema)
    assert len(seen_bodies) == 2

    # Second distinct call (cache miss) must make 1 HTTP request directly using json_object
    res2 = client.generate_json("Be concise.", "Pick item 2.", SampleSchema)
    assert res2 == SampleSchema(item="fb", qty=7)
    assert len(seen_bodies) == 3
    assert seen_bodies[2]["response_format"] == {"type": "json_object"}


def test_load_settings_defaults(tmp_path: Path) -> None:
    cfg = load_settings(config_path=Path("config/settings.yaml"), env_path=None)
    assert cfg.seed == 42
    assert cfg.llm.max_repair_retries == 2


def test_finish_reason_length_raises_and_never_caches(tmp_path: Path) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "choices": [{"message": {"content": '{"item": "x"'}, "finish_reason": "length"}],
                "usage": {"prompt_tokens": 10, "completion_tokens": 1200},
            },
        )

    client = LLMClient(
        _make_settings(tmp_path, provider="openai_compatible", model="openai/gpt-oss-120b"),
        transport=httpx.MockTransport(handler),
        max_completion_tokens=1200,
    )
    with pytest.raises(LLMResponseError, match="finish_reason=length"):
        client.generate_json("s", "u", SampleSchema)
    assert list((tmp_path / "llm_cache").glob("*.json")) == []


def test_llm_timeout_s_env_override_and_log(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    import logging

    monkeypatch.setenv("LLM_TIMEOUT_S", "120")
    cfg = load_settings(config_path=Path("config/settings.yaml"), env_path=None)
    assert cfg.llm.timeout_seconds == 120.0

    with caplog.at_level(logging.INFO):
        client = LLMClient(
            cfg,
            transport=httpx.MockTransport(lambda req: _gemini_ok('{"item": "t", "qty": 1}')),
        )
    assert client._http.timeout.read == 120.0
    assert "timeout=120.0s" in caplog.text


def test_gemini_thinking_budget_sent_and_in_cache_key(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    seen_bodies: list[dict] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen_bodies.append(json.loads(request.content.decode("utf-8")))
        return _gemini_ok('{"item": "g", "qty": 1}')

    s1 = _make_settings(tmp_path, provider="gemini", model="gemini-3.6-flash")
    s1.env.llm_thinking_budget = 0
    c1 = LLMClient(s1, transport=httpx.MockTransport(handler))
    res1 = c1.generate_json("sys", "usr", SampleSchema)
    assert res1 == SampleSchema(item="g", qty=1)
    assert seen_bodies[0]["generationConfig"]["thinkingConfig"] == {"thinkingBudget": 0}

    # Changing thinking_budget must miss cache
    s2 = _make_settings(tmp_path, provider="gemini", model="gemini-3.6-flash")
    s2.env.llm_thinking_budget = 128
    c2 = LLMClient(s2, transport=httpx.MockTransport(handler))
    c2.generate_json("sys", "usr", SampleSchema)
    assert len(seen_bodies) == 2
    assert seen_bodies[1]["generationConfig"]["thinkingConfig"] == {"thinkingBudget": 128}


def test_llm_env_file_override_and_daily_quota_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from quotegraph.core.llm_client import DailyQuotaExhaustedError

    env_f = tmp_path / ".env.cerebras"
    env_f.write_text(
        "LLM_PROVIDER=openai_compatible\nLLM_MODEL=gpt-oss-120b\nOPENAI_BASE_URL=https://api.cerebras.ai/v1\nOPENAI_API_KEY=sk-test-123\n",
        encoding="utf-8",
    )
    monkeypatch.setenv("LLM_ENV_FILE", str(env_f))
    cfg = load_settings(config_path=Path("config/settings.yaml"), env_path=None)
    assert cfg.env.llm_model == "gpt-oss-120b"
    assert cfg.env.openai_base_url == "https://api.cerebras.ai/v1"

    def handler_tpd(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            429,
            text='{"error":{"message":"Rate limit reached on tokens per day (TPD): Limit 200000"}}',
        )

    client = LLMClient(cfg, transport=httpx.MockTransport(handler_tpd))
    with pytest.raises(DailyQuotaExhaustedError):
        client.generate_json("s", "u", SampleSchema)


def test_malformed_base_url_raises_clear_error(tmp_path: Path) -> None:
    for bad_url in [
        "https://api.cloudflare.com/client/v4/accounts/{account_id}/ai/v1",
        "https://api.cloudflare.com/client/v4/accounts/<ACCOUNT_ID>/ai/v1",
        "api.cloudflare.com/v1",
        "https://api.cloudflare.com/v1 ",
    ]:
        s = _make_settings(tmp_path, provider="openai_compatible", model="@cf/meta/llama-3.2-3b-instruct")
        s.env.openai_base_url = bad_url
        with pytest.raises(LLMResponseError, match="Malformed base URL"):
            LLMClient(s)


def test_dns_failure_stops_after_2_attempts_and_logs_hostname_only(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    import logging

    def handler_dns(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("[Errno 11001] getaddrinfo failed")

    s = _make_settings(tmp_path, provider="openai_compatible", model="@cf/meta/llama-3.2-3b-instruct")
    s.env.openai_base_url = "https://api.cloudflare.com/client/v4/accounts/acct_secret_999/ai/v1"
    with caplog.at_level(logging.INFO):
        client = LLMClient(s, transport=httpx.MockTransport(handler_dns), sleep_fn=lambda _: None)
        with pytest.raises(LLMResponseError, match="DNS resolution failed after 2 attempts"):
            client.generate_json("s", "u", SampleSchema)

    assert client.counters.live_calls == 2
    assert "host=api.cloudflare.com" in caplog.text
    assert "acct_secret_999" not in caplog.text
    assert "secret-openai-key" not in caplog.text


def test_cloudflare_sends_max_tokens_instead_of_max_completion_tokens(
    tmp_path: Path,
) -> None:
    seen_bodies: list[dict] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen_bodies.append(json.loads(request.content.decode("utf-8")))
        return httpx.Response(
            200,
            json={
                "choices": [{"message": {"content": '{"item": "cf", "qty": 1}'}}],
                "usage": {"prompt_tokens": 10, "completion_tokens": 5},
            },
        )

    s = _make_settings(tmp_path, provider="openai_compatible", model="@cf/meta/llama-3.2-3b-instruct")
    s.env.openai_base_url = "https://api.cloudflare.com/client/v4/accounts/00001111222233334444555566667777/ai/v1"
    client = LLMClient(s, transport=httpx.MockTransport(handler))
    res = client.generate_json("s", "u", SampleSchema)
    assert res == SampleSchema(item="cf", qty=1)
    assert seen_bodies[0]["max_tokens"] == 1500
    assert "max_completion_tokens" not in seen_bodies[0]
