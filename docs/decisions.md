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

## D-003 (P1): Deterministic KG, Resolution, and Pricing Rules
- A bundle's `bundle_discount_pct` applies to **both** member lines when both are present; if a line is in several active bundles, use the `max` pct (no stacking).
- Tier bracket lookup uses the line's **final qty** (after closure). Item-level tier rule overrides category-level.
- Closure never clamps quantities: `min_qty`/`max_qty` violations are returned in `Resolution.violations` and `status = "needs_review"`.
- `REQUIRES` with several parents combines by `relation.aggregate` (default `max`).
- Order-level discount: sum eligible pct, cap at `max_order_discount_pct` (config default `15`), pro-rate to lines by largest remainder using `line_after_bundle` as allocation weights, ties broken by `item_id` ascending (the lexicographically lower `item_id` gets the extra cent).
- Surcharge applies to the discounted subtotal (`subtotal - order_discount_total`), is allocated to lines by largest remainder (ties by lower `item_id`) using `line_after_bundle - allocated_order_discount` as allocation weights (note: using `line_after_bundle` weights as in G21 hand-calculation yields the same result on G21, though could differ by 1 cent on inputs with uneven discount rounding), and **tax applies per line to `line_net` (after discount and including allocated surcharge)** using each line's `tax_class`.
- Margin definition: `(net_revenue - total_cost) / net_revenue` quantized to 4 decimal places (`0.0001`, `ROUND_HALF_UP`), where `net_revenue = sum(line_net)` and `total_cost = sum(qty * unit_cost)`; `below_floor = margin < margin_floor`.
- **Rounding points (exact):**
  - Steps 1–3 (`line_base`, volume tier, bundle) in full `Decimal` precision; quantize each line to `0.01` (`ROUND_HALF_UP`) after the bundle step.
  - `subtotal` = sum of those quantized lines. `order_discount_total = quantize(subtotal * capped_pct / 100)`. Allocate to lines in cents by largest remainder (ties by `item_id`).
  - `surcharge_total = quantize((subtotal - order_discount_total) * rush_pct / 100)`. Allocate to lines in cents by largest remainder (ties by `item_id`).
  - `line_net = line - alloc_discount + alloc_surcharge`. `tax_line = quantize(line_net * rate / 100)`. All totals are sums of the rounded lines.
- All money is `Decimal`, never `float`; JSON stores money as strings.

## D-004 (P2): Gemini free tier dropped for bulk generation
- **Context:** Gemini `gemini-3.6-flash` / `gemini-3.8-flash` exhibited a free request quota of 20, 18–77 s per trivial call, HTTP 503s, and timeouts (`scripts/diag_gemini.py`).
- **Decision:** Drop Gemini for bulk generation/experiments; keep the adapter as "verified once".

## D-005 (P2): Scoped request rendering (`--splits dev,test,fewshot:8`)
- **Context:** Full 450-request rendering exceeds free-tier daily token caps, and E5 runs in gold-needs mode without reading `stream_train` text.
- **Decision:** Default `--splits dev,test,fewshot:8` renders `dev` (30), `test` (60), and 8 `stream_train` few-shot rows per domain (~98/domain). Unrendered `stream_train` rows keep `gold` and `context` with `text: null`; validators check verbatim mentions only where `text` is non-null. Existing cached `it_agency` renders are preserved.

## D-006 (P2): Per-process env files (`LLM_ENV_FILE`) and generator guard
- **Context:** Shell env var leaks caused cross-provider runs.
- **Decision:** Support `LLM_ENV_FILE` (e.g. `.env.groq`, `.env.cerebras`, `.env.mistral`), gitignore `.env.*` (included in secret scan), print generator settings at start, and refuse to run a domain whose recorded generator in `MANIFEST.json` differs unless `--allow-generator-change` is passed.

## D-007 (P3): PyMuPDF default PDF backend (`use_docling=False`)
- **Context:** Docling pulls heavy Windows/CUDA dependencies (`torch` + OCR models).
- **Decision:** Use `pymupdf` (`fitz`) as the default PDF parser in `ingest/parser.py` with `use_docling=True` supported behind a flag when Docling is installed.

## D-008 (P4): Retrieval dependencies pinned
- **Decision:** Pinned `rank-bm25==0.2.2`, `sentence-transformers==6.3.0`, and `chromadb==1.5.9` in `requirements.txt` for P4 hybrid retrieval and P6 lesson memory.

## D-009 to D-015 (v1.2–v1.3 Alignment)
- **D-009:** Render prompt specifies `deadline_days` as client's required delivery timeline (never quote-response deadline) and forbids placeholder names like `[Name]`.
- **D-010:** Segment, loyalty, early-sign, and currency are customer-profile metadata supplied with each request, not extracted from text; E1 grades items/qty/deadline/budget only.
- **D-011:** Gold-status audit: if >20% of non-trap gold quotes are `needs_review`, fix sampler before rendering.
- **D-012:** Dataset stats computed from gold for all rows of all domains; rendered counts reported separately.
- **D-013:** Cerebras dropped; all 3 domains rendered on Groq `gpt-oss-120b` with uniform `reasoning_effort="low"`, `max_completion_tokens=1200`.
- **D-014:** Budget cuts: E3 stops after pricing (writer runs only in E4); L0 makes 0 LLM calls; adjuster skipped when no active lesson applies.
- **D-015:** Mistral dropped; evaluation (E1, E3, E4, E5) runs on Cloudflare Workers AI (`.env.cloudflare`, OpenAI-compatible endpoint) subject to a 10-request `scripts/pilot_evaluator.py` capability pilot before E1.

## D-016 to D-019 (v1.4 Same-Day Completion Mode)
- **D-016 (Template request renderer):** Added `--template-render` to `scripts/generate_requests.py` to render all 5 request styles (`clean_email`, `casual_email`, `noisy_thread`, `bullet_list`, `pdf_table` via ReportLab) deterministically in Python without LLM calls, embedding every gold item's `name` or `aliases` verbatim.
- **D-017 (Same-day eval scope):** Keep E2 (all 3 domains, full split, 0 LLM calls) and E3 gold mode (all 3 domains, full test split, 0 LLM calls) at 100%; support `--n` cleanly in `run_experiments.py` for E1/E3 e2e (`--n 20`) and E4 (`--n 10`).
- **D-018 (Deferred scope):** Live E5, E6, E7, `fetch_external.py`, and `docling` are deferred to future work; P6/P7/P8 remain implemented and verified via unit tests; `memory/lessons.py` stays JSON + cosine similarity.
- **D-019 (Evaluator fallback):** If `.env.cloudflare` fails `pilot_evaluator.py`, fall back to local Ollama (`LLM_ENV_FILE=.env.ollama`) or Groq (`qwen/qwen3.8-27b`) and record the evaluator in `MANIFEST.json`.
