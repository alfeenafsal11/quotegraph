# QuoteGraph — Architectural & Process Decisions

Log of deviations, deferrals, and clarifications from the base specification.

## D-001 (P0): Phase-scoped dependency pinning in `requirements.txt`
- **Context:** `IMPLEMENTATION_PLAN.md` specifies a full stack including `torch`, `sentence-transformers`, `chromadb`, `docling`, `rank_bm25`, `reportlab`, and `streamlit`.
- **Decision:** Pin only P0 dependencies (`pydantic`, `pyyaml`, `python-dotenv`, `httpx`, `pytest`, `hypothesis`) in `requirements.txt` during P0, and use `httpx` as the unified HTTP client for the three LLM provider adapters (Gemini, OpenAI-compatible, Ollama). Heavy ML/PDF/UI dependencies (`networkx`, `torch`, `sentence-transformers`, `chromadb`, `docling`, `streamlit`, `reportlab`) will be added and pinned in the phases that first use them.
- **Approved by:** User (P0 approval adjustments).

## D-002 (P0): Groq (`openai_compatible`) as live provider; Gemini live status
- **Context:** During G0 verification, Gemini `gemini-2.5-flash` returned HTTP 404 (no longer available to new users), and `gemini-3.8-flash` returned HTTP 503 (`UNAVAILABLE` — high demand) across plain, `responseSchema`, and `thinkingBudget=0` diagnostic calls (`scripts/diag_gemini.py`). OpenAI `gpt-4o-mini` returned HTTP 429 (`credit_balance_exhausted`).
- **Decision:** Use Groq (`https://api.groq.com/openai/v1`, model `openai/gpt-oss-120b`) via the existing `openai_compatible` adapter as the verified live provider for G0. Added automatic fallback in `_call_openai_compatible` from `response_format={"type": "json_schema", ...}` (HTTP 400/422) to `response_format={"type": "json_object"}` with `"JSON"` ensured in the prompt. No cross-provider failover was added.
- **Status:** `openai_compatible` (Groq `openai/gpt-oss-120b`) verified live; Gemini adapter is **mocked only, live NOT VERIFIED**; Ollama adapter is **mocked only, live NOT RUN**.
