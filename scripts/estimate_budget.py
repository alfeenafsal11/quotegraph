"""Estimate LLM call counts and token budget against provider daily caps."""

from __future__ import annotations

import json
import sys
from pathlib import Path

_SRC = Path(__file__).resolve().parents[1] / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))


def main() -> int:
    cache_files = list(Path("data/stores/llm_cache").glob("*.json"))
    cached_count = len(cache_files)

    # Measured baselines from P2 runs on openai/gpt-oss-120b
    # Render (unrestricted): 1565 prompt / 2956 completion across 5 calls -> 313p / 591c
    # Render (measured 1-call reasoning breakdown): 162p / 357c (272 reasoning, 85 visible)
    # Catalog batch (measured 53 calls): 11751p / 32280c -> 222p / 609c
    rem_it = max(0, 150 - max(0, cached_count - 30))
    rem_p2_calls = rem_it + 150 + 150

    rows = [
        ("P2 remaining (`it_agency` unrestricted)", rem_it, 313, 591, "measured"),
        ("P2 remaining (`machinery` + `events`, low reasoning)", 300, 313, 250, "estimated (low reasoning)"),
        ("E1 Extraction (3 domains x 90 dev+test)", 270, 550, 220, "estimated"),
        ("E3 A0 (3 domains x 90, e2e)", 180, 900, 300, "estimated"),
        ("E3 A1-A4 (gold mode, 4 arms x 270 x 2 calls)", 2160, 850, 280, "estimated"),
        ("E3 A1-A4 (e2e mode, 4 arms x 270 x 2 calls)", 2160, 950, 300, "estimated"),
        ("E4 Writer + faithfulness (included in E3; +20% retry)", 108, 700, 350, "estimated"),
        ("E5 Learning L0-L3 (3 orders x 3 domains x 120, gold-needs)", 4320, 750, 250, "estimated"),
    ]

    tpd_cap = 200_000
    rpd_cap = 1_000

    md_lines = [
        "# Token & Call Budget Estimate",
        "",
        f"- **Current disk cache entries:** `{cached_count}`",
        f"- **Groq `openai/gpt-oss-120b` caps:** `{tpd_cap:,} TPD`, `{rpd_cap:,} RPD`, `8,000 TPM`",
        "",
        "| Stage | Calls | Avg Prompt | Avg Completion | Total Tokens | Source | Days @ 200k TPD |",
        "|---|---:|---:|---:|---:|---|---:|",
    ]
    total_calls = 0
    total_tokens = 0
    for name, calls, avg_p, avg_c, src in rows:
        tot = calls * (avg_p + avg_c)
        total_calls += calls
        total_tokens += tot
        days = tot / tpd_cap
        md_lines.append(
            f"| {name} | {calls:,} | {avg_p:,} | {avg_c:,} | {tot:,} | {src} | {days:.2f} |"
        )

    md_lines.append(
        f"| **TOTAL** | **{total_calls:,}** | — | — | **{total_tokens:,}** | — | **{total_tokens / tpd_cap:.2f}** |"
    )
    md_lines.extend(
        [
            "",
            "## Notes",
            "- Measured baselines: P2 catalog batch (`53` calls: `11,751` prompt, `32,280` completion); "
            "P2 request render (`5` calls: `1,565` prompt, `2,956` completion; single-call breakdown: `162` prompt, `357` completion = `272` reasoning + `85` visible).",
            "- Using `--n 30` dev subsets first and `reasoning_effort='low'` reduces E1/E3/E5 consumption substantially.",
        ]
    )

    out_path = Path("reports/token_budget.md")
    out_path.write_text("\n".join(md_lines) + "\n", encoding="utf-8")
    print(f"Wrote {out_path} (total_calls={total_calls}, total_tokens={total_tokens})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
