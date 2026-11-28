# Phase P0 report

## Gate checklist

| Item | Status (PASS/FAIL/NOT RUN) | Command | Evidence (file or pasted raw output) |
|---|---|---|---|
| `pytest -v` (9 named tests incl. `json_schema` fallback, cache key, repair, backoff, 3 adapters, `SecretStr`) | PASS | `.\.venv\Scripts\pytest.exe -v` | `9 passed in 0.98s` (raw output below) |
| Live smoke (`openai_compatible` / Groq `openai/gpt-oss-120b`) run 1 & run 2 | PASS | `.\.venv\Scripts\python.exe -m scripts.smoke_llm` (twice) | Run 1: `live_calls=1 cache_hits=1`; Run 2: `live_calls=0 cache_hits=2` (raw output below) |
| Gemini diagnostic (`scripts/diag_gemini.py`) | FAIL (live) | `.\.venv\Scripts\python.exe -m scripts.diag_gemini` | `GET /models` 200 (50 models); `gemini-3.8-flash` returned HTTP 503 `UNAVAILABLE` on plain, `responseSchema`, and `thinkingBudget=0`. **Gemini adapter: mocked only, live NOT VERIFIED.** |
| Ollama adapter | NOT RUN (live) | — | **Ollama adapter: mocked only, live NOT RUN** (tested via `MockTransport` in `pytest`). |
| `.env` exists, gitignored, untracked, secret scan clean | PASS | `Test-Path .env`, `git status --short`, `git check-ignore -v .env`, `git grep -nE "gsk_\|AIza\|sk-"` | `True`; `.gitignore:2:.env\t.env`; `.env` not in `git status`; no secrets in `git grep` |

### Raw terminal output

```text
$ .\.venv\Scripts\pytest.exe -v
============================= test session starts =============================
platform win32 -- Python 3.11.6, pytest-9.2.0, pluggy-1.7.0 -- D:\PROJECTS\quotegraph\.venv\Scripts\python.exe
cachedir: .pytest_cache
hypothesis profile 'default'
rootdir: D:\PROJECTS\quotegraph
configfile: pyproject.toml
testpaths: tests
plugins: anyio-4.16.0, hypothesis-6.170.23
collecting ... collected 9 items

tests/test_llm_client.py::test_secret_str_never_leaks_in_repr_or_logs PASSED [ 11%]
tests/test_llm_client.py::test_cache_key_includes_model_and_schema PASSED [ 22%]
tests/test_llm_client.py::test_cache_hit_miss_and_key_dimensions PASSED  [ 33%]
tests/test_llm_client.py::test_repair_retry_passes_validation_error_and_caches_only_valid PASSED [ 44%]
tests/test_llm_client.py::test_schema_rejection_after_max_retries_never_caches PASSED [ 55%]
tests/test_llm_client.py::test_backoff_on_rate_limit_and_exhaustion PASSED [ 66%]
tests/test_llm_client.py::test_all_three_provider_adapters_mocked_http PASSED [ 77%]
tests/test_llm_client.py::test_openai_compatible_json_schema_fallback_to_json_object PASSED [ 88%]
tests/test_llm_client.py::test_load_settings_defaults PASSED             [100%]

============================== 9 passed in 0.98s ==============================

$ .\.venv\Scripts\python.exe -m scripts.diag_gemini
[models] status=200 elapsed=0.64s
[models] count=50
  models/gemini-2.5-flash
  models/gemini-2.5-pro
  models/gemini-2.5-flash-preview-tts
  models/gemini-2.5-pro-preview-tts
  models/gemma-4-26b-a4b-it
  models/gemma-4-31b-it
  models/gemini-flash-latest
  models/gemini-flash-lite-latest
  models/gemini-pro-latest
  models/gemini-2.5-flash-lite
  models/gemini-2.5-flash-image
  models/gemini-3-flash-preview
  models/gemini-3.1-pro-preview
  models/gemini-3.1-pro-preview-customtools
  models/gemini-3.1-flash-lite-preview
  models/gemini-3.1-flash-lite
  models/gemini-3-pro-image-preview
  models/gemini-3-pro-image
  models/nano-banana-pro-preview
  models/gemini-3.1-flash-image-preview
  models/gemini-3.1-flash-image
  models/gemini-3.1-flash-lite-image
  models/gemini-nano-banana-2.1
  models/gemini-3.5-flash
  models/gemini-3.5-flash-lite
  models/gemini-omni-flash-preview
  models/gemini-omni-1.1-flash
  models/gemini-omni-1.2-flash
  models/gemini-3.5-transcribe
  models/gemini-3.6-flash
  ... (20 more)

Testing generateContent on model=gemini-3.8-flash (timeout=120s):
[plain] status=503 elapsed=98.30s
[plain] error={
  "error": {
    "code": 503,
    "message": "This model is currently experiencing high demand. Spikes in demand are usually temporary. Please try again later.",
    "status": "UNAVAILABLE"
  }
}

[responseSchema] status=503 elapsed=78.42s
[responseSchema] error={
  "error": {
    "code": 503,
    "message": "This model is currently experiencing high demand. Spikes in demand are usually temporary. Please try again later.",
    "status": "UNAVAILABLE"
  }
}

[thinkingBudget=0] status=503 elapsed=35.75s
[thinkingBudget=0] error={
  "error": {
    "code": 503,
    "message": "This model is currently experiencing high demand. Spikes in demand are usually temporary. Please try again later.",
    "status": "UNAVAILABLE"
  }
}

$ .\.venv\Scripts\python.exe -c "... GET /models (Groq) ..."
status= 200
allam-2-7b
canopylabs/orpheus-arabic-saudi
canopylabs/orpheus-v1-english
meta-llama/llama-prompt-guard-2-22m
meta-llama/llama-prompt-guard-2-86m
openai/gpt-oss-120b
openai/gpt-oss-20b
openai/gpt-oss-safeguard-20b
qwen/qwen3.8-27b
whisper-large-v3
whisper-large-v3-turbo

$ .\.venv\Scripts\python.exe -m scripts.smoke_llm
2026-11-28 13:36:45 | INFO | quotegraph.llm_client | json_schema rejected (HTTP 400); falling back to json_object
provider=openai_compatible model=openai/gpt-oss-120b
validated_output={"status":"ok","items":["smoke_item"]}
counters: live_calls=1 cache_hits=1 repair_retries=0 prompt_tokens=128 completion_tokens=74

$ .\.venv\Scripts\python.exe -m scripts.smoke_llm
provider=openai_compatible model=openai/gpt-oss-120b
validated_output={"status":"ok","items":["smoke_item"]}
counters: live_calls=0 cache_hits=2 repair_retries=0 prompt_tokens=0 completion_tokens=0

$ git grep -nE "gsk_|AIza|sk-"
src/quotegraph/core/config.py:15:    """LLM runtime, retry, and disk-cache settings."""

$ git status --short
 M pyproject.toml
 M reports/phase_P0.md
 M scripts/smoke_llm.py
 M src/quotegraph/core/llm_client.py
 M tests/test_llm_client.py
?? scripts/diag_gemini.py
```

## Metrics produced (paths to JSON/MD)
- None (scaffolding phase).

## Deviations from spec (or "none")
- **D-001** in [docs/decisions.md](file:///d:/PROJECTS/quotegraph/docs/decisions.md): P0-only dependency pinning with `httpx`.
- **D-002** in [docs/decisions.md](file:///d:/PROJECTS/quotegraph/docs/decisions.md): Groq (`openai_compatible`, `openai/gpt-oss-120b`) as verified live provider with `json_schema` → `json_object` fallback; Gemini adapter mocked only (live 503).

## Open issues / known weaknesses
- Gemini live `generateContent` on `gemini-3.8-flash` returned HTTP 503 (`UNAVAILABLE`) during G0; Gemini adapter is marked **mocked only, live NOT VERIFIED**.
- Ollama adapter is **mocked only, live NOT RUN**.
