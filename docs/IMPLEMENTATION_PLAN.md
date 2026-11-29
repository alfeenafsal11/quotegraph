# QuoteGraph — Implementation Plan (v1.3)

**Project:** A neuro-symbolic, self-improving quotation agent for small businesses
**Stack in one line:** Hybrid RAG + GraphRAG dependency resolution + deterministic Python pricing + LLM agents + win/loss lesson memory + human-in-the-loop (HITL)
**Companion docs:** `DFD.md` · `PROJECT_STRUCTURE.md` · `DATASETS.md`
**v1.1 changes:** progress recorded (P0, P1 done; P2 in progress) · free-tier API constraints made binding (§4A) · phases re-planned into a build stage and a run stage · **all human/reviewer verification moved to a single final phase (P10)** · decision log added (§0.3)
**v1.2 changes:** Cerebras dropped; all benchmark text is generated on Groq `gpt-oss-120b` with one uniform setting (D-013) · decisions D-007 to D-012 recorded · evaluation-budget cuts and an evaluation-provider decision tree added (D-014)
**v1.3 changes:** Mistral dropped (unusable for the project owner); the evaluation provider is Cloudflare Workers AI, a Llama-family model (different family from the `gpt-oss` generator), subject to an automated capability pilot before E1 (D-015)

---

## 0. Status and Operating Mode

### 0.1 Where the project stands (2026-11-29)

| Phase | State | Basis |
|---|---|---|
| P0 Scaffolding, LLM client | **Done** | Evidence reviewed. Commits `fea0487`, `5c94f63`, `f5f9444`. Live-verified: Groq `openai/gpt-oss-120b` via the `openai_compatible` adapter (run 2 = 0 live calls, disk cache). Gemini verified once through `llm_client` (after a 503, `thinking_budget=0`). Ollama adapter: mocked only. OpenAI: credits exhausted |
| P1 Deterministic core | **Done** | Evidence reviewed. 19 hand-computed golden cases plus two reviewer-computed oracle cases (G20 total 1256.75, G21 total 1175.06) pass unchanged; 8 properties (1000 examples each) incl. random-domain runs; validators for tax class, tier and clause references; directory round-trip test. Commits `f8a3eb9`, `6d1c23c`, `9354bc1`. Gate evidence reviewed only through G21 and the tests-diff (additions only) |
| P2 Synthetic benchmark | **In progress** | Agent-reported, not yet independently reviewed: catalogs for all 3 domains generated and validated (`it_agency`: 100 items, 77 relations, 40 tier rules, 12 clauses); `sim/` files created from templates; `it_agency` requests ≈ 102 of 150 renders cached (Groq `gpt-oss-120b`), `requests.jsonl` not yet written; `machinery` and `events` requests not started. Commit `c6e0797` |
| P3–P9 | Not started | — |

### 0.2 Operating mode (changed in v1.1)

**Build everything first, validate at the end.** The reviewer stops that existed in v1.0 (★ gates) are removed. Phases run back to back; the only verification gate is **P10 Final Validation**.

What stays inside each phase (these need no reviewer and are cheap):
- Automated checks must pass before the next phase's code is written: `pytest` (full suite), the data validators, and `tests/test_no_leakage.py`. A failing check is fixed, never weakened.
- Each phase writes `reports/phase_Px.md` with exact commands and raw output. Nobody reads these until P10; they are the evidence P10 audits.
- If a phase is blocked by something external (quota, key, install), log it in `reports/BLOCKERS.md` and continue with independent work. Do not wait.

**Two execution stages**
- **Build stage (agent in Antigravity):** all code, prompts, unit tests (with `FakeLLM`), and tiny live smoke runs (`--n 3` to `--n 5`) only.
- **Run stage (the user's own terminals):** dataset generation and all full experiments through resumable runners. The agent never polls long jobs, because agent time spends the Antigravity quota (5-hour and weekly limits).

**Accepted risk of deferring verification:** a defect in generated data or in a phase's logic is found late and costs a re-run. Mitigations: automated validators, the leakage test, provenance in `MANIFEST.json`, data frozen by hash before experiments, and a **15% token reserve** for re-runs after P10.

**Non-negotiables (do not depend on a reviewer):** the LLM/Python boundary (§3.1); no weakened tests, thresholds, or validators; no tuning on the test split; no edits to gold data to fit outputs; fixed seeds; secrets never printed or committed; every reported number traceable to a file in `reports/`.

### 0.3 Decision log

| ID | Decision | State |
|---|---|---|
| D-001 | P0-only dependencies pinned; `httpx` for all provider adapters; heavy libraries added in the phase that needs them | Done |
| D-002 | Groq `openai/gpt-oss-120b` via `openai_compatible` is the verified live provider; `json_schema` rejection falls back to `json_object`, memoized per (provider, model) | Done |
| D-003 | Pricing semantics: bundle discount = max of applicable bundles (no stacking) applied to both member lines; tier by final line qty, item-level rule overrides category-level; closure never clamps quantities; multi-parent REQUIRES combine by `aggregate` (default `max`); order discount = sum of eligible percentages capped (default 15%), allocated by largest remainder with ties to the lower `item_id`; surcharge on the discounted subtotal, allocated to lines and taxed; explicit `ROUND_HALF_UP` rounding points (Appendix B); money is `Decimal`, stored as strings | Done |
| D-004 | Gemini free tier is unusable for bulk generation (request quota of 20, 18–77 s latency, 503s, timeouts); adapter stays "verified once" | Adopted |
| D-005 | Stream-train requests carry no rendered text except 8 few-shot examples per domain (E5 runs in gold-needs mode and never reads their text); dev and test are fully rendered | Adopted, to implement |
| D-006 | Per-process env files (`LLM_ENV_FILE`: `.env.groq`, `.env.cloudflare`), `.env.*` gitignored, generator printed at start and guarded against silent change | Adopted, to implement |
| D-007 | PDF parsing defaults to PyMuPDF; Docling stays behind a flag and is unverified | Done |
| D-008 | Retrieval dependencies pinned (`rank-bm25`, `sentence-transformers`, `chromadb`) | Done |
| D-009 | Render prompt: `deadline_days` is the client's required delivery timeline, never the quote-response deadline; no placeholder names such as `[Name]`; earlier cached `it_agency` renders are invalid | Proposed in review, to implement |
| D-010 | Segment, loyalty, early-sign and currency are customer-profile metadata supplied with each request (as a CRM would), not extracted from text; deadline and budget come from text; E1 does not grade the profile fields | Proposed in review, to implement |
| D-011 | Gold-status audit: if more than 20% of non-trap gold quotes are `needs_review`, the selection sampler is fixed (respect min/max qty, floor) before any render | Proposed in review, to implement |
| D-012 | Dataset statistics computed from gold for all rows of all domains; rendered counts reported separately; cross-domain overlap check | Proposed in review, to implement |
| D-013 | Cerebras is unavailable to the project owner. All three domains are rendered on Groq `gpt-oss-120b`, sequentially, with one uniform setting (`reasoning_effort=low`, `max_completion_tokens=1200`). This also removes the generator mix between domains | Adopted |
| D-014 | Evaluation budget cuts: E3 stops after the pricing step (the writer runs only in E4); L0 makes no LLM calls; the adjuster is skipped when no active lesson applies; prompts carry only retrieved lessons and compact context; recompute `reports/token_budget.md` | Adopted, to implement |
| D-015 | Mistral is unusable. Evaluation (E1, E3, E4, E5) runs on Cloudflare Workers AI through its OpenAI-compatible endpoint (`.env.cloudflare`). The model is chosen from the account's model list, prefers the largest Llama-family instruct model whose free allowance fits the token budget, and must pass an automated capability pilot (10 dev requests: schema-valid JSON, extraction and selection sanity) before E1. `@cf/meta/llama-3.2-3b-instruct` is accepted only if it passes the pilot | Adopted, to implement |
| D-016 | Template request renderer (`--template-render` in `generate_requests.py`) renders all 5 styles + ReportLab PDFs deterministically without LLM calls, embedding verbatim item names/aliases | Adopted |
| D-017 | Same-day eval scope: E2 and E3 gold mode run 100% on all 3 domains (0 LLM calls); E1/E3 e2e (`--n 20`) and E4 (`--n 10`) use `--n` in `run_experiments.py` | Adopted |
| D-018 | Live E5, E6, E7, `fetch_external.py`, and `docling` deferred to future work; P6/P7/P8 remain unit-tested; `memory/lessons.py` stays JSON + cosine | Adopted |
| D-019 | Evaluator fallback: if `.env.cloudflare` fails `pilot_evaluator.py`, fall back to local Ollama (`LLM_ENV_FILE=.env.ollama`) or Groq `qwen/qwen3.8-27b` and record in `MANIFEST.json` | Adopted |

---

## 1. Review of the Initial Draft

### 1.1 Verdict table

| # | Draft element | Verdict | Problem | Final form |
|---|---|---|---|---|
| 1 | 4-layer architecture | **Keep, re-sequence** | Sound idea, but layers 3–4 were built on top of layers that had no quality gates | Core Block (P0–P6) must pass its automated checks before any extension (P7+); human verification happens once, in P10 |
| 2 | "Ontology Induction: any business uploads docs → KG automatically" | **Modify** (overclaim) | Fully automatic induction from invoices/PDFs is a research problem on its own and cannot be validated at project scale | **Schema-driven ingestion**: structured catalog + rules (YAML/JSON) compiled deterministically into the KG. LLM-assisted extraction from free-text policy is an optional stretch, validated against generator ground truth |
| 3 | "Hand off to SymPy or OR-Tools solver" | **Modify** | Nothing here is an optimization problem; OR-Tools/SymPy add weight, no value | Pure-Python rule engine using `decimal.Decimal`, full audit trace per line |
| 4 | "Feed 2-hop subgraph so the LLM is *mathematically forced* to include dependencies" | **Fix (technically wrong)** | Putting text in a prompt cannot force anything; also mandatory dependencies are transitive, not 2-hop-bounded | Dependencies enforced by a **Python transitive-closure resolver**. The 2-hop subgraph is *LLM context* for bundles, upsells, tiers, clauses |
| 5 | "Meta-Critic Agent" | **Merge** | Redundant with lesson retrieval | Lesson retrieval + structured `AdjustmentProposal` that Python validates and applies |
| 6 | Reflexion / DSPy | **Keep Reflexion-style; drop DSPy** | DSPy's optimizer is not used anywhere | Related-work mention only |
| 7 | One lesson per edit/outcome | **Modify** | Single outcomes are noisy (a loss can be luck) | Lessons are `candidate` → `active` after ≥2 corroborating episodes; utility-tracked; pruned when they stop helping |
| 8 | "Game-theoretic negotiation", "Pareto efficiency" | **Defer + rename** | No opponent model, no equilibrium — it is not game-theoretic. Pareto claim is unjustified | **Bounded negotiation** (concession ladder + floor price), Stretch P8, only after G6 |
| 9 | Dataset: 50-item catalogs, 30 historical win/loss logs | **Modify** | 50 items makes retrieval trivially saturated; hand-made logs can't support a learning curve | ~100 items/domain with hard negatives; episodes come from a simulator (cold-start, which is the realistic SME case) |
| 10 | Enron "procurement subset" | **Re-purpose** | Enron is energy-company email; true quote requests are rare; no labels | Used as a **noise source**: wrap synthetic requests in real email boilerplate so gold labels stay exact |
| 11 | CaSiNo / DealOrNoDeal | **Demote** | Both are item-splitting/campsite-package negotiation, not price/scope negotiation | Stretch only, for objection phrasing |
| 12 | Public RFP PDFs | **Keep, scoped** | Unlabeled | 5–10 PDFs for parser stress tests only |
| 13 | "HITL edit distance decreases" | **Needs a protocol** | There is no human in an automated experiment | **Simulated human** with *hidden* house policies; lesson recovery becomes measurable. Optional 3–5 person pilot |
| 14 | Metric "Pareto efficiency" | **Replace** | — | Floor-violation rate (must be 0), close rate, margin retained |
| 15 | Missing entirely | **Add** | — | Retrieval metrics + reranking, embedding choice, LLM output validation + retry, LLM response cache, numeric-faithfulness check on generated text, leakage controls, stats protocol, threats to validity |

### 1.2 Honest novelty positioning

Every ingredient is known (RAG, BM25+dense fusion, GraphRAG-style expansion, Reflexion, CPQ software). Claim only what you can measure:

- **C1 — Constraint-aware GraphRAG for quotation.** A decomposed ablation (A0→A4) that separates what retrieval, graph context, and deterministic closure each contribute, stratified by dependency depth.
- **C2 — Validated lesson memory from HITL edits and outcomes.** Lessons are structured, corroborated, utility-tracked, and can only act through a validator. Evaluated with a hidden-policy simulator so *lesson recovery* is measurable, not just a downstream score.
- **C3 — Schema-driven domain-agnosticism.** One codebase, three synthetic domains, plus a fourth micro-domain onboarded with config only (E7). Release the benchmark.

Do a literature check before writing "to our knowledge." Starting points: Reflexion, Microsoft GraphRAG, RAG (Lewis et al.), Reciprocal Rank Fusion, DSPy, and industry CPQ systems.

---

## 2. Final Project Definition

### 2.1 Objectives
- **O1** Parse unstructured requests (email text, `.eml`, PDF, plain text) into structured needs with explicit ambiguity flags.
- **O2** Ground needs to catalog items with hybrid retrieval + reranking; measure retrieval quality.
- **O3** Resolve mandatory dependencies, exclusions, bundles and tiers via a knowledge graph and a Python resolver.
- **O4** Compute every number in Python (zero LLM arithmetic) with an auditable trace.
- **O5** Generate proposal and follow-up text with an LLM, with a check that every figure in the text exists in the verified quote.
- **O6** Learn from HITL edits and deal outcomes through a lesson memory, without fine-tuning.
- **O7** Provide a minimal HITL UI that logs edits as episodes.
- **O8** Evaluate across 3 domains with ablations and statistics.

### 2.2 Non-goals
Fine-tuning models, real email sending, CRM integration, multi-currency FX, automatic ontology induction from arbitrary PDFs, game-theoretic equilibrium analysis, production deployment.

### 2.3 Research questions and hypotheses
| RQ | Question | Hypothesis |
|---|---|---|
| RQ1 | Does retrieval design (decomposition, hybrid, rerank) improve grounding on hard-negative catalogs? | Hybrid+rerank > dense-only on Recall@5/MRR, largest gain on noisy/PDF styles |
| RQ2 | Does deterministic pricing remove arithmetic errors that an LLM makes? | A1–A4 = 100% total accuracy; A0 materially lower, worse with more tiers/bundles |
| RQ3 | Does graph context + deterministic closure raise dependency recall, especially multi-hop? | A4 ≥ A3 > A2; gap widens with depth ≥ 2 |
| RQ4 | Does distilled lesson memory reduce HITL edits over a stream? | L2 < L0 on held-out edit ops; L2 ≥ L1 (raw-episode few-shot) |
| RQ5 (stretch) | Can bounded negotiation protect the floor price while closing deals? | 0 floor violations vs unbounded LLM negotiator that violates sometimes |

Null or mixed results are reportable. Do not tune the benchmark until hypotheses hold.

---

## 3. Architecture

```
Client request ─► [Ingest/Parse] ─► [Extract needs] ─► [Hybrid retrieve + rerank] ─► [Select items]
                                                                                          │
   Lessons ◄── [Reflection Agent] ◄── Episodes ◄── [HITL review] ◄── [Writer + validator] ◄── [Price + margin] ◄── [Graph expand + closure + conflicts] ◄──┘
                      │                                                    ▲
                      └─► Lesson store ──► [Adjustment proposal] ──────────┘ (applied only through Python validators)
```

### 3.1 LLM vs Python responsibility matrix (hard rule)

| Task | Owner | Notes |
|---|---|---|
| Catalog/KG build, schema validation | **Python** | Deterministic |
| Embeddings, BM25, RRF, reranker scores | **Python/models** | Not generative |
| Requirement extraction from text | **LLM** → Pydantic-validated JSON | Retry with validator errors |
| Choosing item IDs from candidates | **LLM**, constrained to retrieved IDs + `UNMATCHED` | Cannot invent IDs |
| Dependency closure, exclusion detection, qty rules | **Python** | Transitive, to fixpoint |
| Pricing, tiers, bundles, tax, margin, totals | **Python (Decimal)** | LLM never outputs a total used downstream |
| Lesson → adjustment proposal | **LLM** → typed `AdjustmentProposal` | Python validates (margin floor, catalog membership) |
| Lesson distillation from edits/outcomes | **LLM** → typed `Lesson` | Python validates (no episode IDs/names, schema) |
| Edit distance, context tags, utilities, metrics | **Python** | Deterministic |
| Proposal / email / follow-up wording | **LLM** | From verified quote JSON only |
| Numeric faithfulness of generated text | **Python** | Regex check against quote JSON |
| Simulated human and buyer | **Python** | Hidden policies, seeded RNG |

**Agentic behaviours (for the course requirement):** tool use (retriever, resolver, pricer), validator-driven self-repair loops (max 2 retries with structured error feedback), persistent memory with a lifecycle, clarification planning for ambiguous needs, and HITL interrupts. The orchestrator is a plain-Python state machine over an explicit `PipelineState`; no agent framework needed.

---

## 4. Tech Stack

| Concern | Choice | Fallback / note |
|---|---|---|
| Language | Python 3.11 | |
| Models/validation | Pydantic v2 | |
| Money | `decimal.Decimal`, `ROUND_HALF_UP` | Never `float` for money |
| Graph | NetworkX (`MultiDiGraph`) | Neo4j not needed at this scale |
| Embeddings | `BAAI/bge-small-en-v1.5` via sentence-transformers (use the query instruction prefix) | `all-MiniLM-L6-v2`, `bge-base-en-v1.5` for the ablation |
| Sparse | `rank_bm25` | |
| Fusion | Reciprocal Rank Fusion (k=60) | |
| Reranker | `BAAI/bge-reranker-base` cross-encoder | `cross-encoder/ms-marco-MiniLM-L-6-v2` if VRAM/latency is tight |
| Vector store | ChromaDB (persistent, local) | Items, clauses, lessons collections |
| Episodes | SQLite (stdlib) | |
| Parsing | Docling (PDF → markdown, tables) | PyMuPDF fallback; stdlib `email` for `.eml` |
| LLM access | Provider-agnostic `LLMClient` (OpenAI-compatible endpoints: Groq, Cloudflare Workers AI; Gemini; Ollama), selected per process by an env file | One model per experiment; see §4A for limits and rules |
| UI | Streamlit | CLI mode for simulations |
| PDF output | ReportLab | |
| Tests | pytest + hypothesis | |
| Data plots | matplotlib; tables exported as Markdown **and** LaTeX | |

**Hardware reality (RTX 4050 6 GB, 24 GB RAM):** embeddings and the reranker fit comfortably. A local 7–8B model in 4-bit quantization is possible but tight and slow, so hosted free tiers do the generation under the limits in §4A; a local model is a last resort. Every LLM call is **cached on disk** (key in §4A.2), which saves quota and makes experiments reproducible.

---

## 4A. Free-Tier and Resource Constraints (binding)

These are facts or measurements, not preferences. Every remaining phase is planned inside them.

### 4A.1 Provider facts

| Provider / model | Role | Limits | Basis | State |
|---|---|---|---|---|
| Groq `openai/gpt-oss-120b` | `it_agency` renders; fallback generator | 8,000 tokens/min; **200,000 tokens/day** (rolling; 429 waits of minutes); 1,000 requests/day | Observed (429 body and headers) | Live-verified |
| Groq `openai/gpt-oss-20b`, `qwen/qwen3.8-27b` | Fallbacks | Separate caps unknown | On the account's model list only | Untested |
| Cerebras | Dropped (D-013) | Not available to the project owner | — | Unused |
| Cloudflare Workers AI (OpenAI-compatible endpoint) | Evaluation LLM for E1, E3, E4, E5 (Llama family, different from the generator) | Free daily allowance metered in "neurons", not tokens; amount, per-model cost and per-minute limits **unverified** | Account console and docs | Smoke test failed on 2026-11-29 with a DNS error (`getaddrinfo failed`), i.e. before any request reached Cloudflare; base URL to be fixed and retested |
| Mistral | Dropped (D-015) | Unusable for the project owner | — | Unused |
| Gemini `gemini-3.6-flash` | Dropped for bulk work | Free request quota of 20 (window unknown); 18–77 s per trivial call; 503s and timeouts | Observed | Verified once |
| OpenAI | Unavailable | Credits exhausted | Observed | — |
| Ollama (local, RTX 4050 6 GB) | Last resort for cheap calls | Unlimited, slow | — | Adapter mocked only |

### 4A.2 Planning rules (binding for all remaining phases)

1. **Cache everything.** The cache key includes provider, model, system and user text, temperature, schema, `thinking_budget` and `reasoning_effort` when set. `max_completion_tokens` is not part of the key.
2. **One model per experiment.** No automatic failover across providers or models, and no "free gateway" pooling tools: they break reproducibility.
3. **Per-process env files (D-006).** Each process loads one provider file, prints provider, model, reasoning effort and thinking budget at start, and refuses to run a domain whose recorded generator differs unless `--allow-generator-change` is passed. (A shell-variable leak between commands already caused one wrong-provider run.)
4. **Always set `max_completion_tokens`.** Groq reserves the requested maximum against the per-minute limit; an unset value made calls reserve ~2,800 tokens against ~900 actually used. A `finish_reason=length` response is a failure and is never cached.
5. **Low reasoning for text generation.** `reasoning_effort="low"` for `gpt-oss` models on new domains (one measured call: 272 of 357 completion tokens were hidden reasoning). `it_agency` keeps its original setting so its cached renders stay valid.
6. **Resumable runners with quota awareness.** Runners write progress after every item, parse the limit type from 429 bodies, do not sleep on short waits, and on a long wait (daily cap) exit with code 75 so a wrapper loop can sleep and restart. Final output files are written atomically only when a domain completes.
7. **Dev subsets first.** `--n` on every script; full runs only in the user's terminals.
8. **Project before running.** Each runner prints projected calls, tokens, and days at the configured daily caps (from `reports/token_budget.md`) before it starts.
9. **Daily caps live in `config/settings.yaml`** under `providers:` and are filled in by the user after reading each provider's page.
10. **Convert units once.** Cloudflare meters in neurons, not tokens: measure neurons per call from the account's usage page during the smoke run, store the daily allowance and the measured conversion in `config/settings.yaml`, and let the runner project days in neurons.

### 4A.3 Scope reductions forced by the constraints (none change a research claim)

- Render text only for dev, test, and 8 few-shot rows per domain (D-005): ≈ 98 renders per domain, ≈ 294 in total. Measured cost at default reasoning: 904 tokens per render, so ≈ 265K tokens for all three domains, less at low reasoning.
- **Budget cuts (D-014):** E3 stops after the pricing step because its metrics need no prose (the writer runs only in E4); L0 needs no LLM calls; the adjuster is skipped when no active lesson applies; prompts carry only retrieved lessons and compact context. The agent recomputes `reports/token_budget.md` with these cuts and states the remaining days per provider.
- Learning experiments use gold needs and gold seed items: about one adjust call and one reflect call per request.
- Extraction, retrieval and selector outputs are shared across arms through the cache whenever prompts are identical.
- **Experiment ladder:** *Minimum viable (MV)* — E1 test split; E2 (no LLM); E3 test split, gold and e2e modes; E4 on 20 requests per domain; E5 with 2 stream orderings × 3 domains. *Full* — E5 with 3 orderings, E3 repeated on dev, E6 negotiation. MV is the commitment; Full is built on whatever token budget remains.
- The agent's earlier estimate of ~10.2M tokens for the remaining work (P2 generation, E1, E3, E4, E5) is **estimated and unreviewed**; `reports/token_budget.md` must label measured vs estimated numbers and show days at each provider's cap. If the evaluation provider's free tier does not hold, the MV ladder applies.

### 4A.4 Generator and evaluator separation
All benchmark text is written by Groq `gpt-oss-120b` for every domain, with one uniform setting (D-013); the earlier `it_agency` renders used a different prompt and are discarded (D-009). Evaluation uses a different model family. Decision tree, in order: (1) Cloudflare Workers AI, largest available Llama-family instruct model that fits the free allowance (D-015); (2) `qwen/qwen3.8-27b` on Groq if the Groq limits page shows its own daily allowance; (3) a local Ollama model for the cheap structured calls (E5 adjust/reflect), reported as a limitation. **Evaluator capability pilot (automated, before E1):** 10 dev requests through extraction and selection; the model is accepted only if outputs are schema-valid without excessive repair retries and item-mention F1 is not degenerate; a failed pilot moves the project one step down the tree and is recorded in `MANIFEST.json`. If the evaluator ends up being a `gpt-oss` model, record style circularity as a limitation (§7).

---

## 5. Phased Implementation

**Effort key:** S ≈ 1 agent session, M ≈ 2–3, L ≈ 4+. Phases run in order without reviewer stops; the only verification gate is **P10**. Automated checks inside each phase are mandatory (§0.2).

| Phase | Name | State | Effort | Stage |
|---|---|---|---|---|
| P0 | Scaffolding, config, LLM client | **Done** | S | Build |
| P1 | Deterministic core: schema, KG, resolver, pricing | **Done** | M | Build |
| P2 | Synthetic benchmark | **In progress** | M | Build done, **Run pending** |
| P3 | Ingestion and requirement extraction | Not started | M | Build |
| P4 | Retrieval stack and evaluation | Not started | M | Build (E2 runs here, no LLM) |
| P5 | End-to-end pipeline, GraphRAG, generation | Not started | L | Build |
| P6 | HITL logging, episodic memory, lesson loop | Not started | L | Build |
| P7 | Proposal PDF, follow-up, Streamlit UI | Not started | M | Build |
| P8 | Bounded negotiation (stretch) | Not started | M | Build |
| P9 | Full experiment runs and paper artifacts | Not started | L | **Run** |
| P10 | Final validation | Not started | M | Reviewer |

---

### P0 — Scaffolding, Config, LLM Client — DONE
Delivered: repo skeleton, pinned P0 dependencies (D-001), typed settings, `llm_client` with provider adapters (Gemini, OpenAI-compatible, Ollama), validated-output disk cache, Pydantic repair retries that feed the validation error back, backoff, counters, `SecretStr` keys, `FakeLLM`, `scripts/smoke_llm.py`. Added since: memoized `json_schema` fallback (D-002), per-attempt logging, configurable timeout (`LLM_TIMEOUT_S`), Gemini `thinking_budget`, full 429 body logging, `finish_reason=length` handling, `max_completion_tokens`, `reasoning_effort`. **Outstanding (D-006):** env files and generator guard (P2 tail).

### P1 — Deterministic Core — DONE
Delivered: `core/schema.py`, `kg/builder.py` (with validators incl. tax class, tier and clause references), `kg/resolver.py`, `kg/subgraph.py`, `pricing/engine.py`; decisions in D-003; golden, oracle, resolver, graph, directory-round-trip and Hypothesis tests (including random-domain properties). These are the foundation for every gold quote in the benchmark.

---

### P2 — Synthetic Benchmark (finish)
**Done:** domain specs; catalogs, relations, rules, clauses for all 3 domains (Python assigns prices, costs, tiers, relations; LLM writes names, descriptions, aliases and clause text from structured values); template-generated `sim/` files; validators; request generator with PDF rendering, gold = `price(resolve(selection))`; audit sampler.

**Remaining (build, agent):**
- D-005: `--splits` option (default `dev,test,fewshot:8`); unrendered rows keep gold and context with `text = null`; validators check verbatim mentions only where text exists. Keep existing cached `it_agency` renders.
- D-006: `LLM_ENV_FILE`, `.env.*` ignored and scanned, generator guard, `MANIFEST.json` with generator, settings and config hash per domain.
- Resumable generation with exit code 75 on a daily cap (§4A.2 rule 6); `requests.jsonl` written atomically per domain.
- `reports/token_budget.md` rebuilt under the reduced scope.

**Remaining (run, user terminals):**
1. All three domains on Groq `gpt-oss-120b`, one domain per run, sequentially, `reasoning_effort=low` for all (D-013). Measured cost per render and the retry overhead must come from a scratch smoke run; at the 200K tokens/day cap expect roughly one to two days of unattended drip for all three domains.
2. If Groq becomes unusable, fall back to another free provider in the same way (record the generator in `MANIFEST.json`); never mix providers inside a domain.
3. Run the validators and `make_audit_sample.py`; freeze the data (hash recorded in `MANIFEST.json`).

**Automated checks:** `tests/test_data_validators.py` for all domains (graph validity incl. tax class, mentions verbatim, gold quotes recomputed and equal, splits, style balance, structural targets), `tests/test_no_leakage.py`.
**Structural targets:** per `DATASETS.md` §2.4 (≈ 100 items, ≈ 40 REQUIRES with depth ≤ 3, 12–15 EXCLUDES, 8–10 bundles, ~40% tiered, ≥ 30% depth ≥ 2 requests, ≥ 15% bundle or tier boundary, ≥ 10% exclusion traps; 150 requests = 60 / 30 / 60). Missed targets are reported, not silently accepted.

---

### P3 — Ingestion and Requirement Extraction
**Build**
- `ingest/parser.py`: `parse(path) -> ParsedDoc{text_md, tables_md, meta}`; `.txt`/`.eml` via stdlib; PDF via Docling with PyMuPDF fallback behind a flag (install decision logged; Docling is heavy on Windows).
- `agents/extraction_agent.py`: `extract(parsed) -> Needs` (items with `mention`, `qty|None`, `unit`, `attributes`; `deadline_days`; `budget`; `segment_guess`; `special_terms`; `ambiguity_flags`; `clarifying_questions`). Few-shot examples only from the 8 rendered stream-train rows.
- `scripts/eval_extraction.py` (E1): field-level P/R/F1 by style and domain, error taxonomy. Optional `scripts/make_noisy_set.py` (Enron boilerplate wrap).
**Automated checks:** parser tests on synthetic PDFs with tables; extraction tests with `FakeLLM` (schema validation, repair, ambiguity flags instead of guessed quantities); live smoke on `--n 5`.
**Targets (reported, not gated):** item-mention F1 ≥ 0.85; qty exact-match ≥ 0.85 on dev.

### P4 — Retrieval Stack and Evaluation
**Build**
- `retrieval/embedder.py`, `index.py` (Chroma `items` and `clauses` per domain; BM25 over identical documents), `fusion.py` (RRF, k = 60), `reranker.py`, `retriever.py`: `search(query, k) -> list[Candidate]` with per-stage scores.
- Per-need query decomposition; item document = `name. description. Category. Tags. Aliases.`; defaults: dense top-20 + BM25 top-20 → RRF → top-15 → cross-encoder → top-5.
- `scripts/eval_retrieval.py` (E2): Recall@{1,3,5,10}, MRR, nDCG@10, hard-negative confusion rate, by style and domain. Arms R0 BM25 · R1 dense MiniLM · R2 dense bge-small · R3 hybrid · R4 hybrid + rerank. **E2 uses no LLM and runs in this phase.**
- *Optional E2b (needs your approval):* real-data retrieval and reranker check on a sampled subset of the Amazon ESCI shopping-queries data (Apache-2.0; real queries with Exact/Substitute/Complement/Irrelevant labels). Retrieval only; its Complement labels are not dependency ground truth.
**Automated checks:** retrieval unit tests on a tiny fixture index; E2 ablation table generated. **Target (reported):** R4 Recall@5 ≥ 0.90 on dev and nDCG@10 not below R3.

### P5 — End-to-End Pipeline, GraphRAG, Generation
**Pipeline states:** parse → extract → per-need retrieve + rerank → **selector** (LLM chooses `item_id` from candidates or `UNMATCHED`, with qty) → **graph step** (Python closure, conflicts, 2-hop context) → retrieve clauses → *(P6 hook)* lesson adjustments → **price** and margin check → **writer** (from verified quote JSON and clauses) → **faithfulness check** (every number in the text is in the quote JSON or an allow-list; regenerate ≤ 2, else flag) → output with status `ready | needs_review` and evidence.
**Arms:** A0 naive RAG (whole-request dense top-5; LLM selects items and computes totals) · A1 A0 retrieval + Python pricing · A2 A1 + full retrieval stack · A3 A2 + 2-hop graph context in the prompt · A4 A3 + deterministic closure and conflict validator (**full system**). Modes: `--seed-mode gold` (isolates dependency logic) and `--seed-mode e2e`.
**Metrics (E3, E4):** item P/R/F1, qty accuracy, dependency recall overall and by hop depth, silent vs flagged exclusion violations, total exact-match, mean absolute % total error, validity rate, numeric-faithfulness violation rate before and after the check, clause-citation validity.
**Automated checks:** closure used in A4 on every request; tamper tests (injected wrong number must be caught 100%); writer never sees prices outside the quote JSON; full pipeline on `FakeLLM`; live smoke on `--n 5`.

### P6 — HITL Logging, Episodic Memory, Lesson Loop
**Build**
- `memory/episodes.py` (SQLite): `Episode{id, domain, request_id, needs, context_tags, draft_quote, approved_quote, edit_ops[], outcome, lessons_applied[], ts}`; typed `edit_ops` (`ADD_ITEM`, `REMOVE_ITEM`, `SET_QTY`, `SET_DISCOUNT`, `SET_TERM`, `SET_SURCHARGE`); edit distance = op count (also normalized by line count); Python-computed `context_tags` (segment, size bucket, deadline bucket, categories).
- `agents/reflection_agent.py`: edit diff + outcome + tags + applied lessons → ≤ 2 `Lesson`s; validator rejects episode IDs, customer names, out-of-range values; the action must map to an `AdjustmentProposal`.
- `memory/lessons.py` (Chroma): lifecycle `candidate → active` (≥ 2 corroborating episodes; merge at embedding similarity ≥ 0.9 and same action type); utility `u = (successes + 1)/(trials + 2)`; success = lesson applied and the targeted dimension not edited; prune at trials ≥ 5 and u < 0.3; contradictions flagged; retrieval score = similarity × utility, top-3, filtered by domain.
- `agents/adjuster_agent.py`: LLM maps lessons + context → `AdjustmentProposal[]`; Python validates (catalog membership, margin floor, stacking cap) and re-runs resolver and pricer, so a lesson can never bypass P1.
- `simulation/sim_human.py` (hidden policies, each applied with p = 0.9) and `sim_buyer.py` (price/scope/deadline logistic; non-wins labelled `Lost_Price | Lost_Scope | Ghosted`).
- `scripts/eval_learning.py` (E5): stream of 60 then frozen-memory evaluation on 60 held-out, in gold-needs mode. Arms L0 no memory · L1 raw-episode few-shot · L2 distilled lessons (**ours**) · L3 oracle hint (upper bound).
**Automated checks:** lifecycle, validator and blocked-unsafe-adjustment tests; leakage test; end-to-end learning run on `FakeLLM` and a live `--n 5` smoke.
**Rule:** the size of the improvement is a result, not a gate. If L2 does not beat L0, diagnose in this order — lesson precision, lesson retrieval, adjuster against L3 — and log any design change in `docs/decisions.md`.

### P7 — Proposal PDF, Follow-Up, Streamlit UI
`writer_agent` extension (proposal sections, email draft, follow-up drafts); simulated-clock follow-up trigger (`days_since_sent ≥ N`) with the same faithfulness check; `app/streamlit_app.py` (upload → editable needs → evidence panel → quote editor with live Python re-validation and re-pricing → approve, logging an episode → PDF and email preview; no real sending). **Automated checks:** headless end-to-end demo script; approval writes an episode with correct `edit_ops`; PDF totals equal quote JSON totals.

### P8 — Bounded Negotiation (Stretch)
Owner config sets a floor margin and an ordered concession ladder; the LLM classifies the objection and drafts the reply; **Python selects lever and numbers** and enforces the floor; HITL approval before sending. **Automated check:** zero floor violations proven by test across all simulated runs. E6 (vs an unbounded LLM negotiator) runs in P9 only if token budget remains after MV.

### P9 — Full Experiment Runs and Paper Artifacts (run stage)
0. Evaluator pilot (D-015): 10 dev requests through extraction and selection on the Cloudflare model; proceed only if it passes, otherwise step down the §4A.4 tree and log it.
1. `scripts/run_experiments.py --stage E1|E3|E4|E5|E6 --resume` with the §4A.2 behaviours, in the user's terminals, using the evaluation provider's env file. Order: E1, E3 (gold mode first), E4, E5, then E6 and the Full ladder if budget remains.
2. `scripts/make_tables.py` → Markdown and LaTeX tables and figures; results frozen with config hash and a cache archive; `README.md` with reproduce commands; error analysis and limitations drafted from §7.

### P10 — Final Validation (the only verification gate)
Performed once, after P9. Output: `reports/final_validation.md`.

| # | Check | Who |
|---|---|---|
| V1 | Full `pytest -v` (incl. data validators and leakage), test counts, `git log` | Agent, raw output |
| V2 | Pricing oracle: golden and oracle cases re-read; 5 random gold quotes per domain recomputed by hand from the catalog | Reviewer |
| V3 | Data audit: 20 sampled requests per domain (naturalness, verbatim mentions, gold items, closure, quote total) | **Project owner** and reviewer |
| V4 | Provenance: `MANIFEST.json` generator, settings, seed, config hash; data hash unchanged since freeze; git history shows dev/test were not used for tuning | Reviewer |
| V5 | Experiment integrity: one model per experiment, call and cache counts, arms comparable; 5 headline numbers recomputed from raw per-request outputs | Reviewer |
| V6 | Learning-loop audit: 10 lessons per domain compared with hidden policies; L3 upper bound sane; unsafe-adjustment blocking | Reviewer |
| V7 | Faithfulness: tamper test re-run; 20 generated proposals checked for number consistency | Agent, then reviewer |
| V8 | Secret scan of tracked, untracked, and all `.env.*` files | Agent, raw output |
| V9 | Claims-versus-evidence table: every claim in the paper maps to a file in `reports/` | Reviewer |
| V10 | Clean-clone reproduction from the cache archive for at least E2 and one E3 slice | Agent |

If V2–V6 find a defect, fix it and re-run the affected experiments from the 15% token reserve before any claim is written.

---

## 6. Evaluation Framework

| Exp | Purpose | Arms | Key metrics | LLM cost |
|---|---|---|---|---|
| E1 | Extraction | styles: clean, casual, noisy-thread, bullet, PDF | Item F1, qty EM, deadline/budget EM, flag precision | Yes |
| E2 | Retrieval | R0–R4 (+ optional E2b on ESCI) | Recall@k, MRR, nDCG@10, hard-negative confusion | **None** |
| E3 | End-to-end ablation | A0–A4, gold and e2e modes | Dependency recall by depth, silent violations, total EM, % error | Yes |
| E4 | Generation faithfulness | writer with and without the check | Numeric violation rate, clause-citation validity, section coverage | Yes (20 per domain) |
| E5 | Learning | L0–L3 | Edit ops curve, held-out edit ops, lesson recovery, unsafe-adjustment rate | Yes (gold-needs mode) |
| E6 | Negotiation (stretch) | bounded vs unbounded | Floor violations, close rate, margin retained | Yes, only if budget remains |
| E7 | Domain-agnosticism | 4th micro-domain (~30 items), config only | `git diff src/` empty; pipeline runs; headline metrics | Small |

**Protocol:** fixed seeds; one LLM per experiment; temperature 0; cached calls; all runs and failures kept in `reports/`; mean ± std and 95% CI; paired tests for L-arms; per-domain tables before any pooled number. **Ladder:** MV (§4A.3) is the commitment, Full is best effort.

---

## 7. Threats to Validity and Limitations (write these into the paper)
- **Synthetic circularity:** the benchmark author also writes the hidden policies. Mitigations: policies hidden from runtime, 10% inconsistency noise, the L3 diagnostic, optional human pilot. Claim "in simulation."
- **Simulated buyer** outcomes are model-based; win-rate results are secondary and illustrative.
- **LLM-rendered requests** can be cleaner than real clients; Enron boilerplate and RFP PDFs partially address this and have no gold labels.
- **Generator–evaluator overlap and generator uniformity:** all domains are rendered by one model and setting (D-013), so there is no generator mix between domains, but extraction and selection by the same model family may be inflated by stylistic familiarity.
- **Generator–evaluator overlap:** if the evaluator is the same model family as the generator, extraction and selection may be inflated by stylistic familiarity.
- **Free-tier scale reductions:** unrendered train text (D-005), the MV ladder (2 stream orderings), and any provider swap forced by quotas. State exactly which were applied.
- **Deferred verification (v1.1):** all checks beyond automated tests were performed once at the end; list what P10 found.
- **Small evaluator model (D-015):** a 3B–8B Llama-family model lowers absolute scores and can create floor effects that hide differences between arms. Report the model and size; comparisons across arms stay valid because one model is used per experiment; do not compare absolute numbers with papers that use larger models.
- **Three domains** are not "any business"; E7 adds one more data point only. **Catalog size** (~100 items) limits retrieval conclusions. **Single-model dependence:** report the model; replicate E3 on a second model if budget allows.

## 8. Risk Register

| Risk | Impact | Mitigation |
|---|---|---|
| Free-tier daily caps (Groq 200K tokens/day on `gpt-oss-120b`; Cloudflare neuron allowance unverified) | Stalled generation and experiments | Scoped rendering, cache, resumable runners with exit 75, MV ladder, projected days before every run |
| Evaluation budget (~3–7M tokens) exceeds one free Groq model (200K tokens/day); Cloudflare allowance in neurons unverified; a small evaluator model may give floor effects | Experiments cannot finish or results are uninformative | D-014 cuts, capability pilot (§4A.4), MV ladder, projected days before every run, larger Llama-family model if the pilot fails, local Ollama for cheap calls |
| Verification deferred to P10 | Late discovery of a data or logic defect | Automated checks every phase, data freeze hash, 15% token reserve, P1 pricing already independently checked |
| Shell/env leakage between commands | Wrong provider silently used | Per-process env files and generator guard (D-006) |
| Agent claims "done" without proof | Hidden defects | Raw-output reports every phase; P10 audits them |
| Windows install weight (torch, chromadb, Docling) | Setup friction | Install in the phase that needs them; PyMuPDF fallback |
| LLM invents IDs or quantities | Wrong quotes | Constrained selector, `UNMATCHED`, validators, retries |
| Lessons overfit to noise | Bad adjustments | Candidate → active promotion, utility tracking, pruning, validator gate |
| Gold labels wrong | Invalid results | Gold derived by Python from the same spec; P10 hand recomputation |
| Scope creep | Core never finishes | MV ladder; stretch work (P8, E6) only after E1–E5 |

## 9. Paper Plan
**Working title:** *QuoteGraph: Constraint-Aware GraphRAG and Validated Lesson Memory for Human-in-the-Loop Quotation Agents.*
**Sections:** Introduction · Related Work · Problem and Benchmark · System (LLM/Python split, GraphRAG resolver, pricing engine, lesson memory) · Experiments E1–E7 · Analysis · Limitations · Conclusion.
**Tables:** T1 benchmark stats · T2 retrieval ablation · T3 end-to-end ablation A0–A4 · T4 learning results · T5 lesson recovery.
**Figures:** F1 architecture · F2 dependency recall by hop depth · F3 learning curves · F4 lesson utility over time.

---

## Appendix A — Key Schemas (reference)

```python
class Item(BaseModel):
    id: str; name: str; description: str; category: str; unit: str
    unit_price: Decimal; unit_cost: Decimal
    min_qty: int = 1; max_qty: int | None = None
    tags: list[str] = []; aliases: list[str] = []; tax_class: str

class Relation(BaseModel):
    type: Literal["REQUIRES", "EXCLUDES", "BUNDLES_WITH"]
    src: str; dst: str
    qty_rule: Literal["fixed", "per_unit", "ratio"] = "fixed"
    qty: float = 1
    aggregate: Literal["max", "sum"] = "max"
    bundle_discount_pct: Decimal | None = None

class TierRule(BaseModel):
    item_id: str | None; category: str | None
    brackets: list[tuple[int, Decimal]]          # (min_qty, discount_pct), increasing

class DiscountRule(BaseModel):
    id: str; kind: Literal["volume", "bundle", "early_sign", "loyalty"]
    conditions: dict; pct: Decimal; stackable: bool = False

class OrderContext(BaseModel):
    segment: str; deadline_days: int | None; early_sign: bool = False; currency: str

class AdjustmentProposal(BaseModel):
    type: Literal["add_item", "set_qty", "apply_discount", "add_term", "set_surcharge"]
    params: dict; source_lesson_id: str; rationale: str

class Lesson(BaseModel):
    id: str; condition_tags: dict[str, str]; action: AdjustmentProposal
    rationale: str; status: Literal["candidate", "active", "pruned"]
    evidence_count: int; trials: int; successes: int
```

## Appendix B — Pricing Order of Operations (specification)
1. `line_base = qty × unit_price`
2. **Volume tier:** bracket discount by line qty (item-level rule first, else category-level) → `line_after_tier`
3. **Bundle:** if all members of a bundle are present, apply `bundle_discount_pct` to the designated lines (multiplicative on `line_after_tier`)
4. **Order-level rules** (early-sign, loyalty): sum eligible percentages, cap at `max_order_discount_pct`, apply to subtotal; allocate to lines pro-rata using largest-remainder so cents sum exactly
5. **Surcharge:** rush percentage of discounted subtotal if `deadline_days < threshold`
6. **Tax:** per line by `tax_class` on its net amount
7. **Rounding:** quantize each line to 0.01 with `ROUND_HALF_UP`; totals are sums of rounded lines (documented, tested)
8. **Margin:** `(net_revenue − Σ qty × unit_cost) / net_revenue`; flag `below_floor` against the configured floor
9. Emit `trace` entries for each step per line; the writer and UI consume only the final `Quote` JSON
