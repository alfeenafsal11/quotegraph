"""Diagnostic script for Gemini API models and generateContent latency/modes."""

from __future__ import annotations

import os
import sys
import time
from pathlib import Path

_SRC = Path(__file__).resolve().parents[1] / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

import httpx

from quotegraph.core.config import load_settings


def _post_diag(
    client: httpx.Client,
    url: str,
    headers: dict[str, str],
    body: dict,
    label: str,
) -> None:
    t0 = time.monotonic()
    try:
        resp = client.post(url, headers=headers, json=body)
        elapsed = time.monotonic() - t0
        print(f"[{label}] status={resp.status_code} elapsed={elapsed:.2f}s")
        if resp.status_code == 200:
            data = resp.json()
            cands = data.get("candidates") or []
            parts = cands[0].get("content", {}).get("parts", []) if cands else []
            text = "".join(p.get("text", "") for p in parts)
            print(f"[{label}] text={text!r}")
        else:
            if resp.status_code == 429:
                body_up = resp.text.upper()
                ltype = next((t for t in ("TPD", "TPM", "RPD", "RPM") if t in body_up), "UNKNOWN")
                print(f"[{label}] 429_limit_type={ltype}")
            print(f"[{label}] error={resp.text[:400]}")
    except Exception as exc:
        elapsed = time.monotonic() - t0
        print(f"[{label}] exception={type(exc).__name__}: {exc} elapsed={elapsed:.2f}s")


def main() -> int:
    settings = load_settings()
    api_key = settings.env.gemini_api_key
    if api_key is None:
        print("GEMINI_API_KEY is not set.")
        return 2

    model = (
        os.getenv("LLM_MODEL")
        or (
            settings.env.llm_model
            if settings.env.llm_provider == "gemini"
            else "gemini-3.8-flash"
        )
    )
    if model.startswith("models/"):
        model = model[len("models/") :]
    headers = {
        "Content-Type": "application/json",
        "x-goog-api-key": api_key.get_secret_value(),
    }

    with httpx.Client(timeout=120.0) as client:
        # (a) GET models list, print model IDs only
        t0 = time.monotonic()
        try:
            r = client.get(
                "https://generativelanguage.googleapis.com/v1beta/models",
                headers={"x-goog-api-key": api_key.get_secret_value()},
            )
            print(f"[models] status={r.status_code} elapsed={time.monotonic() - t0:.2f}s")
            if r.status_code == 200:
                ids = [m.get("name", "") for m in r.json().get("models", [])]
                print(f"[models] count={len(ids)}")
                for mid in ids[:30]:
                    print(f"  {mid}")
                if len(ids) > 30:
                    print(f"  ... ({len(ids) - 30} more)")
            else:
                print(f"[models] error={r.text[:300]}")
        except Exception as exc:
            print(f"[models] exception={type(exc).__name__}: {exc}")

        gen_url = (
            f"https://generativelanguage.googleapis.com/v1beta/models/"
            f"{model}:generateContent"
        )
        print(f"\nTesting generateContent on model={model} (timeout=120s):")

        # (b) without schema
        _post_diag(
            client,
            gen_url,
            headers,
            {
                "contents": [{"role": "user", "parts": [{"text": "Reply with the word OK"}]}],
                "generationConfig": {"temperature": 0.0},
            },
            "plain",
        )

        # (c) with responseSchema
        _post_diag(
            client,
            gen_url,
            headers,
            {
                "contents": [{"role": "user", "parts": [{"text": "Reply with the word OK"}]}],
                "generationConfig": {
                    "temperature": 0.0,
                    "responseMimeType": "application/json",
                    "responseSchema": {
                        "type": "OBJECT",
                        "properties": {"reply": {"type": "STRING"}},
                        "required": ["reply"],
                    },
                },
            },
            "responseSchema",
        )

        # (d) minimal thinking budget
        _post_diag(
            client,
            gen_url,
            headers,
            {
                "contents": [{"role": "user", "parts": [{"text": "Reply with the word OK"}]}],
                "generationConfig": {
                    "temperature": 0.0,
                    "thinkingConfig": {"thinkingBudget": 0},
                },
            },
            "thinkingBudget=0",
        )

    return 0


if __name__ == "__main__":
    sys.exit(main())
