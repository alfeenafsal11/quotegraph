# QuoteGraph — Architectural & Process Decisions

Log of deviations, deferrals, and clarifications from the base specification.

## D-001 (P0): Phase-scoped dependency pinning in `requirements.txt`
- **Context:** `IMPLEMENTATION_PLAN.md` specifies a full stack including `torch`, `sentence-transformers`, `chromadb`, `docling`, `rank_bm25`, `reportlab`, and `streamlit`.
- **Decision:** Pin only P0 dependencies (`pydantic`, `pyyaml`, `python-dotenv`, `httpx`, `pytest`, `hypothesis`) in `requirements.txt` during P0, and use `httpx` as the unified HTTP client for the three LLM provider adapters (Gemini, OpenAI-compatible, Ollama). Heavy ML/PDF/UI dependencies (`networkx`, `torch`, `sentence-transformers`, `chromadb`, `docling`, `streamlit`, `reportlab`) will be added and pinned in the phases that first use them.
- **Approved by:** User (P0 approval adjustments).
