# External Blockers & Deferred Run-Stage Items

- **P2 (`generate_requests.py`):** Full `requests.jsonl` generation for `it_agency` (~26 remaining renders under D-005), `machinery` (98 renders), and `events` (98 renders) is deferred to the user's terminals per v1.1 §0.2 due to Groq's 200,000 TPD cap. Until run, `tests/test_data_validators.py` and E2 evaluation on the 3-domain benchmark cannot be executed in full.
- **P0/P2 (Gemini live):** Dropped for bulk generation (`D-004`) due to free-tier 20-request quota, 18–77s latency, and 503s.
