# Phase P2 report (Build Stage)

## Gate checklist

| Item | Status (PASS/FAIL/NOT RUN) | Command | Evidence (file or pasted raw output) |
|---|---|---|---|
| Domain catalogs + `sim/` templates (all 3 domains: 100 items, 40 REQUIRES, 14 EXCLUDES pairs, 9 bundles, 40 tiers, 12 clauses) | PASS | `.\.venv\Scripts\python.exe -m scripts.generate_catalogs --domain all` | `validate_graph` passed for `it_agency`, `machinery`, `events` (`task-349`) |
| `D-005` (`--splits dev,test,fewshot:8`), `D-006` (`LLM_ENV_FILE` + generator guard), exit `75` on daily cap, `MANIFEST.json` + `data_hash` | PASS | `.\.venv\Scripts\pytest.exe -v tests/test_llm_client.py` | `14 passed` incl. `test_llm_env_file_override_and_daily_quota_error` & `test_cache_key_includes_model_and_schema` |
| No-leakage test (`tests/test_no_leakage.py`) | PASS | `.\.venv\Scripts\pytest.exe -v tests/test_no_leakage.py` | `1 passed in 0.53s` |
| Token budget & unified runner (`scripts/estimate_budget.py`, `scripts/run_experiments.py`, `scripts/run_loop.ps1`) | PASS | `.\.venv\Scripts\python.exe -m scripts.estimate_budget` | `Wrote reports\token_budget.md (total_calls=6316, total_tokens=6763148)` |
| Full `requests.jsonl` generation & `tests/test_data_validators.py` | NOT RUN (Run Stage) | User terminal: `generate_requests.py --domain <d>` | Deferred to user terminals per v1.1 §0.2 (see [reports/BLOCKERS.md](file:///d:/PROJECTS/quotegraph/reports/BLOCKERS.md)) |

## Metrics produced (paths to JSON/MD)
- [reports/token_budget.md](file:///d:/PROJECTS/quotegraph/reports/token_budget.md)
- [reports/dataset_stats.md](file:///d:/PROJECTS/quotegraph/reports/dataset_stats.md)

## Deviations from spec (or "none")
- **D-004, D-005, D-006** in [docs/decisions.md](file:///d:/PROJECTS/quotegraph/docs/decisions.md).

## Open issues / known weaknesses
- `requests.jsonl` for `it_agency`, `machinery`, and `events` must be generated in the user's terminals before running `tests/test_data_validators.py` and P4/P9 experiments.
