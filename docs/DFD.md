# QuoteGraph — Data Flow Diagrams

Mermaid diagrams (render in VS Code with a Mermaid preview extension, GitHub, or Antigravity's markdown preview).
**Legend:** rectangle = external entity · rounded/circle = process · cylinder = data store · diamond = decision · dashed = stretch (P8) · 🐍 = pure Python · 🤖 = LLM involved.

---

## Level 0 — Context Diagram

```mermaid
flowchart LR
    CL["Client"]
    BU["Business User - HITL"]
    LLM["LLM Provider API"]
    SYS(("0 QuoteGraph<br/>Quotation Agent"))

    CL -->|"Request: email, PDF, text"| SYS
    SYS -->|"Approved proposal PDF, quote email, follow-ups"| CL
    BU -->|"Domain spec: catalog, rules, clauses"| SYS
    SYS -->|"Draft quote, evidence, conflicts, questions"| BU
    BU -->|"Edits, approval, deal outcome"| SYS
    SYS <-->|"Prompts and structured JSON"| LLM
```

---

## Level 1 — Main Processes and Data Stores

```mermaid
flowchart TB
    CL["Client"]
    BU["Business User - HITL"]

    D1[("D1 Domain Spec<br/>YAML and JSON")]
    D2[("D2 Knowledge Graph<br/>NetworkX")]
    D3[("D3 Item and Clause Index<br/>Chroma plus BM25")]
    D4[("D4 Episode Store<br/>SQLite")]
    D5[("D5 Lesson Store<br/>Chroma")]
    D6[("D6 Quote and Proposal Store")]
    D7[("D7 LLM Cache")]

    P1(["1 Domain Onboarding 🐍"])
    P2(["2 Ingest and Parse 🐍"])
    P3(["3 Extract Needs 🤖"])
    P4(["4 Retrieve and Rerank 🐍"])
    P5(["5 Select Items 🤖"])
    P6(["6 Graph Expand, Closure, Conflicts 🐍"])
    P7(["7 Lesson Retrieval and Adjustment 🤖 then 🐍 validate"])
    P8(["8 Price and Margin Check 🐍"])
    P9(["9 Write Proposal and Faithfulness Check 🤖 then 🐍"])
    P10(["10 HITL Review and Approval"])
    P11(["11 Outcome Logging and Reflection 🤖 then 🐍"])
    P12(["12 Follow-up Generator 🤖"])

    BU -->|"catalog, rules, clauses"| D1
    D1 --> P1
    P1 -->|"compiled graph"| D2
    P1 -->|"item and clause documents"| D3

    CL -->|"raw request"| P2
    P2 -->|"normalized markdown and tables"| P3
    P3 -->|"Needs JSON and ambiguity flags"| P4
    D3 -->|"candidate documents"| P4
    P4 -->|"top-5 candidates per need"| P5
    P5 -->|"selection: item_id to qty, UNMATCHED list"| P6
    D2 -->|"relations, 2-hop subgraph"| P6
    P6 -->|"resolution, conflicts, graph context text"| P7
    D5 -->|"active lessons"| P7
    P7 -->|"validated adjustments applied"| P8
    D1 -->|"prices, tiers, tax, floor"| P8
    P8 -->|"Quote JSON with trace"| P9
    D3 -->|"relevant clauses"| P9
    P9 -->|"draft proposal and email, status"| P10
    P10 --> D6
    P10 -->|"draft, evidence, conflicts"| BU
    BU -->|"edits and approval"| P10
    P10 -->|"approved quote"| P11
    P10 -->|"proposal PDF and email"| CL

    CL -->|"reply or silence"| P12
    P12 -->|"follow-up draft"| P10
    BU -->|"outcome: Won, Lost_Price, Lost_Scope, Ghosted"| P11
    P11 -->|"episode with edit ops"| D4
    D4 -->|"recent episodes"| P11
    P11 -->|"new or updated lessons"| D5

    D7 -.->|"cached responses"| P3
    D7 -.-> P5
    D7 -.-> P7
    D7 -.-> P9
    D7 -.-> P11
```

---

## Level 2A — Quote Generation Pipeline (P2 to P10 detail)

```mermaid
flowchart TD
    A["Raw request: txt, eml, pdf"] --> B["Parse to markdown and tables 🐍"]
    B --> C["Extract Needs JSON 🤖<br/>Pydantic validate, repair up to 2x"]
    C --> D{"Ambiguous or missing qty?"}
    D -->|"yes"| Q["Clarifying questions to HITL"]
    D -->|"no"| E["Per-need query decomposition 🐍"]
    Q --> E
    E --> F["Dense top-20 and BM25 top-20"]
    F --> G["RRF fusion, top-15"]
    G --> H["Cross-encoder rerank, top-5"]
    H --> I["Selector 🤖<br/>choose item_id from candidates or UNMATCHED"]
    I --> J{"Any UNMATCHED?"}
    J -->|"yes"| Q2["Flag for HITL, exclude from pricing"]
    J -->|"no"| K["Transitive REQUIRES closure 🐍"]
    Q2 --> K
    K --> L["Detect EXCLUDES conflicts and qty bound violations 🐍"]
    L --> M{"Conflict?"}
    M -->|"yes"| N["status = needs_review<br/>show resolution options"]
    M -->|"no"| O["2-hop subgraph to context text 🐍"]
    N --> O
    O --> P["Retrieve clauses"]
    P --> R["Retrieve active lessons, adjust 🤖<br/>validate and re-resolve 🐍"]
    R --> S["Pricing engine, Decimal 🐍"]
    S --> T{"Margin below floor?"}
    T -->|"yes"| U["Flag below_floor to HITL"]
    T -->|"no"| V["Writer 🤖<br/>proposal and email from Quote JSON"]
    U --> V
    V --> W{"Faithfulness check 🐍<br/>all numbers in Quote JSON?"}
    W -->|"fail, retries left"| V
    W -->|"fail, no retries"| X["Flag text for HITL"]
    W -->|"pass"| Y["Quote package to HITL"]
    X --> Y
```

---

## Level 2B — Learning Loop (P10 to P11 to P7)

```mermaid
flowchart TD
    A["Draft quote from pipeline"] --> B["HITL edits or Simulated Human 🐍"]
    B --> C["Approved quote"]
    A --> D["Compute edit ops 🐍<br/>ADD, REMOVE, SET_QTY, SET_DISCOUNT, SET_TERM, SET_SURCHARGE"]
    C --> D
    D --> E["Context tags 🐍<br/>segment, size, deadline, categories"]
    E --> F["Episode saved to SQLite"]
    G["Deal outcome<br/>real or Simulated Buyer 🐍"] --> F
    F --> H["Reflection Agent 🤖<br/>0 to 2 Lessons"]
    H --> I{"Lesson validator 🐍<br/>no IDs or names, valid action type?"}
    I -->|"reject"| Z["Discard and log"]
    I -->|"accept"| J{"Similar lesson exists?<br/>sim 0.9 or more, same action"}
    J -->|"yes"| K["Merge: evidence_count + 1"]
    J -->|"no"| L["Insert as candidate"]
    K --> M{"evidence_count 2 or more?"}
    L --> M
    M -->|"yes"| N["Promote to active"]
    M -->|"no"| O["Stay candidate, not retrievable"]
    N --> P[("Lesson Store")]
    P --> Q["Next request: retrieve top-3<br/>score = similarity x utility"]
    Q --> R["Adjuster 🤖 to AdjustmentProposals"]
    R --> S{"Python validators 🐍<br/>catalog member, margin floor, stacking cap"}
    S -->|"blocked"| T["Log unsafe-adjustment"]
    S -->|"ok"| U["Re-resolve and re-price"]
    U --> A
    F --> V["Utility update 🐍<br/>success if targeted dimension not edited"]
    V --> P
```

---

## Level 2C — Offline Data and Evaluation Flow

```mermaid
flowchart LR
    S1["Domain YAMLs"] --> S2["generate_catalogs 🤖 names and text, 🐍 structure and prices"]
    S2 --> S3["Validate graph 🐍"]
    S3 --> S4["generate_requests 🤖 renders text, 🐍 gold quote"]
    S4 --> S5[("Benchmark: catalog, relations, requests, gold")]
    S3 --> S6["Template-based sim files 🐍<br/>hidden policies, buyer profiles"]
    S6 --> S7[("sim folder, never read by runtime")]
    S5 --> E1["E1 Extraction"]
    S5 --> E2["E2 Retrieval R0 to R4"]
    S5 --> E3["E3 Pipeline A0 to A4"]
    S5 --> E5["E5 Learning L0 to L3"]
    S7 --> E5
    X1["Enron boilerplate"] -.-> S4
    X2["RFP PDFs"] -.-> E1
    E1 --> R["reports: JSON results"]
    E2 --> R
    E3 --> R
    E5 --> R
    R --> T["make_tables 🐍: Markdown and LaTeX tables, figures"]
```

---

## Stretch (P8) — Negotiation Branch

```mermaid
flowchart TD
    A["Client counter-offer"] -.-> B["Classify objection 🤖<br/>price, scope, timeline, terms"]
    B -.-> C["Select lever and numbers 🐍<br/>from owner-set concession ladder"]
    C -.-> D{"Margin at or above floor? 🐍"}
    D -.->|"no"| E["Reject lever, try next or escalate to HITL"]
    D -.->|"yes"| F["Draft counter-proposal 🤖<br/>faithfulness check 🐍"]
    F -.-> G["HITL approval, then send"]
    E -.-> C
```

---

## Data Dictionary (key flows)

| Flow | Producer → Consumer | Content |
|---|---|---|
| Needs JSON | P3 → P4 | `items[{mention, qty, unit, attributes}]`, `deadline_days`, `budget`, `segment_guess`, `special_terms`, `ambiguity_flags`, `clarifying_questions` |
| Candidates | P4 → P5 | per need: top-5 `{item_id, text, bm25, dense, rrf, rerank}` |
| Selection | P5 → P6 | `{item_id: qty}` plus `unmatched[]` |
| Resolution | P6 → P7/P8 | `final_items`, `added_because` provenance paths, `conflicts[]`, `violations[]`, `status` |
| Graph context | P6 → P7/P9 | deterministic text of the 2-hop subgraph (bundles, tiers, clauses, upsell candidates) |
| Quote JSON | P8 → P9/P10 | lines with per-step `trace`, subtotal, discounts, surcharge, tax, total, margin, `below_floor` |
| Episode | P11 → D4 | request, needs, tags, draft, approved, `edit_ops`, outcome, lessons applied |
| Lesson | P11 → D5 | `condition_tags`, `AdjustmentProposal` action, rationale, status, evidence, trials, successes |

## Process Ownership Summary

| Process | Python | LLM |
|---|---|---|
| 1, 2, 4, 6, 8 | ✔ all logic | — |
| 3 Extract | validation, repair loop | extraction |
| 5 Select | candidate constraint, ID check | choice among candidates |
| 7 Lessons | retrieval, validation, application | mapping lessons to adjustments |
| 9 Writer | faithfulness check | wording |
| 11 Reflection | tags, edit ops, lifecycle, utility | lesson distillation |
