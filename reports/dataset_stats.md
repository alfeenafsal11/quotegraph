# QuoteGraph-Bench Dataset Statistics

- **Provider / Model:** `gemini` / `gemini-2.5-flash`
- **Seed:** `42`
- **Config Hash:** `1ee66348b26b891e...`

| Domain | Items | REQUIRES | EXCLUDES pairs | Bundles | Tiered | Clauses | Requests (train/dev/test) | Depth ≥ 2 | Bundle/Tier | Excl Traps |
|---|---:|---:|---:|---:|---:|---:|---|---:|---:|---:|
| `it_agency` | 100 | 40 | 14 | 9 | 40 | 12 | 150 (60/30/60) | 79 (52.7%) | 59 (39.3%) | 23 (15.3%) |
| `machinery` | 100 | 40 | 14 | 9 | 40 | 12 | 150 (60/30/60) | 88 (58.7%) | 73 (48.7%) | 24 (16.0%) |
| `events` | 100 | 40 | 14 | 9 | 40 | 12 | 150 (60/30/60) | 90 (60.0%) | 76 (50.7%) | 25 (16.7%) |

## Style Distribution

- **`it_agency`:** rendered=98/150 | styles={'clean_email': 30, 'casual_email': 30, 'noisy_thread': 30, 'bullet_list': 30, 'pdf_table': 30}
- **`machinery`:** rendered=98/150 | styles={'clean_email': 30, 'casual_email': 30, 'noisy_thread': 30, 'bullet_list': 30, 'pdf_table': 30}
- **`events`:** rendered=98/150 | styles={'clean_email': 30, 'casual_email': 30, 'noisy_thread': 30, 'bullet_list': 30, 'pdf_table': 30}

## Cross-Domain Overlap (D-012)

- `events` vs `it_agency`: item_name_overlap=0, request_text_overlap=0
- `events` vs `machinery`: item_name_overlap=0, request_text_overlap=0
- `it_agency` vs `machinery`: item_name_overlap=0, request_text_overlap=0
