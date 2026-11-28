# QuoteGraph — Minimal Project Structure

Designed for a solo academic project: one package, flat modules, no services. Anything not listed here should not be created without a reason logged in `docs/decisions.md`.

```
quotegraph/
├── README.md                      # setup, run, reproduce commands
├── requirements.txt               # pinned versions
├── pyproject.toml                 # package metadata + pytest config (pythonpath=src)
├── .env.example                   # LLM_PROVIDER, LLM_MODEL, API keys (never commit .env)
├── .gitignore                     # .env, data/external/, data/stores/, __pycache__/
│
├── config/
│   ├── settings.yaml              # models, k-values, RRF k, thresholds, seeds, stacking defaults
│   └── domains/
│       ├── it_agency.yaml         # generation spec: categories, tax classes, segments, structure targets
│       ├── machinery.yaml
│       ├── events.yaml
│       └── micro_domain.yaml      # 4th domain for E7 (config-only onboarding)
│
├── docs/
│   ├── IMPLEMENTATION_PLAN.md     # the spec (copied in from this package)
│   ├── DFD.md
│   ├── PROJECT_STRUCTURE.md
│   ├── DATASETS.md
│   └── decisions.md               # deviation log; the agent appends, the human approves
│
├── data/
│   ├── synthetic/
│   │   └── <domain>/              # one folder per domain
│   │       ├── catalog.json       # items, aliases
│   │       ├── relations.json     # REQUIRES, EXCLUDES, BUNDLES_WITH
│   │       ├── rules.json         # tiers, discount rules, tax, surcharge, floor
│   │       ├── clauses.json       # policy/terms text with structured values
│   │       ├── requests.jsonl     # client text + gold needs/items/quote + split tag
│   │       ├── pdf/               # rendered PDF requests (subset)
│   │       └── sim/               # hidden_policies.yaml, buyer_profiles.yaml  (runtime must NOT read)
│   ├── external/                  # Enron sample, RFP PDFs, CaSiNo (gitignored)
│   └── stores/                    # chroma/, episodes.sqlite, llm_cache/ (gitignored)
│
├── src/quotegraph/
│   ├── core/
│   │   ├── schema.py              # all Pydantic models
│   │   ├── config.py              # settings loader
│   │   ├── llm_client.py          # providers, retry/repair, disk cache, counters
│   │   └── util.py                # seeding, logging, hashing
│   ├── kg/
│   │   ├── builder.py             # load_domain, build_graph, validate_graph
│   │   ├── resolver.py            # transitive closure, conflicts, qty rules
│   │   └── subgraph.py            # 2-hop expansion, context text
│   ├── pricing/
│   │   └── engine.py              # Decimal pricing, traces, margin
│   ├── ingest/
│   │   └── parser.py              # txt/eml/pdf → normalized markdown
│   ├── retrieval/
│   │   ├── embedder.py
│   │   ├── index.py               # Chroma + BM25 builders
│   │   ├── fusion.py              # RRF
│   │   ├── reranker.py
│   │   └── retriever.py           # facade: search(query, k)
│   ├── agents/                    # ← all LLM-backed agents live here
│   │   ├── extraction_agent.py
│   │   ├── selector_agent.py
│   │   ├── writer_agent.py        # proposal, email, follow-up + faithfulness check
│   │   ├── adjuster_agent.py      # lessons → AdjustmentProposals
│   │   ├── reflection_agent.py    # edits + outcome → Lessons
│   │   └── negotiation_agent.py   # stretch (P8)
│   ├── memory/
│   │   ├── episodes.py            # SQLite episodes, edit_ops, context_tags
│   │   └── lessons.py             # lifecycle, utility, retrieval
│   ├── simulation/                # ← only module allowed to read data/**/sim/
│   │   ├── sim_human.py
│   │   └── sim_buyer.py
│   ├── prompts/                   # *.md prompt templates, one per agent
│   └── pipeline.py                # state machine; arm flags A0–A4
│
├── app/
│   └── streamlit_app.py           # HITL UI
│
├── scripts/                       # CLI entry points (python -m scripts.<name>)
│   ├── fetch_external.py
│   ├── generate_catalogs.py
│   ├── generate_requests.py
│   ├── make_noisy_set.py
│   ├── build_indexes.py
│   ├── eval_extraction.py         # E1
│   ├── eval_retrieval.py          # E2
│   ├── eval_pipeline.py           # E3, E4
│   ├── eval_learning.py           # E5
│   ├── eval_negotiation.py        # E6 (stretch)
│   └── make_tables.py             # Markdown + LaTeX tables, figures
│
├── tests/
│   ├── fakes.py                   # FakeLLM
│   ├── fixtures/mini_domain.yaml  # tiny hand-checked domain
│   ├── test_llm_client.py
│   ├── test_graph.py              # builder + validators
│   ├── test_resolver.py
│   ├── test_pricing_golden.py
│   ├── test_pricing_properties.py # hypothesis
│   ├── test_data_validators.py
│   ├── test_retrieval.py
│   ├── test_faithfulness.py       # tamper tests
│   ├── test_lessons.py            # lifecycle, validators, blocked adjustments
│   └── test_no_leakage.py         # runtime code must not read sim/
│
└── reports/                       # gate reports + results (commit these)
    ├── phase_P0.md … phase_P9.md  # gate evidence: commands, raw output, pass/fail
    ├── dataset_stats.md
    ├── results/                   # *.json from each experiment
    └── tables/                    # *.md and *.tex, figures
```

## Rules of the layout

1. **Dependency direction:** `core` ← `kg`, `pricing`, `retrieval`, `ingest` ← `memory` ← `agents` ← `pipeline` ← `app`, `scripts`. Lower layers never import higher ones.
2. **LLM calls only in `agents/`** (through `core/llm_client.py`). `kg/`, `pricing/`, `retrieval/`, `memory/` are LLM-free and unit-testable offline. Exception: `scripts/generate_*.py` call agents-style LLM prompts for dataset text only.
3. **`simulation/` is the only runtime module that may read `data/**/sim/`.** `tests/test_no_leakage.py` enforces this.
4. **Prompts are files** (`src/quotegraph/prompts/*.md`), not strings buried in code, so changes show up in diffs.
5. **Every phase writes `reports/phase_Px.md`** with the exact commands run and raw output. This is the evidence the human reviews.
6. **No new top-level folders or frameworks** without a `docs/decisions.md` entry.

## Deliberately absent (and why)

| Not included | Reason |
|---|---|
| LangChain / LangGraph / CrewAI | A plain-Python state machine is easier to test and to explain in a paper; it maps to LangGraph later if wanted |
| Docker, microservices, Neo4j server | Single-machine academic scale; NetworkX and Chroma are enough |
| Notebooks as source of truth | Experiments must be scriptable and reproducible; notebooks are optional for plots only |
| Separate "pricing agent" | Pricing is deterministic Python; calling it an agent would blur the LLM/Python boundary |
