"""Generate synthetic client requests, gold quotes, PDFs, MANIFEST.json, and stats."""

from __future__ import annotations

import argparse
import json
import random
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

_SRC = Path(__file__).resolve().parents[1] / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

import networkx as nx
import yaml
from pydantic import BaseModel, Field
from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from quotegraph.core.config import load_settings
from quotegraph.core.llm_client import DailyQuotaExhaustedError, LLMClient
from quotegraph.core.schema import DomainSpec, OrderContext
from quotegraph.core.util import get_logger, set_seed, stable_hash
from quotegraph.kg.builder import build_graph, load_domain, validate_graph
from quotegraph.kg.resolver import resolve
from quotegraph.pricing.engine import price

logger = get_logger("quotegraph.generate_requests")

STYLES = ["clean_email", "casual_email", "noisy_thread", "bullet_list", "pdf_table"]


class RenderedMention(BaseModel):
    item_id: str
    mention: str


class RenderedRequest(BaseModel):
    text: str
    mentions: list[RenderedMention] = Field(min_length=1)


def _compute_closure_depth(
    initial: dict[str, int],
    final: dict[str, int],
    added_because: dict[str, list[list[str]]],
) -> int:
    if not added_because:
        return 0 if set(initial) == set(final) else 1
    max_hops = 0
    for paths in added_because.values():
        for p in paths:
            max_hops = max(max_hops, len(p) - 1)
    return max_hops


def _sample_gold_selections(
    spec: DomainSpec,
    graph: nx.MultiDiGraph,
    domain_cfg: dict[str, Any],
    rng: random.Random,
    total_n: int,
) -> list[dict[str, Any]]:
    items_by_id = {it.id: it for it in spec.items}
    req_dg = nx.DiGraph()
    req_dg.add_nodes_from(items_by_id)
    excl_pairs: list[tuple[str, str]] = []
    bundle_pairs: list[tuple[str, str]] = []

    for rel in spec.relations:
        if rel.type == "REQUIRES":
            req_dg.add_edge(rel.src, rel.dst)
        elif rel.type == "EXCLUDES" and rel.src < rel.dst:
            excl_pairs.append((rel.src, rel.dst))
        elif rel.type == "BUNDLES_WITH":
            bundle_pairs.append((rel.src, rel.dst))

    # Find items with longest dependency chain >= 2 hops
    depth2_sources = [
        n for n in req_dg.nodes if len(nx.descendants(req_dg, n)) >= 2
    ]
    tiered_by_item = {tr.item_id: tr for tr in spec.tier_rules if tr.item_id}
    segments = domain_cfg.get("segments", ["startup", "smb", "enterprise"])

    split_cfg = domain_cfg["targets"]["requests"]
    splits = (
        ["stream_train"] * int(split_cfg["stream_train"])
        + ["dev"] * int(split_cfg["dev"])
        + ["test"] * int(split_cfg["test"])
    )
    splits = splits[:total_n]
    rng.shuffle(splits)

    style_list = [STYLES[i % len(STYLES)] for i in range(total_n)]
    rng.shuffle(style_list)

    samples: list[dict[str, Any]] = []
    for idx in range(total_n):
        mode_roll = idx % 10
        selection: dict[str, int] = {}
        has_excl_trap = False

        if mode_roll in {0, 1, 2, 3} and depth2_sources:
            # Force depth >= 2 closure (40%)
            root = rng.choice(depth2_sources)
            it = items_by_id[root]
            selection[root] = max(it.min_qty, rng.randint(1, 4))
            extra = rng.choice(spec.items)
            if extra.id not in selection:
                selection[extra.id] = max(extra.min_qty, rng.randint(1, 3))
        elif mode_roll in {4, 5} and (bundle_pairs or tiered_by_item):
            # Force bundle or tier boundary (20%)
            if idx % 2 == 0 and bundle_pairs:
                a, b = rng.choice(bundle_pairs)
                selection[a] = max(items_by_id[a].min_qty, rng.randint(1, 3))
                selection[b] = max(items_by_id[b].min_qty, rng.randint(1, 3))
            elif tiered_by_item:
                tid = rng.choice(list(tiered_by_item))
                tr = tiered_by_item[tid]
                b_qty = tr.brackets[0][0]
                selection[tid] = max(items_by_id[tid].min_qty, b_qty + rng.choice([-1, 0, 1]))
        elif mode_roll == 6 and excl_pairs:
            # Force exclusion trap (10%+) -> add one more in idx%20==15 for ~15%
            a, b = rng.choice(excl_pairs)
            selection[a] = max(items_by_id[a].min_qty, 1)
            selection[b] = max(items_by_id[b].min_qty, 1)
            has_excl_trap = True
        else:
            k = rng.randint(2, 4)
            for it in rng.sample(spec.items, k):
                q = max(it.min_qty, rng.randint(1, 6))
                if it.max_qty is not None:
                    q = min(q, it.max_qty)
                selection[it.id] = q

        # Ensure >= 12% exclusion traps
        if not has_excl_trap and idx % 20 == 15 and excl_pairs:
            a, b = rng.choice(excl_pairs)
            selection[a] = max(items_by_id[a].min_qty, 1)
            selection[b] = max(items_by_id[b].min_qty, 1)
            has_excl_trap = True

        # Clamp initial selection within item max_qty if set
        for k_id, q_val in list(selection.items()):
            mx = items_by_id[k_id].max_qty
            if mx is not None and q_val > mx:
                selection[k_id] = mx

        res = resolve(selection, graph)
        if res.conflicts:
            has_excl_trap = True

        deadline = rng.choice([None, 3, 5, 10, 14, 21, 30])
        ctx = OrderContext(
            segment=rng.choice(segments),
            deadline_days=deadline,
            early_sign=rng.random() < 0.25,
            loyalty=rng.random() < 0.20,
            currency=spec.currency,
        )
        quote = price(res, ctx, spec)
        depth = _compute_closure_depth(selection, res.final_items, res.added_because)

        samples.append(
            {
                "idx": idx + 1,
                "split": splits[idx],
                "style": style_list[idx],
                "selection": selection,
                "resolution": res,
                "context": ctx,
                "quote": quote,
                "depth": depth,
                "has_exclusion_trap": has_excl_trap,
            }
        )
    return samples


def _render_request_text(
    client: LLMClient,
    domain: str,
    style: str,
    selection: dict[str, int],
    ctx: OrderContext,
    items_by_id: dict[str, Any],
) -> tuple[str, dict[str, str]]:
    style_desc = {
        "clean_email": "a polite, clear, well-formatted business inquiry email",
        "casual_email": "a brief, casual client email with minor informal phrasing",
        "noisy_thread": "a messy forwarded email thread with '--- Forwarded message ---', signature block, and brief quote request",
        "bullet_list": "a short intro followed by a bulleted list of requested items and quantities",
        "pdf_table": "a formal RFQ cover note referencing the attached line-item specification table",
    }[style]

    item_lines = [
        {
            "item_id": iid,
            "name": items_by_id[iid].name,
            "qty": qty,
            "unit": items_by_id[iid].unit,
        }
        for iid, qty in sorted(selection.items())
    ]

    system = (
        "You are simulating a B2B client writing a quotation request. Return ONLY valid JSON. "
        "Every requested item MUST be clearly named or described in `text`, and for each item_id "
        "you MUST return `mention` as an EXACT verbatim substring of `text`. "
        "Use `deadline_days` strictly as the client's required delivery timeline (never a quote-response deadline), "
        "and never use placeholder names such as `[Name]` or `[Company]`."
    )
    user = (
        f"Domain: {domain}\n"
        f"Style: {style_desc}\n"
        f"Client segment: {ctx.segment}\n"
        f"Required delivery timeline (days): {ctx.deadline_days}\n"
        f"Requested items:\n{json.dumps(item_lines, indent=2)}\n\n"
        "Write realistic client request text (do NOT include internal item_ids like IT-BE-001 in the text). "
        "Return JSON with `text` and `mentions` [{item_id, mention}]."
    )

    rendered = client.generate_json(system, user, RenderedRequest, temperature=0.0)
    text = rendered.text
    mention_map = {m.item_id: m.mention for m in rendered.mentions}

    # Guarantee verbatim substring invariant for every gold item
    missing_or_non_verbatim: list[str] = []
    for iid, qty in sorted(selection.items()):
        m = mention_map.get(iid, "")
        if not m or m not in text:
            # Case-insensitive match check first
            idx = text.lower().find(m.lower()) if m else -1
            if idx >= 0:
                mention_map[iid] = text[idx : idx + len(m)]
            else:
                item_name = items_by_id[iid].name
                idx2 = text.lower().find(item_name.lower())
                if idx2 >= 0:
                    mention_map[iid] = text[idx2 : idx2 + len(item_name)]
                else:
                    missing_or_non_verbatim.append(iid)

    if missing_or_non_verbatim:
        additions = []
        for iid in missing_or_non_verbatim:
            it = items_by_id[iid]
            phrase = f"{selection[iid]} {it.unit} of {it.name}"
            additions.append(phrase)
            mention_map[iid] = it.name
        text = text.rstrip() + "\n\nAdditional scope: " + "; ".join(additions) + "."

    return text, mention_map


def _render_pdf(
    pdf_path: Path,
    req_id: str,
    text: str,
    selection: dict[str, int],
    items_by_id: dict[str, Any],
) -> None:
    pdf_path.parent.mkdir(parents=True, exist_ok=True)
    doc = SimpleDocTemplate(str(pdf_path), pagesize=letter)
    styles = getSampleStyleSheet()
    story = [
        Paragraph(f"Request for Quotation: {req_id}", styles["Heading2"]),
        Spacer(1, 8),
        Paragraph(text.replace("\n", "<br/>"), styles["Normal"]),
        Spacer(1, 12),
    ]
    rows = [["Item Description", "Qty", "Unit"]]
    for iid in sorted(selection):
        it = items_by_id[iid]
        rows.append([it.name, str(selection[iid]), it.unit])

    tbl = Table(rows, colWidths=[300, 60, 100])
    tbl.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1f2937")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.whitesmoke),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("PADDING", (0, 0), (-1, -1), 6),
            ]
        )
    )
    story.append(tbl)
    doc.build(story)


def _parse_splits_arg(splits_arg: str) -> tuple[bool, bool, int]:
    parts = [p.strip() for p in splits_arg.split(",") if p.strip()]
    render_dev = "dev" in parts or "all" in parts
    render_test = "test" in parts or "all" in parts
    fewshot_n = 60 if "all" in parts or "stream_train" in parts else 0
    for p in parts:
        if p.startswith("fewshot:"):
            fewshot_n = int(p.split(":", 1)[1])
    return render_dev, render_test, fewshot_n


def _compute_data_hash(dom_dir: Path) -> str:
    payload = {}
    for fname in ("catalog.json", "relations.json", "rules.json", "clauses.json", "requests.jsonl"):
        fpath = dom_dir / fname
        if fpath.exists():
            payload[fname] = stable_hash(fpath.read_text(encoding="utf-8"))
    return stable_hash(payload)


def generate_domain_requests(
    domain_name: str,
    client: LLMClient,
    seed: int,
    n_limit: int | None = None,
    splits_arg: str = "dev,test,fewshot:8",
) -> dict[str, Any]:
    dom_dir = Path("data/synthetic") / domain_name
    spec = load_domain(dom_dir)
    graph = build_graph(spec)
    validate_graph(graph)

    domain_cfg = yaml.safe_load(
        (Path("config/domains") / f"{domain_name}.yaml").read_text(encoding="utf-8")
    )
    prefix = domain_cfg["id_prefix"]
    req_cfg = domain_cfg["targets"]["requests"]
    total_target = int(req_cfg["stream_train"]) + int(req_cfg["dev"]) + int(req_cfg["test"])
    total_n = min(total_target, n_limit) if n_limit is not None else total_target

    rng = random.Random(seed + 1000 + hash(domain_name) % 10000)
    items_by_id = {it.id: it for it in spec.items}
    samples = _sample_gold_selections(spec, graph, domain_cfg, rng, total_n)

    render_dev, render_test, fewshot_n = _parse_splits_arg(splits_arg)
    train_rendered = 0
    out_path = dom_dir / "requests.jsonl"
    tmp_path = dom_dir / "requests.jsonl.tmp"
    records: list[dict[str, Any]] = []

    for i, s in enumerate(samples, start=1):
        req_id = f"{prefix}-R-{s['idx']:04d}"
        split = s["split"]
        should_render = (
            (split == "dev" and render_dev)
            or (split == "test" and render_test)
            or (split == "stream_train" and train_rendered < fewshot_n)
        )

        text: str | None = None
        mention_map: dict[str, str | None] = {iid: None for iid in s["selection"]}
        pdf_rel: str | None = None

        if should_render:
            if split == "stream_train":
                train_rendered += 1
            text, rendered_mentions = _render_request_text(
                client, domain_name, s["style"], s["selection"], s["context"], items_by_id
            )
            mention_map = dict(rendered_mentions)
            if s["style"] == "pdf_table":
                pdf_rel = f"pdf/{req_id}.pdf"
                _render_pdf(dom_dir / pdf_rel, req_id, text, s["selection"], items_by_id)

        if i % 10 == 0 or i == len(samples):
            print(
                f"[{domain_name}] progress {i}/{len(samples)} "
                f"(live={client.counters.live_calls}, cache={client.counters.cache_hits})"
            )

        res = s["resolution"]
        quote = s["quote"]
        gold_items = [
            {"item_id": iid, "qty": qty, "mention": mention_map[iid]}
            for iid, qty in sorted(s["selection"].items())
        ]
        closure_items = [
            {
                "item_id": iid,
                "qty": qty,
                "added_because": res.added_because.get(iid, []),
            }
            for iid, qty in sorted(res.final_items.items())
            if iid not in s["selection"] or iid in res.added_because
        ]

        rec = {
            "id": req_id,
            "split": s["split"],
            "style": s["style"],
            "generator": {
                "provider": client.settings.env.llm_provider,
                "model": client.settings.env.llm_model,
            },
            "text": text,
            "pdf": pdf_rel,
            "context": s["context"].model_dump(mode="json"),
            "gold": {
                "items": gold_items,
                "closure": closure_items,
                "final_items": res.final_items,
                "depth": s["depth"],
                "has_exclusion_trap": s["has_exclusion_trap"],
                "quote": quote.model_dump(mode="json"),
            },
        }
        records.append(rec)

    with tmp_path.open("w", encoding="utf-8") as fh:
        for rec in records:
            fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
    tmp_path.replace(out_path)

    rendered_count = sum(1 for r in records if r["text"] is not None)

    # Compute stats
    depth_ge2 = sum(1 for r in records if r["gold"]["depth"] >= 2)
    excl_traps = sum(1 for r in records if r["gold"]["has_exclusion_trap"])
    bundle_or_tier = sum(
        1
        for r in records
        if any(
            ln["bundle_discount_pct"] != "0" or ln["tier_discount_pct"] != "0"
            for ln in r["gold"]["quote"]["lines"]
        )
    )
    style_counts = {st: sum(1 for r in records if r["style"] == st) for st in STYLES}
    split_counts = {
        sp: sum(1 for r in records if r["split"] == sp)
        for sp in ["stream_train", "dev", "test"]
    }
    stats = {
        "domain": domain_name,
        "items": len(spec.items),
        "requires": sum(1 for r in spec.relations if r.type == "REQUIRES"),
        "excludes_pairs": sum(1 for r in spec.relations if r.type == "EXCLUDES") // 2,
        "bundles": sum(1 for r in spec.relations if r.type == "BUNDLES_WITH"),
        "tiered_items": len(spec.tier_rules),
        "clauses": len(spec.clauses),
        "requests": len(records),
        "rendered_requests": rendered_count,
        "splits_arg": splits_arg,
        "splits": split_counts,
        "styles": style_counts,
        "depth_ge2": depth_ge2,
        "bundle_or_tier": bundle_or_tier,
        "exclusion_traps": excl_traps,
        "data_hash": _compute_data_hash(dom_dir),
        "generator": {
            "provider": client.settings.env.llm_provider,
            "model": client.settings.env.llm_model,
            "max_completion_tokens": client._max_completion_tokens,
            "reasoning_effort": client._reasoning_effort,
            "thinking_budget": client.settings.env.llm_thinking_budget,
        },
    }
    logger.info("Generated %s requests: %s", domain_name, stats)
    return stats


def _write_manifest_and_stats(all_stats: list[dict[str, Any]], settings: Any) -> None:
    manifest_path = Path("data/synthetic/MANIFEST.json")
    existing_domains: dict[str, Any] = {}
    if manifest_path.exists():
        try:
            existing_domains = json.loads(manifest_path.read_text(encoding="utf-8")).get(
                "domains", {}
            )
        except Exception:
            existing_domains = {}

    merged_domains = dict(existing_domains)
    for s in all_stats:
        merged_domains[s["domain"]] = s

    cfg_hashes = {
        d: stable_hash((Path("config/domains") / f"{d}.yaml").read_text(encoding="utf-8"))
        for d in sorted(merged_domains)
        if (Path("config/domains") / f"{d}.yaml").exists()
    }
    manifest = {
        "provider": settings.env.llm_provider,
        "model": settings.env.llm_model,
        "seed": settings.seed,
        "config_hash": stable_hash(
            {
                "settings": settings.model_dump(mode="json", exclude={"env"}),
                "domains": cfg_hashes,
            }
        ),
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "domains": merged_domains,
    }
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")

    lines = [
        "# QuoteGraph-Bench Dataset Statistics",
        "",
        f"- **Provider / Model:** `{manifest['provider']}` / `{manifest['model']}`",
        f"- **Seed:** `{manifest['seed']}`",
        f"- **Config Hash:** `{manifest['config_hash'][:16]}...`",
        "",
        "| Domain | Items | REQUIRES | EXCLUDES pairs | Bundles | Tiered | Clauses | Requests (train/dev/test) | Depth ≥ 2 | Bundle/Tier | Excl Traps |",
        "|---|---:|---:|---:|---:|---:|---:|---|---:|---:|---:|",
    ]
    for s in all_stats:
        sp = s["splits"]
        n = max(1, s["requests"])
        lines.append(
            f"| `{s['domain']}` | {s['items']} | {s['requires']} | {s['excludes_pairs']} | "
            f"{s['bundles']} | {s['tiered_items']} | {s['clauses']} | "
            f"{s['requests']} ({sp['stream_train']}/{sp['dev']}/{sp['test']}) | "
            f"{s['depth_ge2']} ({s['depth_ge2']/n:.1%}) | "
            f"{s['bundle_or_tier']} ({s['bundle_or_tier']/n:.1%}) | "
            f"{s['exclusion_traps']} ({s['exclusion_traps']/n:.1%}) |"
        )
    lines.extend(["", "## Style Distribution", ""])
    for s in all_stats:
        lines.append(f"- **`{s['domain']}`:** {s['styles']}")
    Path("reports/dataset_stats.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate synthetic client requests.")
    parser.add_argument("--domain", default="all", help="Domain name or 'all'")
    parser.add_argument("--n", type=int, default=None, help="Limit requests per domain")
    parser.add_argument(
        "--splits",
        default="dev,test,fewshot:8",
        help="Comma-separated splits to render (default: dev,test,fewshot:8)",
    )
    parser.add_argument(
        "--allow-generator-change",
        action="store_true",
        help="Allow running even if MANIFEST records a different generator for a domain",
    )
    parser.add_argument(
        "--resume",
        action="store_true",
        default=True,
        help="Resume from disk cache (default: enabled)",
    )
    args = parser.parse_args()

    settings = load_settings()
    set_seed(settings.seed)
    domains = (
        ["it_agency", "machinery", "events"]
        if args.domain == "all"
        else [args.domain]
    )

    # D-006: Print generator at start and guard against silent generator changes
    manifest_path = Path("data/synthetic/MANIFEST.json")
    recorded_domains: dict[str, Any] = {}
    if manifest_path.exists():
        try:
            recorded_domains = json.loads(manifest_path.read_text(encoding="utf-8")).get(
                "domains", {}
            )
        except Exception:
            recorded_domains = {}

    for d in domains:
        rec_gen = recorded_domains.get(d, {}).get("generator")
        if rec_gen and not args.allow_generator_change:
            if (
                rec_gen.get("provider") != settings.env.llm_provider
                or rec_gen.get("model") != settings.env.llm_model
            ):
                print(
                    f"ERROR (D-006 generator guard): {d} was generated with "
                    f"{rec_gen.get('provider')}/{rec_gen.get('model')}, current is "
                    f"{settings.env.llm_provider}/{settings.env.llm_model}. "
                    "Pass --allow-generator-change to override."
                )
                return 2

    def _on_rate_limit(limit_type: str, wait_s: float, body_snip: str) -> None:
        print(f"[429 {limit_type}] wait={wait_s:.2f}s | {body_snip[:160]}")

    all_stats: list[dict[str, Any]] = []
    total_counters = {}
    for d in domains:
        # D-013: uniform low reasoning on all domains for gpt-oss
        effort = "low" if "gpt-oss" in settings.env.llm_model.lower() else None
        print(
            f"[START] domain={d} provider={settings.env.llm_provider} "
            f"model={settings.env.llm_model} reasoning_effort={effort} "
            f"thinking_budget={settings.env.llm_thinking_budget} "
            f"max_completion_tokens=1200 splits={args.splits}"
        )
        client = LLMClient(
            settings,
            max_completion_tokens=1200,
            reasoning_effort=effort,
            on_rate_limit=_on_rate_limit,
        )
        try:
            all_stats.append(
                generate_domain_requests(d, client, settings.seed, args.n, args.splits)
            )
            total_counters[d] = client.counters.model_dump()
        except DailyQuotaExhaustedError as exc:
            print(f"[EXIT 75] Daily quota exhausted on {d}: {exc}")
            return 75
        finally:
            client.close()

    _write_manifest_and_stats(all_stats, settings)
    print(f"Counters: {total_counters}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
