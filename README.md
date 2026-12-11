# QuoteGraph

A constraint-aware GraphRAG and deterministic pricing system for human-in-the-loop (HITL) commercial quotation. QuoteGraph transforms unstructured client requests (`.txt`, `.eml`, `.pdf`) into constraint-verified, `Decimal`-exact quotes and client-ready PDF proposals across multi-hop catalog dependencies, mutual exclusions, tiered pricing, and margin/tax rules.

**Live WebApp:** https://quotegraph.streamlit.app/
---

## Architecture & Actions Implemented

1. **Multi-Format Request Ingestion (`src/quotegraph/ingest/parser.py`)**
   - Parses plain text, email threads (`.eml`), and PDFs with embedded tables (via PyMuPDF).
2. **Hybrid Catalog Retrieval (`src/quotegraph/retrieval/`)**
   - Combines BM25 (`rank_bm25`) and dense vector search (`sentence-transformers` + `chromadb`) using Reciprocal Rank Fusion (RRF) and cross-encoder reranking (`R0`–`R4` retrieval arms).
3. **Knowledge Graph & Constraint Resolution (`src/quotegraph/kg/`)**
   - Models items, categories, `REQUIRES` chains (up to depth 3), and symmetric `EXCLUDES` edges as a validated NetworkX DAG.
   - Computes deterministic transitive dependency closure with provenance (`added_because`) and flags exclusion or quantity-bound conflicts (`needs_review`) instead of silently dropping or clamping items.
4. **Deterministic `Decimal` Pricing & PDF Export (`src/quotegraph/pricing/`)**
   - Enforces item-over-category tier brackets, bundle discounts (non-stacking max), order discounts with cap, rush surcharges, mixed tax classes with largest-remainder cent allocation, and margin floors.
   - Generates verified PDF proposals via ReportLab whose totals match the structured quote JSON to the cent.
5. **LLM Agents, Faithfulness Guard & Episode Memory (`src/quotegraph/agents/`, `src/quotegraph/memory/`)**
   - Runs structured extraction, item selection, and faithfulness-checked proposal writing (with retry on numeric/clause violations).
   - Logs human-approved quotes and edit operations (`EpisodeStore`) in SQLite for downstream lesson memory.
6. **Streamlit HITL Workbench (`app/streamlit_app.py`)**
   - Supports all three benchmark domains (`it_agency`, `machinery`, `events`), file uploads, live A4 LLM mode or offline deterministic/gold-seed mode, interactive line-item editing, 2-hop KG context inspection, episode logging, and verified PDF download.

---

## Benchmark & Evaluation Results

All benchmark artifacts and tables are stored in [`reports/tables/`](reports/tables/).

### 1. Dataset Statistics (`T1_dataset_stats`)

| Domain | Items | `REQUIRES` | `EXCLUDES` | Bundles | Requests | Rendered | Depth >= 2 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `events` | 100 | 40 | 14 | 9 | 150 | 98 | 90 |
| `it_agency` | 100 | 40 | 14 | 9 | 150 | 98 | 79 |
| `machinery` | 100 | 40 | 14 | 9 | 150 | 98 | 88 |

### 2. Retrieval Ablation (`E2` — `T2_retrieval`)

| Domain | Arm | R@1 | R@3 | R@5 | R@10 | MRR | nDCG@10 |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `events` | R0 (BM25) | 0.932 | 1.000 | 1.000 | 1.000 | 0.966 | 0.975 |
| `events` | R4 (Hybrid + Rerank) | 0.985 | 1.000 | 1.000 | 1.000 | 0.992 | 0.994 |
| `it_agency` | R0 (BM25) | 0.979 | 1.000 | 1.000 | 1.000 | 0.989 | 0.992 |
| `it_agency` | R4 (Hybrid + Rerank) | 0.993 | 1.000 | 1.000 | 1.000 | 0.997 | 0.997 |
| `machinery` | R0 (BM25) | 0.993 | 1.000 | 1.000 | 1.000 | 0.997 | 0.998 |
| `machinery` | R4 (Hybrid + Rerank) | 0.993 | 1.000 | 1.000 | 1.000 | 0.997 | 0.998 |

*(Full `R0`–`R4` breakdown in [`reports/tables/T2_retrieval.md`](reports/tables/T2_retrieval.md).)*

### 3. End-to-End Pipeline Ablation (`E3` — `T3_pipeline`)

| Domain | Mode | Arm | DepRecall | D1 / D2 / D3 | SilentExcl | TotalEM | MAPE |
| --- | --- | --- | ---: | --- | ---: | ---: | ---: |
| `events` | `e2e` | A0–A3 (baselines) | 0.018 | 0.000 / 0.000 / 0.030 | 3 | 0.000–0.100 | 0.548–0.854 |
| `events` | `e2e` | **A4 (QuoteGraph)** | **0.852** | **1.000 / 0.700 / 0.939** | **0** | **0.250** | **0.424** |
| `events` | `gold` | **A4 (QuoteGraph)** | **1.000** | **1.000 / 1.000 / 1.000** | **0** | **1.000** | **0.000** |
| `it_agency` | `e2e` | A0–A3 (baselines) | 0.049–0.098 | 0.000 / 0.071–0.214 / 0.000–0.040 | 2 | 0.000–0.100 | 0.504–0.935 |
| `it_agency` | `e2e` | **A4 (QuoteGraph)** | **0.854** | **1.000 / 1.000 / 0.760** | **0** | **0.200** | **0.302** |
| `it_agency` | `gold` | **A4 (QuoteGraph)** | **1.000** | **1.000 / 1.000 / 1.000** | **0** | **1.000** | **0.000** |
| `machinery` | `e2e` | A0–A3 (baselines) | 0.061–0.091 | 0.000 / 0.111–0.167 / 0.000 | 2 | 0.000–0.150 | 0.508–0.953 |
| `machinery` | `e2e` | **A4 (QuoteGraph)** | **1.000** | **1.000 / 1.000 / 1.000** | **0** | **0.250** | **0.345** |
| `machinery` | `gold` | **A4 (QuoteGraph)** | **1.000** | **1.000 / 1.000 / 1.000** | **0** | **1.000** | **0.000** |

*(Full per-arm table in [`reports/tables/T3_pipeline.md`](reports/tables/T3_pipeline.md).)*

![Dependency Recall by Depth](reports/tables/F2_dep_recall_by_depth.png)

### 4. Writer Numeric Faithfulness (`E4` — `T4_faithfulness`)

| Domain | N | ViolBefore | ViolAfter | ClauseValid | SectionCov |
| --- | ---: | ---: | ---: | ---: | ---: |
| `events` | 10 | 0.400 | 0.400 | 1.000 | 0.800 |
| `it_agency` | 10 | 0.900 | 0.700 | 1.000 | 0.800 |
| `machinery` | 10 | 0.800 | 0.700 | 1.000 | 0.500 |

---

## Setup (Windows 11 / PowerShell / Python 3.11)

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
# Edit .env to set LLM_PROVIDER, LLM_MODEL, and your API key
```

## Tests, Smoke Check & Streamlit App

```powershell
# Run full unit, property, data-validator, and leakage test suite (94/94 passing)
.\.venv\Scripts\pytest.exe -v

# Optional: verify live LLM provider connectivity
.\.venv\Scripts\python.exe -m scripts.smoke_llm

# Launch the Streamlit HITL Workbench
.\.venv\Scripts\streamlit.exe run app/streamlit_app.py
```
