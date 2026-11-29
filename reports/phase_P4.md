# Phase P4 report

## Gate checklist

| Item | Status (PASS/FAIL/NOT RUN) | Command | Evidence (file or pasted raw output) |
|---|---|---|---|
| Retrieval unit tests (`test_reciprocal_rank_fusion_deterministic`, `test_retriever_modes_r0_to_r4_on_mini_domain`) | PASS | `.\.venv\Scripts\pytest.exe -v tests/test_retrieval.py` | `2 passed` (included in `84 passed in 54.15s`) |
| No-leakage test (`tests/test_no_leakage.py`) | PASS | `.\.venv\Scripts\pytest.exe -v tests/test_no_leakage.py` | `1 passed` |
| E2 retrieval ablation (`scripts/eval_retrieval.py`) | NOT RUN (blocked on P2 `requests.jsonl`) | `.\.venv\Scripts\python.exe -m scripts.eval_retrieval --domain all --split dev` | Deferred until P2 `requests.jsonl` generation completes in user terminals (see [BLOCKERS.md](file:///d:/PROJECTS/quotegraph/reports/BLOCKERS.md)) |

## Metrics produced (paths to JSON/MD)
- None (E2 awaits P2 `requests.jsonl` generation).

## Deviations from spec (or "none")
- **D-008** in [docs/decisions.md](file:///d:/PROJECTS/quotegraph/docs/decisions.md): pinned `rank-bm25==0.2.2`, `sentence-transformers==6.3.0`, `chromadb==1.5.9`.

## Open issues / known weaknesses
- `eval_retrieval.py` requires `requests.jsonl` from P2 Run Stage before producing `reports/tables/E2_retrieval.md`.
