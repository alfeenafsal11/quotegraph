# QuoteGraph — Reviewed Implementation Plan (v1.0)

**Project:** A neuro-symbolic, self-improving quotation agent for small businesses
**Stack in one line:** Hybrid RAG + GraphRAG dependency resolution + deterministic Python pricing + LLM agents + win/loss lesson memory + human-in-the-loop (HITL)
**Companion docs:** `DFD.md` · `PROJECT_STRUCTURE.md` · `DATASETS.md` · `INITIAL_PROMPT.md`

---

## 1. Review of the Initial Draft

### 1.1 Verdict table

| # | Draft element | Verdict | Problem | Final form |
|---|---|---|---|---|
| 1 | 4-layer architecture | **Keep, re-sequence** | Sound idea, but layers 3–4 were built on top of layers that had no quality gates | Core Block (P0–P6) must pass gates before any extension |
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
| LLM access | Provider-agnostic `LLMClient` (Gemini API, any OpenAI-compatible endpoint incl. Groq/OpenRouter, Ollama) | One model fixed across all arms of an experiment |
| UI | Streamlit | CLI mode for simulations |
| PDF output | ReportLab | |
| Tests | pytest + hypothesis | |
| Data plots | matplotlib; tables exported as Markdown **and** LaTeX | |

**Hardware reality (RTX 4050 6 GB, 24 GB RAM):** embeddings and the reranker fit comfortably. A local 7–8B model in 4-bit quantization is possible but tight and slow; prefer a hosted free-tier API for generation and keep a local model as the optional reproducibility arm. Every LLM call is **cached on disk** by hash(prompt, model, params, schema), which both saves quota and makes experiments reproducible.

---

## 5. Phased Implementation

**Effort key:** S ≈ 1 agent session, M ≈ 2–3, L ≈ 4+. **Hard stops (★)** = pause for human review of the gate report.

| Phase | Name | Effort | Gate | Block |
|---|---|---|---|---|
| P0 | Scaffolding, config, LLM client | S | G0 | Core |
| P1 | Deterministic core: schema, KG, resolver, pricing | M | G1 | Core |
| P2 | Synthetic benchmark generation ★ | M | G2 | Core |
| P3 | Ingestion and requirement extraction | M | G3 | Core |
| P4 | Retrieval stack and evaluation | M | G4 | Core |
| P5 | End-to-end quote pipeline, GraphRAG, generation ★ | L | G5 | Core |
| P6 | HITL logging, episodic memory, lesson loop ★ | L | G6 | Core |
| P7 | Proposal PDF, follow-up, Streamlit UI | M | G7 | Extension |
| P8 | Bounded negotiation (stretch) | M | G8 | Extension |
| P9 | Paper artifacts and freeze | S–M | G9 | Extension |

**Rule:** P7–P9 do not start until G5 and G6 are green and the human has accepted the reports.

---

### P0 — Scaffolding, Config, LLM Client
**Goal:** a reproducible base so every later phase is testable offline.

**Build**
- Repo skeleton (see `PROJECT_STRUCTURE.md`), pinned `requirements.txt`, `.env.example`, `config/settings.yaml` (models, k-values, seeds, thresholds, stacking policy defaults).
- `core/config.py` (typed settings), `core/logging.py`, `core/seed.py`.
- `core/llm_client.py`: `generate_json(system, user, schema: type[BaseModel], temperature=0) -> BaseModel` and `generate_text(...)`. Features: provider adapters, structured-output request where supported, Pydantic validation, up to 2 repair retries that feed back the validation error, exponential backoff on rate limits, disk cache, per-run call/token counters.
- `tests/fakes.py::FakeLLM` returning scripted outputs, used throughout the test suite.

**Tests:** cache hit/miss, retry-on-invalid-JSON, schema rejection after retries, backoff path (mocked).

**Gate G0:** `pytest` green; one real smoke call returns schema-valid JSON; the second identical call is a cache hit (shown in counters).

---

### P1 — Deterministic Core (no LLM)
**Goal:** a correct commercial brain that works before any model touches it.

**Build**
- `core/schema.py` — Appendix A models (`Item`, `Relation`, `TierRule`, `DiscountRule`, `TaxRule`, `Clause`, `DomainSpec`, `Quote`, `QuoteLine`, `Resolution`).
- `kg/builder.py`
  - `load_domain(path) -> DomainSpec`
  - `build_graph(spec) -> nx.MultiDiGraph` (nodes: Item, DiscountRule, TaxRule, Clause; edges: `REQUIRES`, `EXCLUDES`, `BUNDLES_WITH`, `TIERS_TO`, `GOVERNED_BY`)
  - `validate_graph(graph)`: REQUIRES acyclic; referential integrity; EXCLUDES symmetric and never between an item and something it (transitively) requires; tier brackets strictly increasing; `min_qty ≤ max_qty`.
- `kg/resolver.py` — `resolve(selection: dict[item_id,int], graph) -> Resolution`
  - Transitive closure of REQUIRES to fixpoint with quantity rules: `fixed` (n), `per_unit` (n × parent qty), `ratio` (ceil(parent qty / n)); multiple parents combine by `max` by default (`sum` configurable per relation).
  - Records provenance (`added_because: [path]`) for every auto-added item.
  - Detects conflicts (EXCLUDES between any final pair), min/max qty violations. **Never silently resolves a conflict**; returns `status = needs_review` with options.
- `kg/subgraph.py` — `expand(graph, seeds, hops=2)`, `to_context_text(subgraph, max_tokens)` (stable ordering, compact, deterministic) — used later as LLM context only.
- `pricing/engine.py` — `price(resolution, order_ctx, spec) -> Quote`; order of operations in Appendix B; each line carries a `trace` (list of human-readable steps).

**Tests**
- Hand-computed golden cases (≥ 15), including depth-3 chain, ratio qty, bundle completing/incomplete, tier boundary (qty = bracket−1, = bracket, = bracket+1), rush surcharge, stacking cap, mixed tax classes.
- Property tests (hypothesis): total ≥ 0; line sums equal subtotal exactly; discount ≤ cap; increasing qty never decreases the pre-discount line; closure is idempotent (`resolve(resolve(x)) == resolve(x)`); closure is a superset of the selection; no cycles → termination on random DAGs; rounding never creates a cent drift versus the sum of rounded lines.

**Gate G1:** 100% golden cases pass; ≥ 1,000 property examples per property pass; `validate_graph` rejects each deliberately broken fixture.

---

### P2 — Synthetic Benchmark ★
**Goal:** three domains with exact ground truth. Full spec in `DATASETS.md`.

**Build**
- `config/domains/{it_agency,machinery,events}.yaml` — categories, tax classes, currency, segments, structural targets.
- `scripts/generate_catalogs.py`: LLM writes names, descriptions, aliases per category in batches (including near-duplicate variants as hard negatives); **Python** assigns prices (log-normal per category), costs (15–45% margin), tiers, and relations by seeded structure targets; output passes `validate_graph`.
- Clause generation: LLM writes clause text *from structured values* (payment days, warranty months, etc.) so text and numbers agree by construction.
- `scripts/generate_requests.py`: sample gold selections → resolve and price with P1 → gold quote. LLM renders each into a client message in 5 styles. Each gold item stores a **verbatim `mention` substring** (validator checks it appears in the text). 20% also rendered to PDF (with a table) via ReportLab.
- Simulator ground truth (`data/synthetic/<domain>/sim/`): `hidden_policies.yaml` and `buyer_profiles.yaml`, generated **from templates, not by an LLM**, so ground truth is exact.
- `reports/dataset_stats.md`: counts, depth distribution, style mix, split sizes.

**Structural targets per domain:** ~100 items; ~40 REQUIRES (max depth 3); ~12–15 EXCLUDES; ~8–10 bundles; tiers on ~40% of items; 150 requests (60 stream-train / 30 dev / 60 test); ≥ 30% of requests need depth ≥ 2 closure; ≥ 15% touch a bundle or tier boundary; ≥ 10% contain an exclusion trap.

**Tests:** `tests/test_data_validators.py` (all three domains); `tests/test_no_leakage.py` (runtime code outside `simulation/` and `scripts/eval*` never reads `sim/`).

**Gate G2 ★:** validators green for all domains; stats report generated; **human spot-checks 20 requests per domain** for naturalness and correct gold.

---

### P3 — Ingestion and Requirement Extraction
**Build**
- `ingest/parser.py`: `parse(path) -> ParsedDoc{text_md, tables_md, meta}`. `.txt`/`.eml` via stdlib; PDF via Docling with PyMuPDF fallback behind a flag.
- `agents/extraction_agent.py`: `extract(parsed) -> Needs`. Schema: items (`mention`, `qty|None`, `unit`, `attributes`), `deadline_days`, `budget`, `segment_guess`, `special_terms`, `ambiguity_flags`, `clarifying_questions`. Few-shot examples come only from the stream-train split.
- `scripts/eval_extraction.py`: field-level precision/recall/F1 by style and domain, plus an error-taxonomy dump.
- Optional: `scripts/make_noisy_set.py` wraps requests in Enron boilerplate (signatures, reply chains, disclaimers).

**Gate G3:** item-mention F1 ≥ 0.85 and qty exact-match ≥ 0.85 on dev (target; if missed, iterate prompts and report — do not lower the bar silently); ambiguous inputs produce flags rather than guessed quantities (tested on a purpose-built ambiguity subset).

---

### P4 — Retrieval Stack and Evaluation
**Build**
- `retrieval/embedder.py`, `retrieval/index.py` (Chroma collections per domain: `items`, `clauses`; BM25 over identical documents), `retrieval/fusion.py` (RRF), `retrieval/reranker.py`, `retrieval/retriever.py`: `search(query, k) -> list[Candidate]` with per-stage scores for debugging.
- **Design decision — query decomposition:** retrieve per extracted need (`mention` + attributes), not per whole email.
- Item document = `name. description. Category. Tags. Aliases.`
- Defaults: dense top-20 + BM25 top-20 → RRF → top-15 → cross-encoder → top-5.
- `scripts/eval_retrieval.py`: Recall@{1,3,5,10}, MRR, nDCG@10, hard-negative confusion rate (variant ranked above gold), stratified by style and domain.
- **Ablation arms:** R0 BM25 · R1 dense (MiniLM) · R2 dense (bge-small) · R3 hybrid RRF · R4 hybrid + rerank.

**Gate G4:** R4 Recall@5 ≥ 0.90 on dev and nDCG@10 not worse than R3; ablation table written. If R4 underperforms, diagnose (document format, prefix, k) before moving on.

---

### P5 — End-to-End Pipeline, GraphRAG, Generation ★
**Pipeline states (S1–S11)**
1. Parse → 2. Extract needs → 3. Per-need retrieve + rerank → 4. **Selector** (LLM chooses `item_id` from candidates or `UNMATCHED`, with qty) → 5. **Graph step**: Python closure, conflict detection, plus 2-hop subgraph context → 6. Retrieve clauses (RAG) → 7. *(P6 hook: lesson adjustments)* → 8. **Price** + margin check → 9. **Writer** (proposal/email text from verified quote JSON + clauses) → 10. **Faithfulness check** (every number in text ∈ numbers in quote JSON or an allow-list; else regenerate ≤2, else flag) → 11. Output `Quote` with status `ready | needs_review` and evidence.

**Ablation arms (switch flags in `pipeline.py`)**
| Arm | Description |
|---|---|
| A0 | Naive RAG: whole-request dense top-5 → LLM selects items **and computes totals** |
| A1 | A0 retrieval + Python pricing (isolates arithmetic) |
| A2 | A1 + full retrieval stack (decomposition, hybrid, rerank) |
| A3 | A2 + 2-hop graph context in LLM prompt (soft GraphRAG, no enforced closure) |
| A4 | A3 + deterministic closure and conflict validator (**full system**) |

**Evaluation modes:** `--seed-mode gold` gives arms the gold seed items so *dependency logic is isolated from retrieval error*; `--seed-mode e2e` runs the full path. Report both.

**Metrics:** item P/R/F1, qty accuracy, **dependency recall** (overall and by hop depth 1/2/3), exclusion violations (silent vs flagged), total exact-match (|Δ| ≤ 0.01), mean absolute % total error, quote validity rate, numeric-faithfulness violation rate before/after the check.

**Tests:** closure invoked in A4 on every request; tamper tests inject a wrong number into generated text and the faithfulness check must catch 100%; writer never receives raw catalog prices that are not in the quote JSON.

**Gate G5 ★ (Core Gate):** A4 conditioned dependency recall = 1.00; A4 silent exclusion violations = 0; A1–A4 total exact-match = 100% on the items they selected; faithfulness check catches 100% of injected tampering; full E3 table generated for all three domains. End-to-end F1 is **reported**, not gated.

---

### P6 — HITL Logging, Episodic Memory, Lesson Loop ★
**Build**
- `memory/episodes.py` (SQLite): `Episode{id, domain, request_id, needs, context_tags, draft_quote, approved_quote, edit_ops[], outcome, lessons_applied[], ts}`.
- `edit_ops(draft, approved)`: typed ops — `ADD_ITEM`, `REMOVE_ITEM`, `SET_QTY`, `SET_DISCOUNT`, `SET_TERM`, `SET_SURCHARGE`. **Edit distance = op count** (also normalized by line count).
- `context_tags(needs, quote)`: Python-computed tags — segment, size bucket, deadline bucket, categories present.
- `agents/reflection_agent.py`: input = compact edit diff + outcome + tags + applied lessons; output ≤ 2 `Lesson`s. Validator rejects lessons containing episode IDs, customer names, or values outside valid ranges, and requires the `action` to map onto an `AdjustmentProposal` type.
- `memory/lessons.py` (Chroma `lessons`): lifecycle `candidate → active` (≥ 2 corroborating episodes, merge by embedding similarity ≥ 0.9 + same action type); utility `u = (successes + 1)/(trials + 2)`; success = lesson applied and the human did **not** edit the dimension it targeted; prune when trials ≥ 5 and u < 0.3; contradictions flagged, not silently overwritten. Retrieval score = similarity × utility, top-3, metadata-filtered by domain.
- `agents/adjuster.py`: LLM maps retrieved lessons + context → `AdjustmentProposal[]` (`add_item`, `set_qty`, `apply_discount`, `add_term`, `set_surcharge`). **Python validates** (catalog membership, margin floor, stacking cap) and re-runs the resolver and pricer. A lesson can never bypass P1.
- `simulation/sim_human.py`: applies hidden policies (each applied with p = 0.9 to mimic human inconsistency) to a draft, producing the approved quote and thus the edit ops. 6–8 policies per domain (conditional add-on, qty floor, segment discount cap, payment-term by size, rush surcharge, bundle suggestion, margin floor by category).
- `simulation/sim_buyer.py`: `P(win) = sigmoid(f(price ratio vs segment reservation, scope fit, deadline fit))`; non-wins labelled `Lost_Price | Lost_Scope | Ghosted` by dominant term; seeded.
- `scripts/eval_learning.py`: stream of 60 requests, then frozen-memory evaluation on 60 held-out.

**Learning-experiment mode:** uses *gold needs and gold seed items* (bypassing extraction/selection) so the measured effect is the memory, not upstream noise. It also cuts LLM calls to ≈ 1 adjust + 1 reflect per request.

**Arms:** L0 no memory · L1 raw-episode retrieval (past edits as few-shot) · L2 distilled lessons (**ours**) · L3 oracle hint (hidden policies as lessons; upper bound for adjuster competence).

**Metrics:** mean edit ops per request vs stream index (rolling window 10); held-out edit ops; lesson recovery (% hidden policies matched by an active lesson, automatic matching plus manual audit of a sample); unsafe-adjustment rate (proposals blocked by validators); simulated win rate and margin (**secondary**, labelled simulation-only). 3 stream orderings × 3 domains; paired bootstrap or Wilcoxon signed-rank.

**Gate G6 ★:** pipeline correctness only — lessons are stored, promoted, retrieved, applied through the validator, curves and all four arms produced, leakage test green, blocked-unsafe-adjustment test green. **The size of the improvement is a result, not a gate.** If L2 does not beat L0, run the diagnostic checklist: audit lesson precision → check retrieval of lessons → check adjuster against L3 → only then change design, and log it in `docs/decisions.md`.

---

### P7 — Proposal PDF, Follow-Up, Streamlit UI
- `agents/writer_agent.py` extension: proposal sections (summary, scope table, pricing table from quote JSON, terms from retrieved clauses), email draft, follow-up drafts.
- Follow-up: simulated-clock trigger (`days_since_sent ≥ N`, configurable); LLM drafts using quote + prior message; same faithfulness check; queued for approval.
- `app/streamlit_app.py`: upload → needs review (editable) → evidence panel → quote editor with **live Python re-validation and re-pricing** → approve (logs episode with edit ops) → PDF and email preview. No real sending.
- Optional: pilot with 3–5 people × 5 requests; qualitative notes only.

**Gate G7:** end-to-end demo script passes headless; approval writes an episode with correct `edit_ops`; PDF totals equal quote JSON totals (tested).

### P8 — Bounded Negotiation (Stretch)
Owner config sets floor margin and an ordered concession ladder (discount steps, payment terms, onboarding waiver, scope swaps). LLM classifies the objection (price / scope / timeline / terms) and drafts the reply; **Python selects the lever and the numbers**, enforces the floor, and queues HITL approval. Evaluate against the simulated buyer vs an unbounded LLM negotiator: floor violations, close rate, margin retained. CaSiNo/DealOrNoDeal only seed objection phrasing.
**Gate G8:** zero floor violations across all simulated runs by test, not by sampling.

### P9 — Paper Artifacts and Freeze
`scripts/make_tables.py` → Markdown + LaTeX tables and figures; results frozen with config hash and LLM cache archive; `README.md` with exact reproduce commands; error analysis (top failure categories per experiment); limitations section drafted from §7.

---

## 6. Evaluation Framework

| Exp | Purpose | Arms | Key metrics |
|---|---|---|---|
| E1 | Extraction | styles: clean, casual, noisy-thread, bullet, PDF | Item F1, qty EM, deadline/budget EM, flag precision |
| E2 | Retrieval | R0–R4 | Recall@k, MRR, nDCG@10, hard-negative confusion |
| E3 | End-to-end ablation | A0–A4, gold and e2e seed modes | Dependency recall by depth, silent violations, total EM, % error |
| E4 | Generation faithfulness | writer with/without check | Numeric violation rate, clause-citation validity, required-section coverage |
| E5 | Learning | L0–L3 | Edit ops curve, held-out edit ops, lesson recovery, unsafe-adjustment rate |
| E6 | Negotiation (stretch) | bounded vs unbounded | Floor violations, close rate, margin retained |
| E7 | Domain-agnosticism | 4th micro-domain (~30 items) onboarded with YAML only | `git diff src/` empty; pipeline runs; headline metrics reported |

**Protocol:** fixed seeds; one LLM model per experiment; temperature 0; cached calls; all runs and failures kept in `reports/`; mean ± std and 95% CI; paired tests for L-arms; per-domain tables before any pooled number.

---

## 7. Threats to Validity and Limitations (write these into the paper)
- **Synthetic circularity:** the benchmark author also writes the hidden policies. Mitigations: policies hidden from runtime, 10% inconsistency noise, L3 diagnostic, optional human pilot. Claim "in simulation."
- **Simulated buyer** outcomes are model-based; win-rate results are secondary and illustrative.
- **LLM-rendered requests** can be cleaner than real clients; Enron boilerplate and RFP PDFs partially address this, with no gold labels for real data.
- **Three domains** are not "any business"; E7 adds one more data point only.
- **Single-model dependence:** report the model used; optionally replicate E3 with a second model.
- **Reranker/embedding results** are specific to catalog size (~100 items); do not extrapolate to large catalogs.

## 8. Risk Register

| Risk | Impact | Mitigation |
|---|---|---|
| LLM quota/rate limits | Stalls experiments | Disk cache, `--n` dev subsets, gold-needs learning mode, backoff |
| Docling install weight on Windows | Setup friction | PyMuPDF fallback behind a flag |
| LLM invents IDs/quantities | Wrong quotes | Constrained selector, `UNMATCHED`, validator + retry |
| Lessons overfit to noise | Bad adjustments | Candidate→active promotion, utility tracking, pruning, validator gate |
| Agent claims "done" without proof | Hidden defects | Gate reports with raw command output (see `INITIAL_PROMPT.md`) |
| Gold labels wrong | Invalid results | Gold derived by Python from the same spec; human spot-check at G2 |
| Scope creep | Core never finishes | Hard stops; P7–P9 locked behind G5/G6 |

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
