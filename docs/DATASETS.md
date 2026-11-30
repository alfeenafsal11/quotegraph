# QuoteGraph — Datasets and Sources

## 1. Overview

| Dataset | Role | Labels | Size | Phase |
|---|---|---|---|---|
| **QuoteGraph-Bench** (synthetic, 3 domains) | **Primary** for every experiment | Exact gold (needs, items, closure, quote) | ~100 items + 150 requests per domain | P2 |
| Micro-domain (4th) | E7 domain-agnostic onboarding test | Exact gold | ~30 items, ~30 requests | P9 |
| Enron emails (CMU) | Noise source for robustness; **no gold labels** | none | ~420–440 MB archive, sample 100–200 | P3 |
| Public RFP PDFs | Parser stress test; **no gold labels** | none | 5–10 PDFs | P3 |
| CaSiNo / Deal or No Deal | Stretch: objection phrasing only | dialogue annotations | 1,030 dialogues (CaSiNo) | P8 |
| Models (not data) | Embedder, reranker | — | ~0.1 GB, ~1 GB | P4 |

The real-world corpora are not substitutes for a labelled benchmark; they test robustness. All headline numbers come from the synthetic benchmark, where ground truth is exact because Python computes it from the same spec that generated the text.

---

## 2. QuoteGraph-Bench (synthetic)

### 2.1 Domains
| Domain folder | Flavour | Example categories | Currency |
|---|---|---|---|
| `it_agency` | Custom software agency | Discovery, Frontend, Backend, Integrations, Hosting, Licenses, Support plans, QA, Training | USD |
| `machinery` | Industrial machinery supplier | Machines, Tooling, Spare parts, Installation, Safety certification, Maintenance contracts, Logistics | USD |
| `events` | Commercial event production | Venue, AV equipment, Staging, Catering, Staffing, Permits, Insurance, Décor, Transport | USD |

Currency is a config field; switch to INR per domain if preferred. Money is `Decimal` everywhere.

### 2.2 Generation recipe (who generates what)
| Artifact | LLM | Python |
|---|---|---|
| Item names, descriptions, aliases (incl. near-duplicate variants as hard negatives) | ✔ per category batch | validates schema and uniqueness |
| Prices, costs, tiers, relations (REQUIRES/EXCLUDES/BUNDLES_WITH), quantity rules | — | ✔ seeded structure targets |
| Clause text (payment, warranty, delivery, cancellation) | ✔ written *from structured values* | ✔ holds the values |
| Client request text (5 styles) | ✔ | ✔ samples the gold selection; checks verbatim mentions |
| Gold closure, gold quote | — | ✔ P1 resolver + pricer |
| Hidden policies, buyer profiles | — | ✔ from templates |

All LLM outputs are cached; commit the generated data files so the benchmark is frozen regardless of provider changes.

### 2.3 Files per domain and schemas

`catalog.json`
```json
{"id": "IT-BE-014", "name": "REST API development, standard", "description": "...",
 "category": "Backend", "unit": "sprint", "unit_price": "4200.00", "unit_cost": "2900.00",
 "min_qty": 1, "max_qty": 12, "tags": ["api", "backend"], "aliases": ["web service build"],
 "tax_class": "services"}
```
`relations.json`
```json
{"type": "REQUIRES", "src": "IT-BE-014", "dst": "IT-HO-003", "qty_rule": "ratio", "qty": 4, "aggregate": "max"}
{"type": "EXCLUDES", "src": "IT-HO-003", "dst": "IT-HO-009"}
{"type": "BUNDLES_WITH", "src": "IT-FE-002", "dst": "IT-QA-001", "bundle_discount_pct": "8.0"}
```
`rules.json` — tier brackets, order-level discount rules, `max_order_discount_pct`, rush threshold and surcharge %, tax rates by class, `margin_floor`.

`requests.jsonl`
```json
{"id": "IT-R-0042", "split": "dev", "style": "noisy_thread", "text": "...", "pdf": null,
 "context": {"segment": "startup", "deadline_days": 21, "budget": null},
 "gold": {"items": [{"item_id": "IT-BE-014", "qty": 8, "mention": "an API for our mobile app"}],
          "closure": [{"item_id": "IT-HO-003", "qty": 2, "added_because": ["IT-BE-014"]}],
          "depth": 2, "has_exclusion_trap": false, "quote": {"total": "..."}}}
```

### 2.4 Structural targets (per domain)
| Property | Target |
|---|---|
| Items | ~100 (≥ 8 near-duplicate groups as hard negatives) |
| REQUIRES edges | ~40, acyclic, max depth 3, mix of `fixed`/`per_unit`/`ratio` |
| EXCLUDES pairs | 12–15 |
| Bundles | 8–10 |
| Tiered items | ~40% |
| Clauses | 10–15 |
| Requests | 150 = **60 stream-train / 30 dev / 60 test**; rendered text for dev, test and 8 few-shot train rows (≈ 98 per domain) |
| Request depth | ≥ 30% need closure depth ≥ 2 |
| Bundle/tier boundary | ≥ 15% |
| Exclusion traps | ≥ 10% |
| Styles | clean email, casual/typo email, noisy forwarded thread, bullet list, PDF with table (≈ 20% each; PDFs rendered with ReportLab) |

### 2.5 Split usage
| Split | Used for |
|---|---|
| stream-train (60) | Sequential stream for the learning loop (E5, **gold-needs mode: no request text is read**); 8 rows per domain are rendered as few-shot examples for extraction, the other 52 keep gold and context with `text = null` (D-005) |
| dev (30) | Prompt and hyperparameter tuning only |
| test (60) | Final reported numbers; never used for tuning; frozen memory evaluation in E5 |

### 2.6 Quality gates (checked by `tests/test_data_validators.py` and by a human)
Graph validators pass; every gold `mention` is a verbatim substring of the request text; gold quotes recomputed from scratch match stored values; no duplicate item IDs/names; request styles balanced; **human spot-check of 20 requests per domain** at gate G2.

### 2.7 Simulator ground truth (`sim/`)
`hidden_policies.yaml`: 6–8 conditional rules per domain, e.g. "if segment = enterprise and total > bucket-high → add Support plan", "if deadline bucket = tight → apply rush surcharge", "cap discount at 5% for segment = startup".
`buyer_profiles.yaml`: per-segment reservation price ratio, scope weight, deadline weight.
These files are generated from templates by script and **must never be read by runtime code**.

---

## 3. External Datasets

### 3.1 Enron Email Corpus — noise source
- **Source:** CMU, William W. Cohen — https://www.cs.cmu.edu/~enron/
- **Direct archive (May 7, 2015 version):** `https://www.cs.cmu.edu/~./enron/enron_mail_20150507.tgz` (~420–440 MB)
- **Notes from the dataset page:** no attachments; some messages were redacted at employees' request. It is a corporate energy-trading mailbox, so real quote requests are rare.
- **Use in this project:**
  1. Filter to messages containing keywords like `quote`, `quotation`, `price`, `order`, `purchase`, `proposal`, `estimate`, `vendor`.
  2. Sample 100–200; extract **boilerplate only** (signatures, disclaimers, reply/forward headers, quoted-reply structure).
  3. `make_noisy_set.py` wraps synthetic requests in that boilerplate → **gold labels stay exact**.
  4. Optional: hand-label ~30 real emails as "is a quote request?" for a qualitative robustness check.
- **Ethics:** it contains real people's names. Keep raw data local (gitignored); do not publish raw samples; anonymize any example shown in the paper.
- **Citation:** Klimt and Yang (2004), "The Enron Corpus: A New Dataset for Email Classification Research."

### 3.2 Public RFP PDFs — parser stress test
| Source | What | Note |
|---|---|---|
| Hugging Face `yuliano/RFC` (dataset repo) | 8 RFP PDFs including software-development and services RFPs | https://huggingface.co/datasets/yuliano/RFC — no license stated; local testing only |
| Hugging Face `Legola/RFP_Categorization` | Text dataset of RFPs in 10 categories (services, supply, construction, IT, …) | https://huggingface.co/datasets/Legola/RFP_Categorization — source of realistic RFP phrasing |
| Indian central e-procurement portal | Real tender PDFs (large, multi-page tables) | https://eprocure.gov.in/eprocure/app — pick 2–3 relevant tenders manually; respect portal terms |

Use 5–10 PDFs to test table and multi-page parsing (Docling vs PyMuPDF). No gold labels: report qualitative failures and parse-quality notes only. Do not redistribute the PDFs.

### 3.3 CaSiNo — stretch (P8 only)
- **GitHub:** https://github.com/kushalchawla/CaSiNo · **Hugging Face:** `casino` · **ConvoKit:** `download("casino-corpus")`
- 1,030 campsite negotiation dialogues (food/water/firewood packages), ACL/NAACL 2021.
- **Mismatch:** it negotiates item splits, not prices or scope, so it cannot evaluate quotation concessions. Use only to mine objection and persuasion phrasing for the objection-classifier test set.

### 3.4 Deal or No Deal — stretch (P8 only)
- Facebook AI Research, "Deal or No Deal? End-to-End Learning for Negotiation Dialogues" (Lewis et al., 2017); repository `facebookresearch/end-to-end-negotiation` on GitHub. **Verify the link when fetching** (not re-checked here).
- Same mismatch as CaSiNo; optional phrasing source.

---

## 4. Models to Download (via Hugging Face; automatic on first use)
| Model | Role | Approx. size |
|---|---|---|
| `BAAI/bge-small-en-v1.5` | Default embedder (use the query instruction prefix) | ~0.13 GB |
| `sentence-transformers/all-MiniLM-L6-v2` | Embedding ablation baseline | ~0.09 GB |
| `BAAI/bge-base-en-v1.5` | Embedding ablation, larger | ~0.44 GB |
| `BAAI/bge-reranker-base` | Cross-encoder reranker | ~1.1 GB |
| `cross-encoder/ms-marco-MiniLM-L-6-v2` | Light reranker fallback | ~0.09 GB |

---

## 5. Fetch Commands (Windows 11 / PowerShell)

```powershell
# Enron (large; run once)
New-Item -ItemType Directory -Force data\external\enron | Out-Null
curl.exe -L -o data\external\enron\enron_mail_20150507.tgz https://www.cs.cmu.edu/~./enron/enron_mail_20150507.tgz
tar -xzf data\external\enron\enron_mail_20150507.tgz -C data\external\enron

# RFP PDFs from Hugging Face
pip install -U huggingface_hub
huggingface-cli download yuliano/RFC --repo-type dataset --local-dir data\external\rfp_pdfs
# (newer CLI versions use:  hf download yuliano/RFC --repo-type dataset --local-dir data\external\rfp_pdfs)

# CaSiNo (stretch)
git clone https://github.com/kushalchawla/CaSiNo data\external\casino
```

`scripts/fetch_external.py` should wrap these steps, skip anything already present, and print a manifest (path, size, checksum) to `reports/external_manifest.md`.

---

## 6. Folder and Git Policy
| Path | Committed? |
|---|---|
| `data/synthetic/**` (except nothing) | ✔ commit — the frozen benchmark |
| `data/external/**` | ✘ gitignored |
| `data/stores/**` (Chroma, SQLite, LLM cache) | ✘ gitignored; archive the cache zip with the final results |
| `reports/**` | ✔ commit |

## 7. Readiness Checklist
- [ ] Domain YAMLs written and reviewed
- [ ] Catalogs generated, validators green, structure targets met
- [ ] Requests generated for dev, test and 8 few-shot train rows (D-005), mentions verbatim, splits fixed, PDFs rendered
- [ ] `MANIFEST.json` records generator provider, model, reasoning effort and settings per domain; data hash frozen before experiments
- [ ] `sim/` files generated and excluded from runtime access (leakage test green)
- [ ] 20 requests per domain spot-checked by a human
- [ ] Enron boilerplate sample extracted (optional but recommended)
- [ ] 5–10 RFP PDFs downloaded for the parser test
- [ ] Models cached locally
