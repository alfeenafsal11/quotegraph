# Token & Call Budget Estimate

- **Current disk cache entries:** `136`
- **Groq `openai/gpt-oss-120b` caps:** `200,000 TPD`, `1,000 RPD`, `8,000 TPM`

| Stage | Calls | Avg Prompt | Avg Completion | Total Tokens | Source | Days @ 200k TPD |
|---|---:|---:|---:|---:|---|---:|
| P2 remaining (`it_agency` unrestricted) | 44 | 313 | 591 | 39,776 | measured | 0.20 |
| P2 remaining (`machinery` + `events`, low reasoning) | 300 | 313 | 250 | 168,900 | estimated (low reasoning) | 0.84 |
| E1 Extraction (3 domains x 90 dev+test) | 270 | 550 | 220 | 207,900 | estimated | 1.04 |
| E3 A0 (3 domains x 90, e2e) | 180 | 900 | 300 | 216,000 | estimated | 1.08 |
| E3 A1-A4 (gold mode, 4 arms x 270 x 2 calls) | 2,160 | 850 | 280 | 2,440,800 | estimated | 12.20 |
| E3 A1-A4 (e2e mode, 4 arms x 270 x 2 calls) | 2,160 | 950 | 300 | 2,700,000 | estimated | 13.50 |
| E4 Writer + faithfulness (included in E3; +20% retry) | 108 | 700 | 350 | 113,400 | estimated | 0.57 |
| E5 Learning L0-L3 (3 orders x 3 domains x 120, gold-needs) | 4,320 | 750 | 250 | 4,320,000 | estimated | 21.60 |
| **TOTAL** | **9,542** | — | — | **10,206,776** | — | **51.03** |

## Notes
- Measured baselines: P2 catalog batch (`53` calls: `11,751` prompt, `32,280` completion); P2 request render (`5` calls: `1,565` prompt, `2,956` completion; single-call breakdown: `162` prompt, `357` completion = `272` reasoning + `85` visible).
- Using `--n 30` dev subsets first and `reasoning_effort='low'` reduces E1/E3/E5 consumption substantially.
