# Audit Sample — `it_agency` (5 requests)

- **Styles:** clean_email=1, casual_email=1, noisy_thread=1, bullet_list=1, pdf_table=1
- **Depth >= 2:** 3
- **Exclusion traps:** 1
- **Bundle/tier boundary:** 3
- **PDF-derived:** 1

## 1. `IT-R-0002` (`stream_train` | `noisy_thread`)

- **Context:** `{"segment": "smb", "deadline_days": 5, "early_sign": false, "loyalty": false, "currency": "USD"}`
- **PDF:** `null`
- **Depth:** `3` | **Exclusion trap:** `False`

**Request text:**
```text
--- Forwarded message ---
From: Jane Doe <jane@acme.com>
Sent: Monday, Oct 21, 2026 9:15 AM
To: sales@techsolutions.com
Subject: Request for Quote

Hi Team,

We are looking to get a quote for the following items for our upcoming sprint cycle:
- 2 sprints of Scalable Logging Service
- 1 sprint of Performance Sprint Optimization

Please provide pricing and timeline. We need the quote within 5 business days.

Thanks,
Jane Doe
IT Manager, Acme Corp
Phone: +1 555-1234
--- End of forwarded message ---
```

**Gold items (with verbatim mentions):**
- `IT-BE-014` x 2 — mention: `Scalable Logging Service`
- `IT-FE-006` x 1 — mention: `Performance Sprint Optimization`

**Closure (`added_because`):**
- `IT-HO-001` x 1 — via `[['IT-FE-006', 'IT-HO-001']]`
- `IT-LI-006` x 1 — via `[['IT-FE-006', 'IT-HO-001', 'IT-QA-001', 'IT-LI-006']]`
- `IT-QA-001` x 1 — via `[['IT-FE-006', 'IT-HO-001', 'IT-QA-001']]`

**Gold quote total:** `USD 17160.60` (subtotal `14171.43`, disc `0.00`, sur `1417.14`, tax `1572.03`, status `needs_review`)

---

## 2. `IT-R-0001` (`stream_train` | `bullet_list`)

- **Context:** `{"segment": "smb", "deadline_days": 5, "early_sign": true, "loyalty": false, "currency": "USD"}`
- **PDF:** `null`
- **Depth:** `3` | **Exclusion trap:** `False`

**Request text:**
```text
Hello,

We would like to request the following services for our upcoming project:

- 3 sprints of Legacy System Refactor Sprint
- 4 sprints of Interactive Sprint Prototypes

Please provide a quotation by the deadline of 5 days.
```

**Gold items (with verbatim mentions):**
- `IT-BE-010` x 3 — mention: `Legacy System Refactor Sprint`
- `IT-FE-004` x 4 — mention: `Interactive Sprint Prototypes`

**Closure (`added_because`):**
- `IT-HO-003` x 4 — via `[['IT-FE-004', 'IT-HO-003']]`
- `IT-LI-001` x 4 — via `[['IT-FE-004', 'IT-HO-003', 'IT-LI-001']]`
- `IT-QA-005` x 1 — via `[['IT-FE-004', 'IT-HO-003', 'IT-LI-001', 'IT-QA-005']]`

**Gold quote total:** `USD 33074.51` (subtotal `29672.56`, disc `2373.80`, sur `2729.88`, tax `3045.87`, status `needs_review`)

---

## 3. `IT-R-0004` (`stream_train` | `casual_email`)

- **Context:** `{"segment": "smb", "deadline_days": 10, "early_sign": false, "loyalty": true, "currency": "USD"}`
- **PDF:** `null`
- **Depth:** `3` | **Exclusion trap:** `False`

**Request text:**
```text
Hi there,

We're looking to kick off a couple of sprints for our upcoming project. Specifically, we need two sprints of the Security Auditing Suite and two workshops for the Stakeholder Interview Sprint. Could you send over a quote? Our deadline is in about 10 days.

Thanks,
[Name]
```

**Gold items (with verbatim mentions):**
- `IT-BE-013` x 2 — mention: `Security Auditing Suite`
- `IT-DS-003` x 2 — mention: `Stakeholder Interview Sprint`

**Closure (`added_because`):**
- `IT-BE-006` x 1 — via `[['IT-DS-003', 'IT-TR-002', 'IT-FE-009', 'IT-BE-006']]`
- `IT-FE-009` x 1 — via `[['IT-DS-003', 'IT-TR-002', 'IT-FE-009']]`
- `IT-SP-004` x 2 — via `[['IT-DS-003', 'IT-TR-002', 'IT-SP-004']]`
- `IT-TR-002` x 1 — via `[['IT-DS-003', 'IT-TR-002']]`

**Gold quote total:** `USD 23715.95` (subtotal `22694.68`, disc `1134.73`, sur `0.00`, tax `2156.00`, status `needs_review`)

---

## 4. `IT-R-0005` (`stream_train` | `pdf_table`)

- **Context:** `{"segment": "smb", "deadline_days": 30, "early_sign": true, "loyalty": false, "currency": "USD"}`
- **PDF:** `pdf/IT-R-0005.pdf`
- **Depth:** `1` | **Exclusion trap:** `True`

**Request text:**
```text
Dear Sir/Madam,

We are pleased to submit this Request for Quotation (RFQ) for the provision of the following services and licenses, as detailed in the attached line‑item specification table. Please provide your best pricing and delivery terms for the items listed below, with a response deadline of 30 days.

- Load Balancer Suite (6 month)
- CodeBase License (10 seat)

We look forward to your prompt and competitive quotation.

Sincerely,
[Client Name]
[SMB Client]
```

**Gold items (with verbatim mentions):**
- `IT-HO-011` x 6 — mention: `Load Balancer Suite (6 month)`
- `IT-LI-001` x 10 — mention: `CodeBase License (10 seat)`

**Closure (`added_because`):**
- `IT-QA-005` x 1 — via `[['IT-LI-001', 'IT-QA-005']]`

**Gold quote total:** `USD 13311.57` (subtotal `13023.41`, disc `1041.87`, sur `0.00`, tax `1330.03`, status `needs_review`)

---

## 5. `IT-R-0003` (`stream_train` | `clean_email`)

- **Context:** `{"segment": "startup", "deadline_days": 14, "early_sign": false, "loyalty": false, "currency": "USD"}`
- **PDF:** `null`
- **Depth:** `1` | **Exclusion trap:** `False`

**Request text:**
```text
Dear Sir/Madam,

We are a fast‑growing startup seeking to integrate additional connectors into our platform. Could you please provide a quotation for the following items?

- EcomLink (quantity: 4 connectors)
- ChatOps Bridge (quantity: 1 connector)

We would appreciate receiving the quote within 14 days. Thank you for your assistance.

Best regards,
[Your Name]
[Startup Name]
```

**Gold items (with verbatim mentions):**
- `IT-IN-005` x 4 — mention: `EcomLink`
- `IT-IN-012` x 1 — mention: `ChatOps Bridge`

**Closure (`added_because`):**
- `IT-HO-006` x 2 — via `[['IT-IN-005', 'IT-HO-006']]`
- `IT-SP-006` x 4 — via `[['IT-IN-005', 'IT-SP-006']]`

**Gold quote total:** `USD 18555.54` (subtotal `16831.75`, disc `0.00`, sur `0.00`, tax `1723.79`, status `ready`)

---
