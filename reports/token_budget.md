# Token & Call Budget Estimate (v1.1 Reduced Scope — D-005 & MV Ladder)

- **Current disk cache entries:** `141`
- **Configured daily caps (`config/settings.yaml` `providers:`):** Groq `200,000 TPD`, Cerebras `1,000,000 TPD`, Mistral `500,000 TPD`

| Stage (MV Ladder) | Calls | Avg Prompt | Avg Completion | Total Tokens | Label | Source / Basis | Days @ Groq 200K | Days @ Mistral |
|---|---:|---:|---:|---:|---|---|---:|---:|
| P2 `it_agency` remaining (D-005: 98 total) | 0 | 313 | 591 | 0 | measured | measured (`task-325` 5-call avg) | 0.00 | 0.00 |
| P2 `machinery` + `events` (D-005: 196 total, low reasoning) | 196 | 313 | 250 | 110,348 | mixed | prompt measured (`task-325`), completion estimated (low reasoning) | 0.55 | 0.22 |
| E1 Extraction MV (3 domains x 60 test) | 180 | 550 | 220 | 138,600 | estimated | estimated (prompt/schema size) | 0.69 | 0.28 |
| E2 Retrieval (R0-R4) | 0 | 0 | 0 | 0 | exact | no LLM | 0.00 | 0.00 |
| E3 A0 MV (3 domains x 60 test, e2e) | 120 | 900 | 300 | 144,000 | estimated | estimated (whole-request + writer) | 0.72 | 0.29 |
| E3 A1-A4 MV (gold mode, 4 arms x 180 x 2 calls) | 1,440 | 850 | 280 | 1,627,200 | estimated | estimated (selector + writer) | 8.14 | 3.25 |
| E3 A1-A4 MV (e2e mode, 4 arms x 180 x 2 calls) | 1,440 | 950 | 300 | 1,800,000 | estimated | estimated (selector + writer) | 9.00 | 3.60 |
| E4 Writer faithfulness MV (3 domains x 20) | 60 | 700 | 350 | 63,000 | estimated | estimated (writer + retry) | 0.32 | 0.13 |
| E5 Learning L0-L3 MV (2 orders x 3 domains x 120, gold-needs) | 2,880 | 750 | 250 | 2,880,000 | estimated | estimated (adjust + reflect) | 14.40 | 5.76 |
| **TOTAL (MV)** | **6,316** | — | — | **6,763,148** | — | — | **33.82** | **13.53** |

## Measured Counter Sources
- **`task-325` (`generate_requests --domain it_agency --n 5`):** `live_calls=10` (5 `json_schema` 400s + 5 `json_object` 200s), `prompt_tokens=1,565` (313/req), `completion_tokens=2,956` (591/req).
- **`task-349` (`generate_catalogs --domain all`):** `live_calls=53`, `prompt_tokens=11,751`, `completion_tokens=32,280`.
- **`measure_reasoning.py` (1 live `machinery` render call):** `prompt=162`, `completion=357` (`reasoning_tokens=272`, `visible=85`).
- **15% token reserve:** keep ≥ 15% headroom for post-P10 re-runs if needed.
