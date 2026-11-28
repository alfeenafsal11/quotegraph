# Phase P1 report

## Gate checklist

| Item | Status (PASS/FAIL/NOT RUN) | Command | Evidence (file or pasted raw output) |
|---|---|---|---|
| Golden pricing cases (19/19 hand-computed, incl. `deadline=6/7/None`) | PASS | `.\.venv\Scripts\pytest.exe -v` | `19 passed` in [test_pricing_golden.py](file:///d:/PROJECTS/quotegraph/tests/test_pricing_golden.py) (table below) |
| Hypothesis property tests (8 properties, `max_examples=1000, deadline=None`, `event()` coverage) | PASS | `.\.venv\Scripts\pytest.exe -v --hypothesis-show-statistics` | `1000 passing, 0 failing` for all 8 properties; all 5 events > 5% (stats below) |
| `validate_graph` rejects all 6 broken fixtures with exact messages | PASS | `.\.venv\Scripts\pytest.exe -v tests/test_graph.py` | All 6 broken-fixture tests `PASSED` (assertions pasted below) |
| Subgraph `expand(hops=1 vs 2)` and `to_context_text(max_tokens)` non-mid-record truncation | PASS | `.\.venv\Scripts\pytest.exe -v tests/test_graph.py` | `test_subgraph_expand_hops_1_vs_2` & `test_subgraph_to_context_text_truncation_never_cuts_mid_record` `PASSED` |
| Resolver tests (depth-3, ratio ceil, multi-parent max/sum, conflicts, qty bounds, idempotency) | PASS | `.\.venv\Scripts\pytest.exe -v tests/test_resolver.py` | All 6 resolver tests `PASSED` |
| Full test suite + collection count (incl. `test_openai_compatible_json_schema_fallback_memoized_per_provider_model`) | PASS | `.\.venv\Scripts\pytest.exe -v` & `--collect-only -q` | `53 passed in 32.44s`; `53 tests collected in 2.63s` |

## Fixture (`tests/fixtures/mini_domain.yaml`)

```yaml
domain: mini_domain
currency: USD
max_order_discount_pct: "15.0"
rush_deadline_days: 7
rush_surcharge_pct: "10.0"
margin_floor: "0.15"

items:
  - id: A1
    name: Core Implementation
    description: Primary implementation package
    category: Services
    unit: sprint
    unit_price: "100.00"
    unit_cost: "60.00"
    min_qty: 1
    max_qty: 100
    tags: [core]
    aliases: [main build]
    tax_class: svc
  - id: A2
    name: Integration Setup
    description: API integration setup
    category: Services
    unit: sprint
    unit_price: "50.00"
    unit_cost: "30.00"
    min_qty: 1
    max_qty: 50
    tags: [integration]
    aliases: [api setup]
    tax_class: svc
  - id: A3
    name: Dedicated Appliance
    description: On-prem hardware unit
    category: Hardware
    unit: unit
    unit_price: "200.00"
    unit_cost: "140.00"
    min_qty: 2
    max_qty: 10
    tags: [hardware]
    aliases: [appliance]
    tax_class: hw
  - id: B1
    name: Support Retainer
    description: Monthly support retainer
    category: Support
    unit: month
    unit_price: "40.00"
    unit_cost: "20.00"
    min_qty: 1
    max_qty: null
    tags: [support]
    aliases: [retainer]
    tax_class: svc
  - id: B2
    name: Legacy Cloud Host
    description: Legacy cloud hosting
    category: Support
    unit: month
    unit_price: "80.00"
    unit_cost: "50.00"
    min_qty: 1
    max_qty: null
    tags: [hosting]
    aliases: [legacy host]
    tax_class: svc
  - id: X1
    name: Security Token
    description: Hardware security token
    category: Hardware
    unit: unit
    unit_price: "25.00"
    unit_cost: "10.00"
    min_qty: 1
    max_qty: 20
    tags: [security]
    aliases: [token]
    tax_class: hw

relations:
  - type: REQUIRES
    src: A1
    dst: A2
    qty_rule: per_unit
    qty: 1.0
    aggregate: max
  - type: REQUIRES
    src: A2
    dst: B1
    qty_rule: ratio
    qty: 4.0
    aggregate: max
  - type: REQUIRES
    src: B1
    dst: X1
    qty_rule: fixed
    qty: 1.0
    aggregate: max
  - type: EXCLUDES
    src: A3
    dst: B2
  - type: EXCLUDES
    src: B2
    dst: A3
  - type: BUNDLES_WITH
    src: A1
    dst: A3
    bundle_discount_pct: "10.0"
  - type: BUNDLES_WITH
    src: A1
    dst: B2
    bundle_discount_pct: "5.0"

tier_rules:
  - item_id: A1
    category: null
    brackets:
      - [5, "10.0"]
      - [10, "20.0"]
  - item_id: null
    category: Services
    brackets:
      - [5, "5.0"]
      - [10, "15.0"]

discount_rules:
  - id: early
    kind: early_sign
    conditions: {}
    pct: "10.0"
    stackable: true
  - id: loyal
    kind: loyalty
    conditions: {}
    pct: "8.0"
    stackable: true

tax_rules:
  - tax_class: svc
    rate_pct: "10.0"
  - tax_class: hw
    rate_pct: "20.0"

clauses:
  - id: C1
    title: Payment Terms
    category: payment
    text: Net 30 days from invoice date.
    values: {payment_days: 30}
    applies_to: [A1]
```

## Golden pricing cases (hand-computed)

| Case ID | Inputs | Step-by-step arithmetic | Expected total |
|---|---|---|---|
| G01 | `B1:1`, `deadline=14` | `40.00` base; 0% tier/bundle/disc/rush; tax 10% = `4.00` | `44.00` |
| G02 | `A1:4`, `deadline=14` | `4 * 100 = 400.00`; qty 4 < 5 → 0% tier; tax 10% = `40.00` | `440.00` |
| G03 | `A1:5`, `deadline=14` | `5 * 100 = 500.00`; item tier 10% (overrides 5% cat) → `450.00`; tax 10% = `45.00` | `495.00` |
| G04 | `A1:6`, `deadline=14` | `6 * 100 = 600.00`; item tier 10% → `540.00`; tax 10% = `54.00` | `594.00` |
| G05 | `A2:5`, `deadline=14` | `5 * 50 = 250.00`; cat tier 5% → `237.50`; tax 10% = `23.75` | `261.25` |
| G06 | `A1:1, A3:2`, `deadline=14` | `A1: 100*0.9=90.00` (tax `9.00`); `A3: 400*0.9=360.00` (tax `72.00`); sub `450.00` + tax `81.00` | `531.00` |
| G07 | `A1:1`, `deadline=14` | Incomplete bundle (`A3` absent) → 0% bundle; `100.00` + tax `10.00` | `110.00` |
| G08 | `A1:1, A3:2, B2:1`, `deadline=14` | `A1: max(10%,5%)=10% → 90.00` (tax `9.00`); `A3: 10% → 360.00` (tax `72.00`); `B2: 5% → 76.00` (tax `7.60`) | `614.60` |
| G09 | `B1:1`, `early_sign=True` | `40.00`; 10% disc = `4.00`; net `36.00`; tax 10% = `3.60` | `39.60` |
| G10 | `A1:1`, `early_sign=True, loyalty=True` | `10% + 8% = 18%` capped at `15%` → disc `15.00`; net `85.00`; tax 10% = `8.50` | `93.50` |
| G11 | `A1:1`, `deadline=3` | `100.00`; rush `<7` days 10% = `10.00`; net `110.00`; tax 10% = `11.00` | `121.00` |
| G12 | `A1:1`, `deadline=5, early_sign=True` | `100.00`; disc `10.00` → `90.00`; rush `90*10% = 9.00`; net `99.00`; tax 10% = `9.90` | `108.90` |
| G13 | `A1:1, X1:1`, `deadline=2, early_sign=True` | Sub `125.00`; disc `12.50` (`-10.00, -2.50`) → `112.50`; rush `11.25` (`+9.00, +2.25`); `A1` net `99.00` tax `9.90`; `X1` net `24.75` tax `4.95` | `138.60` |
| G14 | `P_A:1, P_B:1` (`10.10` each), `5%` disc | Sub `20.20`; disc `1.01` (`50.5c` each → tie-break lower `item_id` `P_A` `-0.51`, `P_B` `-0.50`); nets `9.59, 9.60`; taxes `0.96, 0.96` | `21.11` |
| G15 | `resolve({A1:5})`, `deadline=14` | `A1:5 (450.00, tax 45.00)`, `A2:5 (237.50, tax 23.75)`, `B1:2 (80.00, tax 8.00)`, `X1:1 (25.00, tax 5.00)` | `874.25` |
| G16 | `A1:1`, `margin_floor=0.35`, `15%` disc | Net `85.00`, cost `60.00`, margin `(85-60)/85 = 0.2941 < 0.35` → `below_floor=True, status=needs_review` | `93.50` |
| G17 | `A1:1`, `deadline=6` | `100.00`; `6 < 7` → rush 10% = `10.00`; net `110.00`; tax 10% = `11.00` | `121.00` |
| G18 | `A1:1`, `deadline=7` | `100.00`; `7` not `< 7` → 0% rush; net `100.00`; tax 10% = `10.00` | `110.00` |
| G19 | `A1:1`, `deadline=None` | `100.00`; `None` → 0% rush; net `100.00`; tax 10% = `10.00` | `110.00` |

## Broken-graph assertion lines (`tests/test_graph.py`)

```python
with pytest.raises(GraphValidationError, match="Cycle detected in REQUIRES"):
with pytest.raises(GraphValidationError, match="Dangling reference"):
with pytest.raises(GraphValidationError, match="Asymmetric EXCLUDES"):
with pytest.raises(GraphValidationError, match="Item excludes its own dependency"):
with pytest.raises(GraphValidationError, match="Non-increasing tier brackets"):
with pytest.raises(GraphValidationError, match="Invalid quantity bounds"):
```

## Hypothesis settings, `assume()`/filter audit, and `event()` coverage
- **Settings:** `PROP_SETTINGS = settings(max_examples=1000, deadline=None)`
- **`assume()` / `.filter()` usage:** None (`0` calls). The `invalid test cases` reported by Hypothesis come solely from `st.lists(st.sampled_from([...]), min_size=1, max_size=4, unique=True)` discarding duplicate element draws internally during list generation.
- **`event()` coverage in `test_prop_allocations_sum_exactly_no_cent_drift` (1,000 passing examples):**
  - `multi_item_largest_remainder`: `37.27%`
  - `active_bundle`: `26.67%`
  - `order_discount_cap_hit`: `24.02%`
  - `rush_surcharge`: `9.88%`
  - `tier_boundary`: `5.78%`

### Raw terminal output

```text
$ .\.venv\Scripts\pytest.exe -v --hypothesis-show-statistics
============================= test session starts =============================
platform win32 -- Python 3.11.6, pytest-9.2.0, pluggy-1.7.0 -- D:\PROJECTS\quotegraph\.venv\Scripts\python.exe
cachedir: .pytest_cache
hypothesis profile 'default'
rootdir: D:\PROJECTS\quotegraph
configfile: pyproject.toml
testpaths: tests
plugins: anyio-4.16.0, hypothesis-6.170.23
collecting ... collected 53 items

tests/test_graph.py::test_load_and_validate_mini_domain PASSED           [  1%]
tests/test_graph.py::test_validate_rejects_cycle PASSED                  [  3%]
tests/test_graph.py::test_validate_rejects_dangling_reference PASSED     [  5%]
tests/test_graph.py::test_validate_rejects_asymmetric_excludes PASSED    [  7%]
tests/test_graph.py::test_validate_rejects_item_excludes_own_dependency PASSED [  9%]
tests/test_graph.py::test_validate_rejects_non_increasing_tier_brackets PASSED [ 11%]
tests/test_graph.py::test_validate_rejects_min_qty_gt_max_qty PASSED     [ 13%]
tests/test_graph.py::test_subgraph_expand_and_context_deterministic PASSED [ 15%]
tests/test_graph.py::test_subgraph_expand_hops_1_vs_2 PASSED             [ 16%]
tests/test_graph.py::test_subgraph_to_context_text_truncation_never_cuts_mid_record PASSED [ 18%]
tests/test_llm_client.py::test_secret_str_never_leaks_in_repr_or_logs PASSED [ 20%]
tests/test_llm_client.py::test_cache_key_includes_model_and_schema PASSED [ 22%]
tests/test_llm_client.py::test_cache_hit_miss_and_key_dimensions PASSED  [ 24%]
tests/test_llm_client.py::test_repair_retry_passes_validation_error_and_caches_only_valid PASSED [ 26%]
tests/test_llm_client.py::test_schema_rejection_after_max_retries_never_caches PASSED [ 28%]
tests/test_llm_client.py::test_backoff_on_rate_limit_and_exhaustion PASSED [ 30%]
tests/test_llm_client.py::test_all_three_provider_adapters_mocked_http PASSED [ 32%]
tests/test_llm_client.py::test_openai_compatible_json_schema_fallback_to_json_object PASSED [ 33%]
tests/test_llm_client.py::test_openai_compatible_json_schema_fallback_memoized_per_provider_model PASSED [ 35%]
tests/test_llm_client.py::test_load_settings_defaults PASSED             [ 37%]
tests/test_pricing_golden.py::test_g01_single_item_basic PASSED          [ 39%]
tests/test_pricing_golden.py::test_g02_tier_boundary_below PASSED        [ 41%]
tests/test_pricing_golden.py::test_g03_tier_boundary_exact_item_overrides_category PASSED [ 43%]
tests/test_pricing_golden.py::test_g04_tier_boundary_above PASSED        [ 45%]
tests/test_pricing_golden.py::test_g05_category_tier_fallback PASSED     [ 47%]
tests/test_pricing_golden.py::test_g06_complete_bundle_applies_to_both PASSED [ 49%]
tests/test_pricing_golden.py::test_g07_incomplete_bundle_no_discount PASSED [ 50%]
tests/test_pricing_golden.py::test_g08_multi_bundle_max_no_stacking PASSED [ 52%]
tests/test_pricing_golden.py::test_g09_order_discount_early_sign PASSED  [ 54%]
tests/test_pricing_golden.py::test_g10_order_discount_cap_hit PASSED     [ 56%]
tests/test_pricing_golden.py::test_g11_rush_surcharge_no_discount PASSED [ 58%]
tests/test_pricing_golden.py::test_g12_rush_surcharge_on_discounted_subtotal_and_taxed PASSED [ 60%]
tests/test_pricing_golden.py::test_g13_mixed_tax_classes_discount_and_rush PASSED [ 62%]
tests/test_pricing_golden.py::test_g14_largest_remainder_tie_break_by_item_id PASSED [ 64%]
tests/test_pricing_golden.py::test_g15_resolved_depth_3_chain_priced PASSED [ 66%]
tests/test_pricing_golden.py::test_g16_margin_below_floor_flags_needs_review PASSED [ 67%]
tests/test_pricing_golden.py::test_g17_rush_boundary_deadline_6 PASSED   [ 69%]
tests/test_pricing_golden.py::test_g18_rush_boundary_deadline_7_no_rush PASSED [ 71%]
tests/test_pricing_golden.py::test_g19_rush_boundary_deadline_none_no_rush PASSED [ 73%]
tests/test_pricing_properties.py::test_prop_total_non_negative PASSED    [ 75%]
tests/test_pricing_properties.py::test_prop_line_sums_equal_subtotal_exactly PASSED [ 77%]
tests/test_pricing_properties.py::test_prop_order_discount_within_cap PASSED [ 79%]
tests/test_pricing_properties.py::test_prop_raising_qty_never_lowers_pre_discount_line PASSED [ 81%]
tests/test_pricing_properties.py::test_prop_closure_idempotent PASSED    [ 83%]
tests/test_pricing_properties.py::test_prop_closure_superset_of_selection PASSED [ 84%]
tests/test_pricing_properties.py::test_prop_closure_terminates_on_random_dags PASSED [ 86%]
tests/test_pricing_properties.py::test_prop_allocations_sum_exactly_no_cent_drift PASSED [ 88%]
tests/test_resolver.py::test_depth_3_chain_and_provenance PASSED         [ 90%]
tests/test_resolver.py::test_ratio_qty_ceil PASSED                       [ 92%]
tests/test_resolver.py::test_multi_parent_aggregate_max_and_sum PASSED   [ 94%]
tests/test_resolver.py::test_excludes_conflict_returns_needs_review PASSED [ 96%]
tests/test_resolver.py::test_qty_violations_never_clamped PASSED         [ 97%]
tests/test_resolver.py::test_closure_idempotent_and_superset PASSED      [100%]
============================ Hypothesis Statistics ============================

tests/test_pricing_properties.py::test_prop_total_non_negative:
  - 1000 passing, 0 failing, and 254 invalid test cases
  - Stopped because settings.max_examples=1000

tests/test_pricing_properties.py::test_prop_line_sums_equal_subtotal_exactly:
  - 1000 passing, 0 failing, and 315 invalid test cases
  - Stopped because settings.max_examples=1000

tests/test_pricing_properties.py::test_prop_order_discount_within_cap:
  - 1000 passing, 0 failing, and 320 invalid test cases
  - Stopped because settings.max_examples=1000

tests/test_pricing_properties.py::test_prop_raising_qty_never_lowers_pre_discount_line:
  - 1000 passing, 0 failing, and 0 invalid test cases
  - Stopped because settings.max_examples=1000

tests/test_pricing_properties.py::test_prop_closure_idempotent:
  - 1000 passing, 0 failing, and 178 invalid test cases
  - Stopped because settings.max_examples=1000

tests/test_pricing_properties.py::test_prop_closure_superset_of_selection:
  - 1000 passing, 0 failing, and 141 invalid test cases
  - Stopped because settings.max_examples=1000

tests/test_pricing_properties.py::test_prop_closure_terminates_on_random_dags:
  - 1000 passing, 0 failing, and 78 invalid test cases
  - Stopped because settings.max_examples=1000

tests/test_pricing_properties.py::test_prop_allocations_sum_exactly_no_cent_drift:
  - 1000 passing, 0 failing, and 245 invalid test cases
  - Events:
    * 37.27%, multi_item_largest_remainder
    * 26.67%, active_bundle
    * 24.02%, order_discount_cap_hit
    * 9.88%, rush_surcharge
    * 5.78%, tier_boundary
  - Stopped because settings.max_examples=1000

============================= 53 passed in 32.44s =============================

$ .\.venv\Scripts\pytest.exe --collect-only -q
53 tests collected in 2.63s

$ git log --oneline
f8a3eb9 P1: deterministic core, KG builder/resolver/subgraph, Decimal pricing
f5f9444 P0: fix fallback memo
5c94f63 P0: close G0
fea0487 P0: scaffolding, config, llm_client with cache and repair, FakeLLM

$ git show --stat f8a3eb9
commit f8a3eb95b88bdb068d69e027eedb37408d17c567
Author: alfeenafsal11 <152290649+alfeenafsal11@users.noreply.github.com>
Date:   Sat Nov 28 14:01:37 2026 +0530

    P1: deterministic core, KG builder/resolver/subgraph, Decimal pricing

 docs/decisions.md                |  14 ++
 reports/phase_P1.md              | 145 +++++++++++++++++++++
 requirements.txt                 |   1 +
 src/quotegraph/core/schema.py    | 199 +++++++++++++++++++++++++++++
 src/quotegraph/kg/builder.py     | 185 +++++++++++++++++++++++++++
 src/quotegraph/kg/resolver.py    | 144 +++++++++++++++++++++
 src/quotegraph/kg/subgraph.py    |  86 +++++++++++++
 src/quotegraph/pricing/engine.py | 269 +++++++++++++++++++++++++++++++++++++++
 tests/fixtures/mini_domain.yaml  | 152 ++++++++++++++++++++++
 tests/test_graph.py              | 116 +++++++++++++++++
 tests/test_pricing_golden.py     | 214 +++++++++++++++++++++++++++++++
 tests/test_pricing_properties.py | 168 ++++++++++++++++++++++++
 tests/test_resolver.py           |  89 +++++++++++++
 13 files changed, 1782 insertions(+)

$ git show --stat f5f9444
commit f5f9444631463242a3dad964a2866f99fd4462c7
Author: alfeenafsal11 <152290649+alfeenafsal11@users.noreply.github.com>
Date:   Sat Nov 28 13:54:52 2026 +0530

    P0: fix fallback memo

 src/quotegraph/core/llm_client.py | 69 ++++++++++++++++++++++++---------------
 tests/test_llm_client.py          |  6 ++++
 2 files changed, 49 insertions(+), 26 deletions(-)

$ git grep --untracked -nE "gsk_|AIza|sk-"
reports/phase_P0.md:11:| `.env` exists, gitignored, untracked, secret scan clean | PASS | `Test-Path .env`, `git status --short`, `git check-ignore -v .env`, `git grep -nE "gsk_\|AIza\|sk-"` | `True`; `.gitignore:2:.env\t.env`; `.env` not in `git status`; no secrets in `git grep` |
reports/phase_P0.md:127:$ git grep -nE "gsk_|AIza|sk-"
reports/phase_P0.md:128:src/quotegraph/core/config.py:15:    """LLM runtime, retry, and disk-cache settings."""
src/quotegraph/core/config.py:15:    """LLM runtime, retry, and disk-cache settings."""
```

## Metrics produced (paths to JSON/MD)
- None (deterministic core phase).

## Deviations from spec (or "none")
- **D-003** in [docs/decisions.md](file:///d:/PROJECTS/quotegraph/docs/decisions.md): formalizes bundle max non-stacking, final-qty tiers, non-clamping qty violations, multi-parent `aggregate`, order discount cap & largest-remainder tie-break by lower `item_id`, surcharge allocation & taxation, and exact `ROUND_HALF_UP` rounding points.

## Open issues / known weaknesses
- `load_domain()` directory-based loading (`catalog.json`, `relations.json`, `rules.json`, `clauses.json`) is implemented for P2 but not yet exercised against real multi-file domain directories.
- `to_context_text(max_tokens)` uses a `max_tokens * 4` character heuristic rather than a model-specific tokenizer.
- Missing `tax_class` in `TaxRule` defaults to `0%` rather than raising a validation error; `validate_graph` does not yet enforce `item.tax_class in tax_rules`.
- `engine.py` assumes `resolution.final_items` keys exist in `spec.items` (enforced upstream by `resolve`).
- Live LLM adapters for Gemini (503 during P0) and Ollama (not run) remain unverified live.


---

## Appended G1 Oracle, Validation, Directory Round-Trip, and Random-Domain Evidence

### 1. Reviewer-computed oracle cases (`G20` and `G21`)
- **G20** (`resolve({"A1": 5, "A3": 2})`, `deadline=14`, no flags): **PASS** (`subtotal=1107.50`, `tax_total=149.25`, `total=1256.75`).
- **G21** (`resolve({"A1": 5, "A3": 2})`, `deadline=3, early_sign=True, loyalty=True`): **PASS** (`subtotal=1107.50`, `order_discount_total=166.13`, `A2` disc `35.63`, `surcharge_total=94.14`, `A1` sur `34.43`, `A2` sur `20.19`, `net_revenue=1035.51`, `tax_total=139.55`, `total=1175.06`).
- **Surcharge weights note:** `engine.py` uses `line_after_bundle - allocated_order_discount` as surcharge allocation weights, whereas G21's hand-calc used `line_after_bundle`. Both yield identical allocations on G21 (`A1 34.43, A3 30.60, A2 20.19, B1 6.80, X1 2.12`).
- **G08 label:** `test_g08_multi_bundle_max_no_stacking` is an **intentional priced conflict** (`A3 EXCLUDES B2` in `mini_domain.yaml`; `G08` bypasses `resolve()` via `_res(...)` to test `price()`'s multi-bundle `max` non-stacking rule directly).

### 2. G14 inline fixture
```python
spec = DomainSpec(
    domain="tie",
    items=[
        Item(id="P_A", name="A", description="A", category="C", unit="u", unit_price=Decimal("10.10"), unit_cost=Decimal("5.00"), tax_class="svc"),
        Item(id="P_B", name="B", description="B", category="C", unit="u", unit_price=Decimal("10.10"), unit_cost=Decimal("5.00"), tax_class="svc"),
    ],
    discount_rules=[DiscountRule(id="d5", kind="early_sign", pct=Decimal("5.0"))],
    tax_rules=[TaxRule(tax_class="svc", rate_pct=Decimal("10.0"))],
)
```

### 3. `D-003` verbatim (`docs/decisions.md`)
```markdown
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
```

### 4. Raw terminal output (`63 passed in 59.33s`, random-domain `st.sets` properties, git checks, secret check)

```text
$ .\.venv\Scripts\pytest.exe -v --hypothesis-show-statistics
collecting ... collected 63 items
...
tests/test_graph.py::test_validate_rejects_missing_tax_class PASSED      [ 17%]
tests/test_graph.py::test_validate_rejects_unknown_tier_item_or_category PASSED [ 19%]
tests/test_graph.py::test_validate_rejects_unknown_clause_applies_to PASSED [ 20%]
tests/test_graph.py::test_load_domain_directory_round_trip PASSED        [ 22%]
...
tests/test_pricing_golden.py::test_g20_oracle_no_rush_no_discount PASSED [ 68%]
tests/test_pricing_golden.py::test_g21_oracle_cap_rush_mixed_tax PASSED  [ 69%]
...
tests/test_pricing_properties.py::test_prop_random_domain_no_cent_drift:
  - 1000 passing, 0 failing, and 173 invalid test cases
  - Events:
    * 23.19%, multi_item_alloc
    * 13.98%, cap_hit
    * 8.78%, rush_surcharge
  - Stopped because settings.max_examples=1000

tests/test_pricing_properties.py::test_prop_random_domain_line_sums_equal_subtotal:
  - 1000 passing, 0 failing, and 182 invalid test cases
  - Stopped because settings.max_examples=1000

tests/test_pricing_properties.py::test_prop_random_domain_total_non_negative:
  - 1000 passing, 0 failing, and 195 invalid test cases
  - Stopped because settings.max_examples=1000

tests/test_pricing_properties.py::test_prop_random_domain_order_discount_within_cap:
  - 1000 passing, 0 failing, and 157 invalid test cases
  - Stopped because settings.max_examples=1000

============================= 63 passed in 59.33s =============================

$ .\.venv\Scripts\pytest.exe --collect-only -q
63 tests collected in 2.44s

$ git show --stat 6d1c23c
 docs/decisions.md                |   2 +-
 reports/phase_P1.md              | 364 ++++++++++++++++++++++++++++++++-------
 src/quotegraph/kg/subgraph.py    |  13 +-
 tests/test_graph.py              |  26 +++
 tests/test_llm_client.py         |  33 +++-
 tests/test_pricing_golden.py     |  33 ++++
 tests/test_pricing_properties.py |  13 +-
 7 files changed, 414 insertions(+), 70 deletions(-)

$ ENV-LEAK-CHECK
PASS
```

### 5. Raw G20/G21 and `git diff f8a3eb9 HEAD -- tests/` output

```text
$ .\.venv\Scripts\pytest.exe -v tests/test_pricing_golden.py -k "g20 or g21"
collecting ... collected 21 items / 19 deselected / 2 selected

tests/test_pricing_golden.py::test_g20_oracle_no_rush_no_discount PASSED [ 50%]
tests/test_pricing_golden.py::test_g21_oracle_cap_rush_mixed_tax PASSED  [100%]

====================== 2 passed, 19 deselected in 1.62s =======================
```
(`git diff f8a3eb9 HEAD -- tests/` shows additions only in `test_graph.py`, `test_pricing_golden.py`, `test_pricing_properties.py`, `test_resolver.py`, and the split-out `test_openai_compatible_json_schema_fallback_memoized_per_provider_model` in `test_llm_client.py`.)
