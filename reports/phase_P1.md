# Phase P1 report

## Gate checklist

| Item | Status (PASS/FAIL/NOT RUN) | Command | Evidence (file or pasted raw output) |
|---|---|---|---|
| Golden pricing cases (16/16 hand-computed) | PASS | `.\.venv\Scripts\pytest.exe -v` | `16 passed` in [test_pricing_golden.py](file:///d:/PROJECTS/quotegraph/tests/test_pricing_golden.py) (table + raw output below) |
| Hypothesis property tests (8 properties, `max_examples=1000, deadline=None`) | PASS | `.\.venv\Scripts\pytest.exe -v --hypothesis-show-statistics` | `1000 passing, 0 failing` for all 8 properties (raw stats below) |
| `validate_graph` rejects all 6 broken fixtures with exact messages | PASS | `.\.venv\Scripts\pytest.exe -v tests/test_graph.py` | All 6 broken-fixture tests `PASSED` |
| Resolver tests (depth-3 chain, ratio ceil, multi-parent max/sum, conflicts, qty bounds, idempotency) | PASS | `.\.venv\Scripts\pytest.exe -v tests/test_resolver.py` | All 6 resolver tests `PASSED` |
| Full test suite + collection count | PASS | `.\.venv\Scripts\pytest.exe -v` & `--collect-only -q` | `47 passed in 26.84s`; `47 tests collected in 1.92s` |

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
| G14 | `P_A:1, P_B:1` (`10.10` each), `5%` disc | Sub `20.20`; disc `1.01` (`50.5c` each → tie-break `P_A` `-0.51`, `P_B` `-0.50`); nets `9.59, 9.60`; taxes `0.96, 0.96` | `21.11` |
| G15 | `resolve({A1:5})`, `deadline=14` | `A1:5 (450.00, tax 45.00)`, `A2:5 (237.50, tax 23.75)`, `B1:2 (80.00, tax 8.00)`, `X1:1 (25.00, tax 5.00)` | `874.25` |
| G16 | `A1:1`, `margin_floor=0.35`, `15%` disc | Net `85.00`, cost `60.00`, margin `(85-60)/85 = 0.2941 < 0.35` → `below_floor=True, status=needs_review` | `93.50` |

## Hypothesis settings
`PROP_SETTINGS = settings(max_examples=1000, deadline=None)`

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
collecting ... collected 47 items

tests/test_graph.py::test_load_and_validate_mini_domain PASSED           [  2%]
tests/test_graph.py::test_validate_rejects_cycle PASSED                  [  4%]
tests/test_graph.py::test_validate_rejects_dangling_reference PASSED     [  6%]
tests/test_graph.py::test_validate_rejects_asymmetric_excludes PASSED    [  8%]
tests/test_graph.py::test_validate_rejects_item_excludes_own_dependency PASSED [ 10%]
tests/test_graph.py::test_validate_rejects_non_increasing_tier_brackets PASSED [ 12%]
tests/test_graph.py::test_validate_rejects_min_qty_gt_max_qty PASSED     [ 14%]
tests/test_graph.py::test_subgraph_expand_and_context_deterministic PASSED [ 17%]
tests/test_llm_client.py::test_secret_str_never_leaks_in_repr_or_logs PASSED [ 19%]
tests/test_llm_client.py::test_cache_key_includes_model_and_schema PASSED [ 21%]
tests/test_llm_client.py::test_cache_hit_miss_and_key_dimensions PASSED  [ 23%]
tests/test_llm_client.py::test_repair_retry_passes_validation_error_and_caches_only_valid PASSED [ 25%]
tests/test_llm_client.py::test_schema_rejection_after_max_retries_never_caches PASSED [ 27%]
tests/test_llm_client.py::test_backoff_on_rate_limit_and_exhaustion PASSED [ 29%]
tests/test_llm_client.py::test_all_three_provider_adapters_mocked_http PASSED [ 31%]
tests/test_llm_client.py::test_openai_compatible_json_schema_fallback_to_json_object PASSED [ 34%]
tests/test_llm_client.py::test_load_settings_defaults PASSED             [ 36%]
tests/test_pricing_golden.py::test_g01_single_item_basic PASSED          [ 38%]
tests/test_pricing_golden.py::test_g02_tier_boundary_below PASSED        [ 40%]
tests/test_pricing_golden.py::test_g03_tier_boundary_exact_item_overrides_category PASSED [ 42%]
tests/test_pricing_golden.py::test_g04_tier_boundary_above PASSED        [ 44%]
tests/test_pricing_golden.py::test_g05_category_tier_fallback PASSED     [ 46%]
tests/test_pricing_golden.py::test_g06_complete_bundle_applies_to_both PASSED [ 48%]
tests/test_pricing_golden.py::test_g07_incomplete_bundle_no_discount PASSED [ 51%]
tests/test_pricing_golden.py::test_g08_multi_bundle_max_no_stacking PASSED [ 53%]
tests/test_pricing_golden.py::test_g09_order_discount_early_sign PASSED  [ 55%]
tests/test_pricing_golden.py::test_g10_order_discount_cap_hit PASSED     [ 57%]
tests/test_pricing_golden.py::test_g11_rush_surcharge_no_discount PASSED [ 59%]
tests/test_pricing_golden.py::test_g12_rush_surcharge_on_discounted_subtotal_and_taxed PASSED [ 61%]
tests/test_pricing_golden.py::test_g13_mixed_tax_classes_discount_and_rush PASSED [ 63%]
tests/test_pricing_golden.py::test_g14_largest_remainder_tie_break_by_item_id PASSED [ 65%]
tests/test_pricing_golden.py::test_g15_resolved_depth_3_chain_priced PASSED [ 68%]
tests/test_pricing_golden.py::test_g16_margin_below_floor_flags_needs_review PASSED [ 70%]
tests/test_pricing_properties.py::test_prop_total_non_negative PASSED    [ 72%]
tests/test_pricing_properties.py::test_prop_line_sums_equal_subtotal_exactly PASSED [ 74%]
tests/test_pricing_properties.py::test_prop_order_discount_within_cap PASSED [ 76%]
tests/test_pricing_properties.py::test_prop_raising_qty_never_lowers_pre_discount_line PASSED [ 78%]
tests/test_pricing_properties.py::test_prop_closure_idempotent PASSED    [ 80%]
tests/test_pricing_properties.py::test_prop_closure_superset_of_selection PASSED [ 82%]
tests/test_pricing_properties.py::test_prop_closure_terminates_on_random_dags PASSED [ 85%]
tests/test_pricing_properties.py::test_prop_allocations_sum_exactly_no_cent_drift PASSED [ 87%]
tests/test_resolver.py::test_depth_3_chain_and_provenance PASSED         [ 89%]
tests/test_resolver.py::test_ratio_qty_ceil PASSED                       [ 91%]
tests/test_resolver.py::test_multi_parent_aggregate_max_and_sum PASSED   [ 93%]
tests/test_resolver.py::test_excludes_conflict_returns_needs_review PASSED [ 95%]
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
  - 1000 passing, 0 failing, and 123 invalid test cases
  - Stopped because settings.max_examples=1000

tests/test_pricing_properties.py::test_prop_closure_terminates_on_random_dags:
  - 1000 passing, 0 failing, and 41 invalid test cases
  - Stopped because settings.max_examples=1000

tests/test_pricing_properties.py::test_prop_allocations_sum_exactly_no_cent_drift:
  - 1000 passing, 0 failing, and 303 invalid test cases
  - Stopped because settings.max_examples=1000

============================= 47 passed in 26.84s =============================

$ .\.venv\Scripts\pytest.exe --collect-only -q
47 tests collected in 1.92s
```

## Metrics produced (paths to JSON/MD)
- None (deterministic core phase).

## Deviations from spec (or "none")
- **D-003** in [docs/decisions.md](file:///d:/PROJECTS/quotegraph/docs/decisions.md): formalizes bundle max non-stacking, final-qty tiers, non-clamping qty violations, multi-parent `aggregate`, order discount cap & largest-remainder tie-break by `item_id`, surcharge allocation & taxation, and exact `ROUND_HALF_UP` rounding points.

## Open issues / known weaknesses
- None.
