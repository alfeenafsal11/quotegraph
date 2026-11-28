# QuoteGraph — Antigravity Kickoff Prompt

**Before pasting**
1. Create the repo folder `quotegraph/` and open it as the Antigravity workspace.
2. Put `IMPLEMENTATION_PLAN.md`, `DFD.md`, `PROJECT_STRUCTURE.md`, `DATASETS.md` into `quotegraph/docs/`.
3. Start a new agent conversation (Planning mode for P1, P5, P6; Fast is fine for P0 and P7). Paste everything below the line.
4. At each ★ stop, bring the `reports/phase_Px.md` file back for review before replying "proceed".

---

## PROMPT (paste from here)

You are the implementation agent for **QuoteGraph**, an academic Agentic-AI/LLM project: a quotation agent for small businesses (RAG + GraphRAG dependency resolution + deterministic Python pricing + LLM agents + win/loss lesson memory + human-in-the-loop).

**Spec (read fully before doing anything, in this order):**
`docs/IMPLEMENTATION_PLAN.md` → `docs/DFD.md` → `docs/PROJECT_STRUCTURE.md` → `docs/DATASETS.md`.
These files are the source of truth. Follow them strictly.

### Standing rules
1. **LLM/Python boundary.** The LLM only does: requirement extraction, choosing item IDs from retrieved candidates, mapping lessons to adjustment proposals, distilling lessons, and writing prose. Everything else is Python: graph build, dependency closure, conflicts, all money math (`Decimal`), tiers, tax, margin, edit distance, metrics, validators, simulators. The LLM never produces a number that is used downstream.
2. **No deviations.** Do not substitute libraries, add frameworks, add phases, or propose alternative ideas unless I approve. If the spec is wrong or blocked, stop, write the issue and your proposal to `docs/decisions.md`, and ask.
3. **Phase protocol.** For each phase: (a) post a short plan listing the files and functions you will create; (b) implement; (c) run the tests and the phase's gate checks; (d) write `reports/phase_Px.md`; (e) continue only if every gate item passed.
4. **Evidence rule.** No gate item may be called "passed" without proof in `reports/phase_Px.md`: the exact command run, the raw terminal output (not a paraphrase), and the output file paths. If something was not run, write "NOT RUN". If a gate fails, say so plainly and fix it — do not weaken a test, threshold, or validator to get green.
5. **Results are not engineered.** Gate thresholds marked "target" are reported honestly. Never tune on the test split, never edit gold data to fit outputs, never hard-code answers. Report negative results as they are.
6. **Determinism.** Seeds from `config/settings.yaml`; temperature 0 for evaluation; all LLM calls go through `core/llm_client.py` with the disk cache. Provide `--n` flags on every eval script for small dev runs before full runs.
7. **Leakage.** Only `src/quotegraph/simulation/` and `scripts/eval_*` may read `data/**/sim/`. Keep `tests/test_no_leakage.py` green at all times.
8. **Quota economy.** I have 5-hour and weekly limits. Keep context small: do not re-read large files you already summarized, do not paste big outputs into chat (write them to `reports/`), and prefer one focused phase per session.
9. **Environment.** Windows 11, PowerShell, Python 3.11 venv, RTX 4050 6 GB VRAM, 24 GB RAM. Use `pathlib`, no bash-only scripts. Provider and model come from `.env` (`LLM_PROVIDER`, `LLM_MODEL`); never hard-code keys. Never print or commit secrets.
10. **Git.** One commit per phase after its gate passes, message `P<x>: <summary>`.

### Execution order
| Phase | Scope (details in the plan) | Stop? |
|---|---|---|
| P0 | Scaffolding, config, `llm_client` with cache and repair, `FakeLLM` | continue if G0 passes |
| P1 | Schemas, KG builder and validators, resolver, pricing engine, golden and property tests | continue if G1 passes |
| P2 | Synthetic benchmark for 3 domains, validators, sim files, stats report | **★ STOP** — I audit 20 requests per domain |
| P3 | Parser and extraction agent + E1 | continue if G3 passes |
| P4 | Retrieval stack + E2 ablation R0–R4 | continue if G4 passes |
| P5 | Pipeline with arms A0–A4, GraphRAG, writer, faithfulness check + E3/E4 | **★ STOP** — Core Gate G5 review |
| P6 | Episodes, edit ops, simulators, reflection, lessons, adjuster + E5 (L0–L3) | **★ STOP** — G6 review |
| P7–P9 | **Do not start** until I explicitly say so | — |

### Gate report format (`reports/phase_Px.md`)
```
# Phase Px report
## Gate checklist
| Item | Status (PASS/FAIL/NOT RUN) | Command | Evidence (file or pasted raw output) |
## Metrics produced (paths to JSON/MD)
## Deviations from spec (or "none")
## Open issues / known weaknesses
```
Keep the chat summary to ≤ 10 lines and point to the report.

### Start now
Read the four docs, then begin **P0**. Before writing code, reply with the P0 plan (files, functions, tests) in ≤ 15 lines.
