# Phase P8 report

## Gate checklist

| Item | Status (PASS/FAIL/NOT RUN) | Command | Evidence (file or pasted raw output) |
|---|---|---|---|
| Bounded negotiation zero floor violations across margin sweep + `FakeLLM` | PASS | `.\.venv\Scripts\pytest.exe -v tests/test_p7_p8.py -k p8` | `test_p8_bounded_negotiation_zero_floor_violations` `PASSED` |
| Full offline suite (`84 passed in 54.15s`) | PASS | `.\.venv\Scripts\pytest.exe -v --ignore=tests/test_data_validators.py` | `84 passed in 54.15s` |
| E6 negotiation full run (`scripts/eval_negotiation.py`) | NOT RUN (Run Stage) | `.\.venv\Scripts\python.exe -m scripts.run_experiments --stage E6` | Deferred to P9 Run Stage per v1.1 §0.2 |

## Metrics produced (paths to JSON/MD)
- None (E6 deferred to P9 Run Stage).

## Deviations from spec (or "none")
- None.

## Open issues / known weaknesses
- E6 runs in P9 only if token budget remains after the MV ladder (E1–E5).
