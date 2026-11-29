# Token & Neuron Budget Estimate (v1.3 — D-013, D-014, D-015)

- **Generator (Groq `openai/gpt-oss-120b`):** `200,000 TPD`
- **Evaluator (Cloudflare Workers AI):** `daily_neurons_cap=TBD (fill config/settings.yaml)`, `neurons_per_call=TBD (measure in pilot)`

## Generator Budget (Groq)
| Stage | Calls | Avg Prompt | Avg Completion | Total Tokens | Label | Days @ Groq 200K TPD |
|---|---:|---:|---:|---:|---|---:|
| P2 `it_agency` + `machinery` + `events` (294 renders, low reasoning) | 294 | 313 | 250 | 165,522 | mixed (prompt measured (`task-325`), completion estimated (low reasoning)) | 0.83 |

## Evaluator Budget (Cloudflare Workers AI, with D-014 Cuts)
| Experiment (MV Ladder) | Calls | Avg Prompt | Avg Completion | Total Tokens | Label | Projected Days (Cloudflare) |
|---|---:|---:|---:|---:|---|---:|
| D-015 Pilot (`it_agency` dev, n=10: extract + select) | 20 | 600 | 220 | 16,400 | estimated (estimated) | TBD (neurons) |
| E1 Extraction MV (3 domains x 60 test) | 180 | 550 | 220 | 138,600 | estimated (estimated) | TBD (neurons) |
| E2 Retrieval (R0-R4) | 0 | 0 | 0 | 0 | exact (no LLM) | 0.00 |
| E3 A0 MV (3 domains x 60 test, e2e) | 180 | 900 | 300 | 216,000 | estimated (estimated) | TBD (neurons) |
| E3 A1-A4 MV (gold mode: 0 LLM calls per D-014) | 0 | 0 | 0 | 0 | exact (D-014 (writer in E4 only)) | 0.00 |
| E3 A1-A4 MV (e2e mode: shared extract + 4 arms select) | 720 | 850 | 220 | 770,400 | estimated (estimated (D-014)) | TBD (neurons) |
| E4 Writer faithfulness MV (3 domains x 20) | 60 | 700 | 350 | 63,000 | estimated (estimated) | TBD (neurons) |
| E5 Learning L0 MV (0 LLM calls per D-014) | 0 | 0 | 0 | 0 | exact (D-014) | 0.00 |
| E5 Learning L2+L3 MV (2 orders x 3 domains, 1.5 calls/req) | 2,160 | 750 | 250 | 2,160,000 | estimated (estimated (D-014)) | TBD (neurons) |
| **TOTAL EVAL (MV)** | **3,320** | — | — | **3,364,400** | — | **TBD (fill neurons in settings.yaml)** |
