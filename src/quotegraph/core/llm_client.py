"""Provider-agnostic LLM client with disk cache, schema repair, and backoff."""

from __future__ import annotations

import json
import re
import time
from pathlib import Path
from typing import Any, Callable, TypeVar
from urllib.parse import urlparse

import httpx
from pydantic import BaseModel, ValidationError

from quotegraph.core.config import Settings
from quotegraph.core.util import get_logger, stable_hash

T = TypeVar("T", bound=BaseModel)

_CODE_FENCE_RE = re.compile(
    r"^\s*```(?:json)?\s*\n?(.*?)\n?\s*```\s*$",
    re.DOTALL | re.IGNORECASE,
)
_RETRY_AFTER_TEXT_RE = re.compile(r"try again in\s+(\d+(?:\.\d+)?)s", re.IGNORECASE)


class LLMResponseError(RuntimeError):
    """Raised when the LLM fails to produce valid output after retries."""


class DailyQuotaExhaustedError(LLMResponseError):
    """Raised when a daily token/request cap (TPD/RPD) is exhausted."""


class LLMCounters(BaseModel):
    """Per-client call, cache, retry, and token counters."""

    live_calls: int = 0
    cache_hits: int = 0
    repair_retries: int = 0
    backoff_retries: int = 0
    prompt_tokens: int = 0
    completion_tokens: int = 0


def _strip_code_fences(raw: str) -> str:
    match = _CODE_FENCE_RE.match(raw)
    return match.group(1).strip() if match else raw.strip()


def _validate_base_url(url: str) -> str:
    """Validate HTTP/HTTPS base URL without placeholders or whitespace."""
    if not url or any(ch.isspace() for ch in url):
        raise LLMResponseError(f"Malformed base URL (empty or whitespace): {url!r}")
    if any(ch in url for ch in "{}<>"):
        raise LLMResponseError(
            f"Malformed base URL (contains placeholder braces/brackets): {url!r}"
        )
    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        raise LLMResponseError(
            f"Malformed base URL (missing valid http/https scheme or host): {url!r}"
        )
    return url.rstrip("/")


class LLMClient:
    """Unified LLM client supporting Gemini, OpenAI-compatible, and Ollama."""

    def __init__(
        self,
        settings: Settings,
        transport: httpx.BaseTransport | None = None,
        sleep_fn: Callable[[float], None] = time.sleep,
        max_completion_tokens: int | None = None,
        reasoning_effort: str | None = None,
        on_rate_limit: Callable[[str, float, str], None] | None = None,
    ) -> None:
        self.settings = settings
        self.counters = LLMCounters()
        self._sleep = sleep_fn
        self._max_completion_tokens = max_completion_tokens
        self._reasoning_effort = reasoning_effort
        self._on_rate_limit = on_rate_limit
        self._logger = get_logger("quotegraph.llm_client")
        self._cache_dir = Path(settings.llm.cache_dir)
        self._cache_dir.mkdir(parents=True, exist_ok=True)
        self._http = httpx.Client(
            timeout=settings.llm.timeout_seconds,
            transport=transport,
        )
        self._json_schema_unsupported: set[tuple[str, str]] = set()
        if settings.env.llm_provider == "openai_compatible":
            _validate_base_url(settings.env.openai_base_url)
        elif settings.env.llm_provider == "ollama":
            _validate_base_url(settings.env.ollama_base_url)
        self._logger.info(
            "LLMClient initialized: provider=%s model=%s timeout=%.1fs thinking_budget=%s",
            settings.env.llm_provider,
            settings.env.llm_model,
            settings.llm.timeout_seconds,
            settings.env.llm_thinking_budget,
        )

    def close(self) -> None:
        """Close the underlying HTTP client."""
        self._http.close()

    def _cache_path(self, key: str) -> Path:
        return self._cache_dir / f"{key}.json"

    def _read_cache(self, key: str) -> dict[str, Any] | None:
        path = self._cache_path(key)
        if not path.exists():
            return None
        with path.open("r", encoding="utf-8") as fh:
            return json.load(fh)

    def _write_cache(self, key: str, payload: dict[str, Any]) -> None:
        path = self._cache_path(key)
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("w", encoding="utf-8") as fh:
            json.dump(payload, fh, ensure_ascii=False, indent=2)

    def generate_text(
        self,
        system: str,
        user: str,
        temperature: float | None = None,
    ) -> str:
        """Generate plain text with disk caching and rate-limit backoff."""
        temp = self.settings.llm.temperature if temperature is None else temperature
        text_cache_payload: dict[str, Any] = {
            "kind": "text",
            "provider": self.settings.env.llm_provider,
            "model": self.settings.env.llm_model,
            "system": system,
            "user": user,
            "temperature": temp,
        }
        if self.settings.env.llm_thinking_budget is not None:
            text_cache_payload["thinking_budget"] = self.settings.env.llm_thinking_budget
        cache_key = stable_hash(text_cache_payload)
        cached = self._read_cache(cache_key)
        if cached is not None and "text" in cached:
            self.counters.cache_hits += 1
            return str(cached["text"])

        messages = [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ]
        text, p_tok, c_tok = self._call_with_backoff(
            messages=messages,
            temperature=temp,
            json_schema=None,
        )
        self.counters.prompt_tokens += p_tok
        self.counters.completion_tokens += c_tok
        self._write_cache(cache_key, {"text": text})
        return text

    def generate_json(
        self,
        system: str,
        user: str,
        schema: type[T],
        temperature: float | None = None,
        max_completion_tokens: int | None = None,
    ) -> T:
        """Generate and validate Pydantic-typed JSON with repair retries and caching."""
        temp = self.settings.llm.temperature if temperature is None else temperature
        schema_dict = schema.model_json_schema()
        cache_payload: dict[str, Any] = {
            "kind": "json",
            "provider": self.settings.env.llm_provider,
            "model": self.settings.env.llm_model,
            "system": system,
            "user": user,
            "temperature": temp,
            "schema": schema_dict,
        }
        if self._reasoning_effort is not None:
            cache_payload["reasoning_effort"] = self._reasoning_effort
        if self.settings.env.llm_thinking_budget is not None:
            cache_payload["thinking_budget"] = self.settings.env.llm_thinking_budget
        cache_key = stable_hash(cache_payload)
        cached = self._read_cache(cache_key)
        if cached is not None and "data" in cached:
            self.counters.cache_hits += 1
            return schema.model_validate(cached["data"])

        messages: list[dict[str, str]] = [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ]
        max_repairs = self.settings.llm.max_repair_retries
        last_error: Exception | None = None

        prev_mct = self._max_completion_tokens
        if max_completion_tokens is not None:
            self._max_completion_tokens = max(prev_mct or 0, max_completion_tokens)
        try:
            for attempt in range(max_repairs + 1):
                raw_text, p_tok, c_tok = self._call_with_backoff(
                    messages=messages,
                    temperature=temp,
                    json_schema=schema_dict,
                )
                self.counters.prompt_tokens += p_tok
                self.counters.completion_tokens += c_tok

                cleaned = _strip_code_fences(raw_text)
                try:
                    parsed = json.loads(cleaned)
                    validated = schema.model_validate(parsed)
                    self._write_cache(
                        cache_key,
                        {"data": validated.model_dump(mode="json")},
                    )
                    return validated
                except (json.JSONDecodeError, ValidationError) as exc:
                    last_error = exc
                    if attempt >= max_repairs:
                        break
                    self.counters.repair_retries += 1
                    messages.append({"role": "assistant", "content": raw_text})
                    messages.append(
                        {
                            "role": "user",
                            "content": (
                                "Your previous output failed JSON/schema validation with:\n"
                                f"{exc}\n\n"
                                "Return ONLY valid JSON matching the required schema."
                            ),
                        }
                    )
        finally:
            self._max_completion_tokens = prev_mct

        raise LLMResponseError(
            f"Failed to produce valid {schema.__name__} after "
            f"{max_repairs} repair retries: {last_error}"
        )

    def _call_with_backoff(
        self,
        messages: list[dict[str, str]],
        temperature: float,
        json_schema: dict[str, Any] | None,
    ) -> tuple[str, int, int]:
        max_backoff = self.settings.llm.max_backoff_retries
        base = self.settings.llm.backoff_base_seconds
        retryable_codes = {429, 500, 502, 503, 504}

        for attempt in range(max_backoff + 1):
            t0 = time.monotonic()
            try:
                self.counters.live_calls += 1
                result = self._dispatch_provider(
                    messages=messages,
                    temperature=temperature,
                    json_schema=json_schema,
                )
                elapsed = time.monotonic() - t0
                self._logger.debug(
                    "LLM attempt %d/%d succeeded in %.2fs",
                    attempt + 1,
                    max_backoff + 1,
                    elapsed,
                )
                return result
            except httpx.HTTPStatusError as exc:
                elapsed = time.monotonic() - t0
                status = exc.response.status_code
                self._logger.warning(
                    "LLM attempt %d/%d failed in %.2fs (%s: HTTP %d)",
                    attempt + 1,
                    max_backoff + 1,
                    elapsed,
                    type(exc).__name__,
                    status,
                )
                if status in retryable_codes and attempt < max_backoff:
                    self.counters.backoff_retries += 1
                    wait_s = base * (2**attempt)
                    if status == 429:
                        rl_headers = {
                            k: v
                            for k, v in exc.response.headers.items()
                            if "rate" in k.lower() or "retry" in k.lower()
                        }
                        ra_hdr = exc.response.headers.get("retry-after")
                        if ra_hdr:
                            try:
                                wait_s = max(wait_s, float(ra_hdr) + 0.5)
                            except ValueError:
                                pass
                        m = _RETRY_AFTER_TEXT_RE.search(exc.response.text)
                        if m:
                            wait_s = max(wait_s, float(m.group(1)) + 0.5)
                        body_upper = exc.response.text.upper()
                        limit_type = next(
                            (t for t in ("TPD", "TPM", "RPD", "RPM") if t in body_upper),
                            "UNKNOWN",
                        )
                        self._logger.warning(
                            "429 (%s) wait=%.2fs headers=%s body=%s",
                            limit_type,
                            wait_s,
                            rl_headers,
                            exc.response.text[:400],
                        )
                        if self._on_rate_limit is not None:
                            self._on_rate_limit(limit_type, wait_s, exc.response.text[:300])
                        if limit_type in {"TPD", "RPD"}:
                            raise DailyQuotaExhaustedError(
                                f"Daily cap {limit_type} exhausted (wait={wait_s:.1f}s): {exc.response.text[:300]}"
                            ) from exc
                    elif status == 503 or "UNAVAILABLE" in exc.response.text.upper():
                        self._logger.warning(
                            "503/UNAVAILABLE transient error; backing off %.2fs", wait_s
                        )
                    self._sleep(wait_s)
                    continue
                if status == 429:
                    body_up = exc.response.text.upper()
                    if "TPD" in body_up or "RPD" in body_up:
                        raise DailyQuotaExhaustedError(
                            f"Daily cap exhausted: {exc.response.text[:300]}"
                        ) from exc
                raise LLMResponseError(
                    f"Provider HTTP error {status}: {exc.response.text[:300]}"
                ) from exc
            except httpx.TransportError as exc:
                elapsed = time.monotonic() - t0
                err_str = str(exc)
                is_dns = (
                    "getaddrinfo failed" in err_str.lower()
                    or "nameresolutionerror" in err_str.lower()
                    or "nodename nor servname" in err_str.lower()
                )
                self._logger.warning(
                    "LLM attempt %d/%d failed in %.2fs (%s)",
                    attempt + 1,
                    max_backoff + 1,
                    elapsed,
                    type(exc).__name__,
                )
                if is_dns and attempt >= 1:
                    raise LLMResponseError(
                        f"DNS resolution failed after 2 attempts: {exc}"
                    ) from exc
                if attempt < max_backoff:
                    self.counters.backoff_retries += 1
                    self._sleep(base * (2**attempt))
                    continue
                raise LLMResponseError(f"Provider transport/timeout error: {exc}") from exc

        raise LLMResponseError("Exhausted backoff retries")

    def _dispatch_provider(
        self,
        messages: list[dict[str, str]],
        temperature: float,
        json_schema: dict[str, Any] | None,
    ) -> tuple[str, int, int]:
        provider = self.settings.env.llm_provider
        if provider == "gemini":
            return self._call_gemini(messages, temperature, json_schema)
        if provider == "openai_compatible":
            return self._call_openai_compatible(messages, temperature, json_schema)
        if provider == "ollama":
            return self._call_ollama(messages, temperature, json_schema)
        raise LLMResponseError(f"Unsupported LLM_PROVIDER: {provider}")

    def _call_gemini(
        self,
        messages: list[dict[str, str]],
        temperature: float,
        json_schema: dict[str, Any] | None,
    ) -> tuple[str, int, int]:
        api_key = self.settings.env.gemini_api_key
        if api_key is None:
            raise LLMResponseError("GEMINI_API_KEY is not configured")

        model = self.settings.env.llm_model
        url = (
            f"https://generativelanguage.googleapis.com/v1beta/models/"
            f"{model}:generateContent"
        )
        system_parts = [
            {"text": m["content"]} for m in messages if m["role"] == "system"
        ]
        contents = [
            {
                "role": "model" if m["role"] == "assistant" else "user",
                "parts": [{"text": m["content"]}],
            }
            for m in messages
            if m["role"] != "system"
        ]
        gen_cfg: dict[str, Any] = {"temperature": temperature}
        if self.settings.env.llm_thinking_budget is not None:
            gen_cfg["thinkingConfig"] = {
                "thinkingBudget": self.settings.env.llm_thinking_budget
            }
        if json_schema is not None:
            gen_cfg["responseMimeType"] = "application/json"
            gen_cfg["responseJsonSchema"] = json_schema

        body: dict[str, Any] = {
            "contents": contents,
            "generationConfig": gen_cfg,
        }
        if system_parts:
            body["systemInstruction"] = {"parts": system_parts}

        resp = self._http.post(
            url,
            headers={
                "Content-Type": "application/json",
                "x-goog-api-key": api_key.get_secret_value(),
            },
            json=body,
        )
        resp.raise_for_status()
        data = resp.json()

        candidates = data.get("candidates") or []
        if not candidates:
            raise LLMResponseError("Gemini response contained no candidates")
        parts = candidates[0].get("content", {}).get("parts", [])
        text = "".join(p.get("text", "") for p in parts)
        usage = data.get("usageMetadata", {})
        return (
            text,
            int(usage.get("promptTokenCount", 0)),
            int(usage.get("candidatesTokenCount", 0)),
        )

    def _call_openai_compatible(
        self,
        messages: list[dict[str, str]],
        temperature: float,
        json_schema: dict[str, Any] | None,
    ) -> tuple[str, int, int]:
        api_key = self.settings.env.openai_api_key
        if api_key is None:
            raise LLMResponseError("OPENAI_API_KEY is not configured")

        base_url = _validate_base_url(self.settings.env.openai_base_url)
        url = f"{base_url}/chat/completions"
        self._logger.info("Calling OpenAI-compatible host=%s", urlparse(url).hostname)
        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {api_key.get_secret_value()}",
        }
        provider_model = (
            self.settings.env.llm_provider,
            self.settings.env.llm_model,
        )

        is_cloudflare = "cloudflare.com" in base_url

        def _apply_token_limit(payload: dict[str, Any]) -> None:
            if is_cloudflare:
                payload["max_tokens"] = self._max_completion_tokens or 1500
            elif self._max_completion_tokens is not None:
                payload["max_completion_tokens"] = self._max_completion_tokens

        def _prepare_json_object_body(base_msgs: list[dict[str, str]]) -> dict[str, Any]:
            fallback_messages = [dict(m) for m in base_msgs]
            has_json_word = any(
                "json" in m["content"].lower() for m in fallback_messages
            )
            if not has_json_word:
                if fallback_messages and fallback_messages[0]["role"] == "system":
                    fallback_messages[0]["content"] += " Respond in JSON."
                else:
                    fallback_messages.insert(
                        0, {"role": "system", "content": "Respond in JSON."}
                    )
            out_body: dict[str, Any] = {
                "model": self.settings.env.llm_model,
                "messages": fallback_messages,
                "temperature": temperature,
                "response_format": {"type": "json_object"},
            }
            _apply_token_limit(out_body)
            if self._reasoning_effort is not None:
                out_body["reasoning_effort"] = self._reasoning_effort
            return out_body

        if json_schema is not None and provider_model in self._json_schema_unsupported:
            resp = self._http.post(
                url, headers=headers, json=_prepare_json_object_body(messages)
            )
            if resp.status_code == 400 and "json_validate_failed" in resp.text:
                plain_body = _prepare_json_object_body(messages)
                plain_body.pop("response_format", None)
                resp = self._http.post(url, headers=headers, json=plain_body)
        else:
            body: dict[str, Any] = {
                "model": self.settings.env.llm_model,
                "messages": messages,
                "temperature": temperature,
            }
            _apply_token_limit(body)
            if self._reasoning_effort is not None:
                body["reasoning_effort"] = self._reasoning_effort
            if json_schema is not None:
                body["response_format"] = {
                    "type": "json_schema",
                    "json_schema": {
                        "name": "response",
                        "strict": True,
                        "schema": json_schema,
                    },
                }

            resp = self._http.post(url, headers=headers, json=body)
            if json_schema is not None and resp.status_code in {400, 422}:
                self._logger.info(
                    "json_schema rejected (HTTP %d); falling back to json_object",
                    resp.status_code,
                )
                self._json_schema_unsupported.add(provider_model)
                resp = self._http.post(
                    url, headers=headers, json=_prepare_json_object_body(messages)
                )
                if resp.status_code == 400 and "json_validate_failed" in resp.text:
                    plain_body = _prepare_json_object_body(messages)
                    plain_body.pop("response_format", None)
                    resp = self._http.post(url, headers=headers, json=plain_body)

        resp.raise_for_status()
        data = resp.json()

        choices = data.get("choices") or []
        if not choices:
            raise LLMResponseError("OpenAI-compatible response contained no choices")
        if choices[0].get("finish_reason") == "length":
            raise LLMResponseError(
                "OpenAI-compatible response truncated (finish_reason=length)"
            )
        text = choices[0].get("message", {}).get("content", "") or ""
        usage = data.get("usage", {})
        return (
            text,
            int(usage.get("prompt_tokens", 0)),
            int(usage.get("completion_tokens", 0)),
        )

    def _call_ollama(
        self,
        messages: list[dict[str, str]],
        temperature: float,
        json_schema: dict[str, Any] | None,
    ) -> tuple[str, int, int]:
        base_url = self.settings.env.ollama_base_url.rstrip("/")
        url = f"{base_url}/api/chat"
        body: dict[str, Any] = {
            "model": self.settings.env.llm_model,
            "messages": messages,
            "stream": False,
            "options": {"temperature": temperature},
        }
        if json_schema is not None:
            body["format"] = json_schema

        resp = self._http.post(url, json=body)
        resp.raise_for_status()
        data = resp.json()
        text = data.get("message", {}).get("content", "") or ""
        return (
            text,
            int(data.get("prompt_eval_count", 0)),
            int(data.get("eval_count", 0)),
        )
