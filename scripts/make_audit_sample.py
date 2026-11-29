"""Generate a seeded, stratified 20-request audit sample per domain."""

from __future__ import annotations

import argparse
import json
import random
import sys
from pathlib import Path
from typing import Any

_SRC = Path(__file__).resolve().parents[1] / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from quotegraph.core.config import load_settings

STYLES = ["clean_email", "casual_email", "noisy_thread", "bullet_list", "pdf_table"]


def _is_bundle_or_tier(rec: dict[str, Any]) -> bool:
    return any(
        ln["bundle_discount_pct"] != "0" or ln["tier_discount_pct"] != "0"
        for ln in rec["gold"]["quote"]["lines"]
    )


def sample_audit_requests(
    records: list[dict[str, Any]],
    seed: int,
    n_sample: int = 20,
) -> list[dict[str, Any]]:
    rng = random.Random(seed)
    chosen_ids: set[str] = set()
    selected: list[dict[str, Any]] = []

    def _pick(predicate, needed: int) -> None:
        pool = [r for r in records if r["id"] not in chosen_ids and predicate(r)]
        rng.shuffle(pool)
        for r in pool[:needed]:
            chosen_ids.add(r["id"])
            selected.append(r)

    # 1. Guarantee minimum structural coverage
    _pick(lambda r: r["gold"]["depth"] >= 2, 3)
    _pick(lambda r: r["gold"]["has_exclusion_trap"], 2)
    _pick(_is_bundle_or_tier, 2)
    _pick(lambda r: r["style"] == "pdf_table", 2)

    # 2. Ensure all 5 styles are represented (aiming for ~4 each)
    for style in STYLES:
        have = sum(1 for r in selected if r["style"] == style)
        if have < 3:
            _pick(lambda r, st=style: r["style"] == st, 3 - have)

    # 3. Fill remaining up to n_sample
    if len(selected) < n_sample:
        _pick(lambda _: True, n_sample - len(selected))

    return selected[:n_sample]


def write_audit_markdown(domain: str, sample: list[dict[str, Any]]) -> Path:
    lines = [
        f"# Audit Sample — `{domain}` ({len(sample)} requests)",
        "",
        f"- **Styles:** "
        + ", ".join(
            f"{st}={sum(1 for r in sample if r['style'] == st)}" for st in STYLES
        ),
        f"- **Depth >= 2:** {sum(1 for r in sample if r['gold']['depth'] >= 2)}",
        f"- **Exclusion traps:** {sum(1 for r in sample if r['gold']['has_exclusion_trap'])}",
        f"- **Bundle/tier boundary:** {sum(1 for r in sample if _is_bundle_or_tier(r))}",
        f"- **PDF-derived:** {sum(1 for r in sample if r['style'] == 'pdf_table')}",
        "",
    ]

    for idx, rec in enumerate(sample, start=1):
        q = rec["gold"]["quote"]
        lines.extend(
            [
                f"## {idx}. `{rec['id']}` (`{rec['split']}` | `{rec['style']}`)",
                "",
                f"- **Context:** `{json.dumps(rec['context'])}`",
                f"- **PDF:** `{rec['pdf']}`" if rec["pdf"] else "- **PDF:** `null`",
                f"- **Depth:** `{rec['gold']['depth']}` | **Exclusion trap:** `{rec['gold']['has_exclusion_trap']}`",
                "",
                "**Request text:**",
                "```text",
                rec["text"],
                "```",
                "",
                "**Gold items (with verbatim mentions):**",
            ]
        )
        for gi in rec["gold"]["items"]:
            lines.append(
                f"- `{gi['item_id']}` x {gi['qty']} — mention: `{gi['mention']}`"
            )
        lines.append("")
        lines.append("**Closure (`added_because`):**")
        if rec["gold"]["closure"]:
            for cl in rec["gold"]["closure"]:
                lines.append(
                    f"- `{cl['item_id']}` x {cl['qty']} — via `{cl['added_because']}`"
                )
        else:
            lines.append("- _(none)_")
        lines.extend(
            [
                "",
                f"**Gold quote total:** `{q['currency']} {q['total']}` (subtotal `{q['subtotal']}`, disc `{q['order_discount_total']}`, sur `{q['surcharge_total']}`, tax `{q['tax_total']}`, status `{q['status']}`)",
                "",
                "---",
                "",
            ]
        )

    out_path = Path("reports") / f"audit_{domain}.md"
    out_path.write_text("\n".join(lines), encoding="utf-8")
    return out_path


def main() -> int:
    parser = argparse.ArgumentParser(description="Create 20-request audit sample per domain.")
    parser.add_argument("--domain", default="all", help="Domain name or 'all'")
    args = parser.parse_args()

    settings = load_settings()
    domains = (
        ["it_agency", "machinery", "events"]
        if args.domain == "all"
        else [args.domain]
    )
    for d in domains:
        req_path = Path("data/synthetic") / d / "requests.jsonl"
        if not req_path.exists():
            print(f"SKIP {d}: {req_path} not found")
            continue
        records = [
            json.loads(line)
            for line in req_path.read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]
        sample = sample_audit_requests(records, settings.seed, n_sample=20)
        out = write_audit_markdown(d, sample)
        print(f"Wrote {out} ({len(sample)} requests)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
