"""Estimate LLM call counts and token budget under v1.1 reduced scope (D-005 & MV ladder)."""

from __future__ import annotations

import sys
from pathlib import Path

_SRC = Path(__file__).resolve().parents[1] / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from quotegraph.core.config import load_settings


def main() -> int:
    settings = load_settings(env_path=None)
    cache_files = list(Path("data/stores/llm_cache").glob("*.json"))
    cached_count = len(cache_files)

    # Under D-005: 98 renders/domain (30 dev + 60 test + 8 fewshot)
    # Approx 102 cached it_agency entries already exist (30 catalog + ~72+ renders)
    rem_it = max(0, 98 - max(0, cached_count - 30))

    # MV ladder + reduced scope rows
    rows = [
        ("P2 `it_agency` remaining (D-005: 98 total)", rem_it, 313, 591, "measured (`task-325` 5-call avg)", "measured"),
        ("P2 `machinery` + `events` (D-005: 196 total, low reasoning)", 196, 313, 250, "prompt measured (`task-325`), completion estimated (low reasoning)", "mixed"),
        ("E1 Extraction MV (3 domains x 60 test)", 180, 550, 220, "estimated (prompt/schema size)", "estimated"),
        ("E2 Retrieval (R0-R4)", 0, 0, 0, "no LLM", "exact"),
        ("E3 A0 MV (3 domains x 60 test, e2e)", 120, 900, 300, "estimated (whole-request + writer)", "estimated"),
        ("E3 A1-A4 MV (gold mode, 4 arms x 180 x 2 calls)", 1440, 850, 280, "estimated (selector + writer)", "estimated"),
        ("E3 A1-A4 MV (e2e mode, 4 arms x 180 x 2 calls)", 1440, 950, 300, "estimated (selector + writer)", "estimated"),
        ("E4 Writer faithfulness MV (3 domains x 20)", 60, 700, 350, "estimated (writer + retry)", "estimated"),
        ("E5 Learning L0-L3 MV (2 orders x 3 domains x 120, gold-needs)", 2880, 750, 250, "estimated (adjust + reflect)", "estimated"),
    ]

    groq_tpd = settings.providers.get("groq").tpd_cap if "groq" in settings.providers else 200_000
    cer_tpd = settings.providers.get("cerebras").tpd_cap if "cerebras" in settings.providers else 1_000_000
    mis_tpd = settings.providers.get("mistral").tpd_cap if "mistral" in settings.providers else 500_000

    md_lines = [
        "# Token & Call Budget Estimate (v1.1 Reduced Scope — D-005 & MV Ladder)",
        "",
        f"- **Current disk cache entries:** `{cached_count}`",
        f"- **Configured daily caps (`config/settings.yaml` `providers:`):** Groq `{groq_tpd:,} TPD`, Cerebras `{cer_tpd:,} TPD`, Mistral `{mis_tpd:,} TPD`",
        "",
        "| Stage (MV Ladder) | Calls | Avg Prompt | Avg Completion | Total Tokens | Label | Source / Basis | Days @ Groq 200K | Days @ Mistral |",
        "|---|---:|---:|---:|---:|---|---|---:|---:|",
    ]
    total_calls = 0
    total_tokens = 0
    for name, calls, avg_p, avg_c, basis, label in rows:
        tot = calls * (avg_p + avg_c)
        total_calls += calls
        total_tokens += tot
        md_lines.append(
            f"| {name} | {calls:,} | {avg_p:,} | {avg_c:,} | {tot:,} | {label} | {basis} | {tot / groq_tpd:.2f} | {tot / mis_tpd:.2f} |"
        )

    md_lines.append(
        f"| **TOTAL (MV)** | **{total_calls:,}** | — | — | **{total_tokens:,}** | — | — | **{total_tokens / groq_tpd:.2f}** | **{total_tokens / mis_tpd:.2f}** |"
    )
    md_lines.extend(
        [
            "",
            "## Measured Counter Sources",
            "- **`task-325` (`generate_requests --domain it_agency --n 5`):** `live_calls=10` (5 `json_schema` 400s + 5 `json_object` 200s), `prompt_tokens=1,565` (313/req), `completion_tokens=2,956` (591/req).",
            "- **`task-349` (`generate_catalogs --domain all`):** `live_calls=53`, `prompt_tokens=11,751`, `completion_tokens=32,280`.",
            "- **`measure_reasoning.py` (1 live `machinery` render call):** `prompt=162`, `completion=357` (`reasoning_tokens=272`, `visible=85`).",
            "- **15% token reserve:** keep ≥ 15% headroom for post-P10 re-runs if needed.",
        ]
    )

    out_path = Path("reports/token_budget.md")
    out_path.write_text("\n".join(md_lines) + "\n", encoding="utf-8")
    print(f"Wrote {out_path} (total_calls={total_calls}, total_tokens={total_tokens})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
