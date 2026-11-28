# QuoteGraph

A neuro-symbolic, self-improving quotation agent for small businesses: Hybrid RAG + GraphRAG dependency resolution + deterministic Python pricing + LLM agents + win/loss lesson memory + human-in-the-loop (HITL).

## Setup (Windows 11 / PowerShell / Python 3.11)

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
# Edit .env to set LLM_PROVIDER, LLM_MODEL, and your API key
```

## Tests and Smoke Check

```powershell
pytest
python -m scripts.smoke_llm
```
