# Phase P3 report

## Gate checklist

| Item | Status (PASS/FAIL/NOT RUN) | Command | Evidence (file or pasted raw output) |
|---|---|---|---|
| Parser tests (`.txt`, `.eml`, synthetic ReportLab `.pdf` with table) | PASS | `.\.venv\Scripts\pytest.exe -v tests/test_extraction.py` | `test_parse_txt_and_eml` & `test_parse_synthetic_pdf_with_table` `PASSED` |
| Extraction agent tests (`FakeLLM` ambiguity flags, few-shot split leakage guard) | PASS | `.\.venv\Scripts\pytest.exe -v tests/test_extraction.py` | `test_extract_ambiguity_flags_when_qty_missing` & `test_extract_rejects_non_train_few_shot` `PASSED` |
| No-leakage test (`tests/test_no_leakage.py`) | PASS | `.\.venv\Scripts\pytest.exe -v tests/test_no_leakage.py` | `1 passed` |
| E1 full run (`scripts/eval_extraction.py`) | NOT RUN (Run Stage) | `.\.venv\Scripts\python.exe -m scripts.run_experiments --stage E1` | Deferred to P9 Run Stage per v1.1 §0.2 |

### Raw terminal output

```text
$ .\.venv\Scripts\pytest.exe -v tests/test_extraction.py tests/test_no_leakage.py
============================= test session starts =============================
platform win32 -- Python 3.11.6, pytest-9.2.0, pluggy-1.7.0 -- D:\PROJECTS\quotegraph\.venv\Scripts\python.exe
cachedir: .pytest_cache
hypothesis profile 'default'
rootdir: D:\PROJECTS\quotegraph
configfile: pyproject.toml
plugins: anyio-4.16.0, hypothesis-6.170.23
collecting ... collected 5 items

tests/test_extraction.py::test_parse_txt_and_eml PASSED                  [ 20%]
tests/test_extraction.py::test_parse_synthetic_pdf_with_table PASSED     [ 40%]
tests/test_extraction.py::test_extract_ambiguity_flags_when_qty_missing PASSED [ 60%]
tests/test_extraction.py::test_extract_rejects_non_train_few_shot PASSED [ 80%]
tests/test_no_leakage.py::test_no_sim_leakage_in_runtime_code PASSED     [100%]

============================== 5 passed in 2.55s ==============================
```

## Metrics produced (paths to JSON/MD)
- None (E1 deferred to P9 Run Stage).

## Deviations from spec (or "none")
- **D-007** in [docs/decisions.md](file:///d:/PROJECTS/quotegraph/docs/decisions.md): `pymupdf` (`pymupdf==2.2`) is the default PDF parser with `use_docling=True` behind a flag.

## Open issues / known weaknesses
- `docling` backend (`use_docling=True`) is unverified in this environment; E1 live extraction metrics await P9.
