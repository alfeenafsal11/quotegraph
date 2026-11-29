"""Estimate LLM call counts and token/neuron budget under v1.3 (D-013, D-014, D-015)."""

from __future__ import annotations

import sys
from pathlib import Path

_SRC = Path(__file__).resolve().parents[1] / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from quotegraph.core.config import load_settings


def main() -> int:
    settings = load_settings(env_path=None)
    groq_cfg = settings.providers.get("groq")
    cf_cfg = settings.providers.get("cloudflare")
    groq_tpd = (groq_cfg.tpd_cap if groq_cfg and groq_cfg.tpd_cap else 200_000)

    # Generator (Groq gpt-oss-120b, uniform low reasoning per D-013, 98 renders/domain per D-005 = 294)
    gen_rows = [
        ("P2 `it_agency` + `machinery` + `events` (294 renders, low reasoning)", 294, 313, 250, "prompt measured (`task-325`), completion estimated (low reasoning)", "mixed"),
    ]

    # Evaluator (Cloudflare Workers AI Llama-family per D-015, with D-014 cuts)
    # D-014 cuts:
    # - E3 stops after pricing (writer runs only in E4) -> E3 gold = 0 LLM calls; E3 e2e shares extract cache + 1 select/req
    # - L0 makes 0 LLM calls; adjuster skipped when no active lesson (~0.5/req) -> L2 = ~1.5 calls/req
    eval_rows = [
        ("D-015 Pilot (`it_agency` dev, n=10: extract + select)", 20, 600, 220, "estimated", "estimated"),
        ("E1 Extraction MV (3 domains x 60 test)", 180, 550, 220, "estimated", "estimated"),
        ("E2 Retrieval (R0-R4)", 0, 0, 0, "no LLM", "exact"),
        ("E3 A0 MV (3 domains x 60 test, e2e)", 180, 900, 300, "estimated", "estimated"),
        ("E3 A1-A4 MV (gold mode: 0 LLM calls per D-014)", 0, 0, 0, "D-014 (writer in E4 only)", "exact"),
        ("E3 A1-A4 MV (e2e mode: shared extract + 4 arms select)", 720, 850, 220, "estimated (D-014)", "estimated"),
        ("E4 Writer faithfulness MV (3 domains x 20)", 60, 700, 350, "estimated", "estimated"),
        ("E5 Learning L0 MV (0 LLM calls per D-014)", 0, 0, 0, "D-014", "exact"),
        ("E5 Learning L2+L3 MV (2 orders x 3 domains, 1.5 calls/req)", 2160, 750, 250, "estimated (D-014)", "estimated"),
    ]

    cf_cap = cf_cfg.daily_neurons_cap if cf_cfg else None
    cf_npc = cf_cfg.neurons_per_call if cf_cfg else None

    md_lines = [
        "# Token & Neuron Budget Estimate (v1.3 — D-013, D-014, D-015)",
        "",
        f"- **Generator (Groq `openai/gpt-oss-120b`):** `{groq_tpd:,} TPD`",
        f"- **Evaluator (Cloudflare Workers AI):** `daily_neurons_cap={cf_cap or 'TBD (fill config/settings.yaml)'}`, `neurons_per_call={cf_npc or 'TBD (measure in pilot)'}`",
        "",
        "## Generator Budget (Groq)",
        "| Stage | Calls | Avg Prompt | Avg Completion | Total Tokens | Label | Days @ Groq 200K TPD |",
        "|---|---:|---:|---:|---:|---|---:|",
    ]
    gen_tot = 0
    for name, calls, avg_p, avg_c, basis, label in gen_rows:
        tot = calls * (avg_p + avg_c)
        gen_tot += tot
        md_lines.append(f"| {name} | {calls:,} | {avg_p:,} | {avg_c:,} | {tot:,} | {label} ({basis}) | {tot / groq_tpd:.2f} |")

    md_lines.extend([
        "",
        "## Evaluator Budget (Cloudflare Workers AI, with D-014 Cuts)",
        "| Experiment (MV Ladder) | Calls | Avg Prompt | Avg Completion | Total Tokens | Label | Projected Days (Cloudflare) |",
        "|---|---:|---:|---:|---:|---|---:|",
    ])
    eval_calls = 0
    eval_tokens = 0
    for name, calls, avg_p, avg_c, basis, label in eval_rows:
        tot = calls * (avg_p + avg_c)
        eval_calls += calls
        eval_tokens += tot
        if cf_cap and cf_npc and calls > 0:
            days_str = f"{(calls * cf_npc) / cf_cap:.2f}"
        elif calls == 0:
            days_str = "0.00"
        else:
            days_str = "TBD (neurons)"
        md_lines.append(f"| {name} | {calls:,} | {avg_p:,} | {avg_c:,} | {tot:,} | {label} ({basis}) | {days_str} |")

    tot_cf_days = f"{(eval_calls * cf_npc) / cf_cap:.2f}" if (cf_cap and cf_npc) else "TBD (fill neurons in settings.yaml)"
    md_lines.append(f"| **TOTAL EVAL (MV)** | **{eval_calls:,}** | — | — | **{eval_tokens:,}** | — | **{tot_cf_days}** |")

    out_path = Path("reports/token_budget.md")
    out_path.write_text("\n".join(md_lines) + "\n", encoding="utf-8")
    print(f"Wrote {out_path} (gen_tokens={gen_tot}, eval_calls={eval_calls}, eval_tokens={eval_tokens})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
