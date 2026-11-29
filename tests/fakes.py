"""Offline fake LLM for deterministic unit and pipeline tests."""

from __future__ import annotations

from collections import deque
from typing import Any, Callable, TypeVar

from pydantic import BaseModel

from quotegraph.core.llm_client import LLMCounters

T = TypeVar("T", bound=BaseModel)


class FakeLLM:
    """Scripted drop-in replacement for LLMClient in offline tests."""

    def __init__(
        self,
        responses: list[Any] | None = None,
        responder: Callable[[str, str, type[BaseModel] | None], Any] | None = None,
    ) -> None:
        self._queue: deque[Any] = deque(responses or [])
        self._responder = responder
        self.counters = LLMCounters()
        self.calls: list[dict[str, Any]] = []

    def generate_text(
        self,
        system: str,
        user: str,
        temperature: float | None = None,
    ) -> str:
        self.calls.append(
            {
                "kind": "text",
                "system": system,
                "user": user,
                "temperature": temperature,
            }
        )
        self.counters.live_calls += 1
        if self._responder is not None:
            result = self._responder(system, user, None)
        elif self._queue:
            result = self._queue.popleft()
        else:
            raise AssertionError("FakeLLM has no scripted text response left")

        if isinstance(result, Exception):
            raise result
        return str(result)

    def generate_json(
        self,
        system: str,
        user: str,
        schema: type[T],
        temperature: float | None = None,
        max_completion_tokens: int | None = None,
    ) -> T:
        self.calls.append(
            {
                "kind": "json",
                "system": system,
                "user": user,
                "schema": schema.__name__,
                "temperature": temperature,
            }
        )
        self.counters.live_calls += 1
        if self._responder is not None:
            result = self._responder(system, user, schema)
        elif self._queue:
            result = self._queue.popleft()
        else:
            raise AssertionError(
                f"FakeLLM has no scripted JSON response left for {schema.__name__}"
            )

        if isinstance(result, Exception):
            raise result
        if isinstance(result, schema):
            return result
        if isinstance(result, str):
            return schema.model_validate_json(result)
        return schema.model_validate(result)
