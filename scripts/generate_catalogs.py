"""Generate domain catalogs, relations, rules, clauses, and template sim/ files."""

from __future__ import annotations

import argparse
import json
import math
import random
import sys
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path
from typing import Any

_SRC = Path(__file__).resolve().parents[1] / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

import networkx as nx
import yaml
from pydantic import BaseModel, Field

from quotegraph.core.config import load_settings
from quotegraph.core.llm_client import LLMClient
from quotegraph.core.schema import (
    Clause,
    DiscountRule,
    DomainSpec,
    Item,
    Relation,
    TaxRule,
    TierRule,
)
from quotegraph.core.util import get_logger, set_seed
from quotegraph.kg.builder import build_graph, validate_graph

logger = get_logger("quotegraph.generate_catalogs")


class GeneratedItemText(BaseModel):
    name: str
    description: str
    tags: list[str] = Field(min_length=2, max_length=5)
    aliases: list[str] = Field(min_length=1, max_length=3)
    near_dup_pair: bool = False


class CategoryBatchOutput(BaseModel):
    items: list[GeneratedItemText]


class GeneratedClauseText(BaseModel):
    id: str
    text: str


class ClauseBatchOutput(BaseModel):
    clauses: list[GeneratedClauseText]


def _q(val: float) -> Decimal:
    return Decimal(str(val)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def _generate_category_items(
    client: LLMClient,
    domain: str,
    cat_cfg: dict[str, Any],
) -> list[GeneratedItemText]:
    count = int(cat_cfg["count"])
    cat_name = cat_cfg["name"]
    unit = cat_cfg["unit"]
    system = (
        "You are a B2B catalog designer. Return ONLY valid JSON matching the schema. "
        "Create realistic, distinct commercial catalog items for the given domain and category. "
        "Include at least one near-duplicate pair (e.g., Standard vs Pro/Enterprise variant "
        "of the same service/product) marked near_dup_pair=true, as hard negatives for retrieval."
    )
    user = (
        f"Domain: {domain}\n"
        f"Category: {cat_name} (billing unit: {unit})\n"
        f"Generate exactly {count} items with unique names, concise 1-2 sentence descriptions, "
        "2-4 lowercase tags, and 1-2 short aliases.\n"
        'Return a JSON object with top-level key "items": {"items": [{"name": ..., "description": ..., "tags": [...], "aliases": [...], "near_dup_pair": false}]}.'
    )
    out = client.generate_json(system, user, CategoryBatchOutput, temperature=0.0)
    items = out.items[:count]
    while len(items) < count:
        idx = len(items) + 1
        items.append(
            GeneratedItemText(
                name=f"{cat_name} Package Tier {idx}",
                description=f"Standard {cat_name.lower()} deliverable billed per {unit}.",
                tags=[cat_name.lower(), "standard"],
                aliases=[f"{cat_name.lower()} unit {idx}"],
                near_dup_pair=False,
            )
        )
    # Deduplicate names if LLM repeated any
    seen_names: set[str] = set()
    for i, it in enumerate(items):
        base = it.name.strip()
        if base.lower() in seen_names:
            base = f"{base} (Option {i + 1})"
            it.name = base
        seen_names.add(base.lower())
    return items


def _build_relations_and_tiers(
    items: list[Item],
    targets: dict[str, Any],
    rng: random.Random,
) -> tuple[list[Relation], list[TierRule]]:
    n = len(items)
    shuffled = list(items)
    rng.shuffle(shuffled)

    # Partition into 4 DAG layers (0 -> 1 -> 2 -> 3) so max depth is 3
    layer_sizes = [n // 4, n // 4, n // 4, n - 3 * (n // 4)]
    layers: list[list[Item]] = []
    pos = 0
    for sz in layer_sizes:
        layers.append(shuffled[pos : pos + sz])
        pos += sz

    req_target = int(targets.get("requires_edges", 40))
    requires: list[Relation] = []
    req_pairs: set[tuple[str, str]] = set()

    # Seed explicit depth-3 chains first (~8 chains = 24 edges)
    chain_count = min(8, min(len(l) for l in layers))
    for i in range(chain_count):
        for l_idx in range(3):
            u = layers[l_idx][i].id
            v = layers[l_idx + 1][i].id
            if (u, v) not in req_pairs:
                rule = rng.choice(["fixed", "per_unit", "ratio"])
                qty_val = (
                    float(rng.choice([1, 2]))
                    if rule == "fixed"
                    else (1.0 if rule == "per_unit" else float(rng.choice([2, 4, 5])))
                )
                requires.append(
                    Relation(
                        type="REQUIRES",
                        src=u,
                        dst=v,
                        qty_rule=rule,  # type: ignore[arg-type]
                        qty=qty_val,
                        aggregate=rng.choice(["max", "sum"]),  # type: ignore[arg-type]
                    )
                )
                req_pairs.add((u, v))

    # Fill remaining REQUIRES edges strictly from lower layer to higher layer
    attempts = 0
    while len(requires) < req_target and attempts < 500:
        attempts += 1
        l1 = rng.randint(0, 2)
        l2 = rng.randint(l1 + 1, 3)
        u = rng.choice(layers[l1]).id
        v = rng.choice(layers[l2]).id
        if (u, v) in req_pairs:
            continue
        rule = rng.choice(["fixed", "per_unit", "ratio"])
        qty_val = (
            float(rng.choice([1, 2]))
            if rule == "fixed"
            else (1.0 if rule == "per_unit" else float(rng.choice([2, 4, 5])))
        )
        requires.append(
            Relation(
                type="REQUIRES",
                src=u,
                dst=v,
                qty_rule=rule,  # type: ignore[arg-type]
                qty=qty_val,
                aggregate=rng.choice(["max", "sum"]),  # type: ignore[arg-type]
            )
        )
        req_pairs.add((u, v))

    # Build req_dg to verify no transitive dependency is excluded
    req_dg = nx.DiGraph()
    req_dg.add_nodes_from(it.id for it in items)
    req_dg.add_edges_from(req_pairs)

    excl_target = int(targets.get("excludes_pairs", 14))
    excludes: list[Relation] = []
    excl_pairs: set[tuple[str, str]] = set()
    attempts = 0
    while len(excl_pairs) < excl_target and attempts < 1000:
        attempts += 1
        a, b = rng.sample(items, 2)
        pair = tuple(sorted((a.id, b.id)))
        if pair in excl_pairs:
            continue
        if nx.has_path(req_dg, a.id, b.id) or nx.has_path(req_dg, b.id, a.id):
            continue
        excl_pairs.add((pair[0], pair[1]))
        excludes.append(Relation(type="EXCLUDES", src=pair[0], dst=pair[1]))
        excludes.append(Relation(type="EXCLUDES", src=pair[1], dst=pair[0]))

    bundle_target = int(targets.get("bundles", 9))
    bundles: list[Relation] = []
    bundle_pairs: set[tuple[str, str]] = set()
    attempts = 0
    while len(bundles) < bundle_target and attempts < 500:
        attempts += 1
        a, b = rng.sample(items, 2)
        pair = tuple(sorted((a.id, b.id)))
        if pair in bundle_pairs or pair in excl_pairs:
            continue
        bundle_pairs.add((pair[0], pair[1]))
        pct = Decimal(rng.choice(["5.0", "8.0", "10.0", "12.0"]))
        bundles.append(
            Relation(
                type="BUNDLES_WITH",
                src=pair[0],
                dst=pair[1],
                bundle_discount_pct=pct,
            )
        )

    # Tiers on ~40% of items
    tier_count = round(len(items) * float(targets.get("tiered_item_ratio", 0.40)))
    tiered_items = rng.sample(items, tier_count)
    tier_rules: list[TierRule] = []
    for it in tiered_items:
        b1 = max(it.min_qty + 1, 3)
        b2 = b1 + 5
        b3 = b2 + 10
        brackets = [(b1, Decimal("5.0")), (b2, Decimal("10.0"))]
        if it.max_qty is None or it.max_qty >= b3:
            brackets.append((b3, Decimal("15.0")))
        tier_rules.append(TierRule(item_id=it.id, brackets=brackets))

    return requires + excludes + bundles, tier_rules


def _generate_clauses(
    client: LLMClient,
    domain: str,
    items: list[Item],
    count: int,
    rng: random.Random,
) -> list[Clause]:
    specs = [
        ("CL-01", "Standard Payment Terms", "payment", {"payment_days": 30}),
        ("CL-02", "Enterprise Net-45 Terms", "payment", {"payment_days": 45}),
        ("CL-03", "Upfront Deposit", "payment", {"deposit_pct": 25}),
        ("CL-04", "Standard Warranty", "warranty", {"warranty_months": 12}),
        ("CL-05", "Extended Warranty", "warranty", {"warranty_months": 24}),
        ("CL-06", "Standard Delivery SLA", "delivery", {"delivery_days": 14}),
        ("CL-07", "Expedited Delivery SLA", "delivery", {"delivery_days": 5}),
        ("CL-08", "Cancellation Policy", "cancellation", {"notice_days": 14, "fee_pct": 15}),
        ("CL-09", "Change Order Policy", "scope", {"approval_days": 3}),
        ("CL-10", "Support Response SLA", "sla", {"response_hours": 4}),
        ("CL-11", "Confidentiality & IP", "legal", {"term_years": 3}),
        ("CL-12", "Quote Validity", "general", {"validity_days": 30}),
    ][:count]

    system = (
        "You are a commercial contracts writer. Return ONLY valid JSON matching the schema. "
        "Write one concise 1-2 sentence clause for each entry, preserving EVERY exact number "
        "from its structured values."
    )
    user = (
        f"Domain: {domain}\nClauses to draft:\n"
        + json.dumps(
            [{"id": cid, "title": t, "category": cat, "values": vals} for cid, t, cat, vals in specs],
            indent=2,
        )
        + '\nReturn a JSON object with top-level key "clauses": {"clauses": [{"id": ..., "text": ...}]}.'
    )
    out = client.generate_json(system, user, ClauseBatchOutput, temperature=0.0)
    text_by_id = {c.id: c.text for c in out.clauses}

    clauses: list[Clause] = []
    for cid, title, cat, vals in specs:
        applies = [it.id for it in rng.sample(items, k=min(4, len(items)))]
        fallback = f"{title}: governed by values {vals}."
        clauses.append(
            Clause(
                id=cid,
                title=title,
                category=cat,
                text=text_by_id.get(cid, fallback),
                values=vals,
                applies_to=applies,
            )
        )
    return clauses


def _write_sim_files(
    sim_dir: Path,
    domain_cfg: dict[str, Any],
    items: list[Item],
    rng: random.Random,
) -> None:
    sim_dir.mkdir(parents=True, exist_ok=True)
    categories = [c["name"] for c in domain_cfg["categories"]]
    support_cats = [c for c in categories if "support" in c.lower() or "maint" in c.lower() or "insur" in c.lower()]
    addon_item = next(
        (it.id for it in items if it.category in support_cats),
        items[-1].id,
    )
    qty_floor_item = items[0].id
    high_bucket = 5000 if domain_cfg["domain"] != "machinery" else 15000

    hidden_policies = {
        "domain": domain_cfg["domain"],
        "apply_probability": 0.9,
        "policies": [
            {
                "id": "HP-01",
                "description": f"If segment == enterprise and subtotal >= {high_bucket}, add {addon_item}",
                "condition": {"segment": "enterprise", "min_subtotal": high_bucket},
                "action": {"type": "add_item", "item_id": addon_item, "qty": 1},
            },
            {
                "id": "HP-02",
                "description": f"If {qty_floor_item} qty < 2 for smb/enterprise, set qty to 2",
                "condition": {"segment_in": ["smb", "enterprise"], "item_id": qty_floor_item, "max_qty": 1},
                "action": {"type": "set_qty", "item_id": qty_floor_item, "qty": 2},
            },
            {
                "id": "HP-03",
                "description": "Cap order discount at 5% for segment == startup",
                "condition": {"segment": "startup"},
                "action": {"type": "cap_discount", "max_pct": "5.0"},
            },
            {
                "id": "HP-04",
                "description": f"If deadline_days <= 5, ensure rush surcharge >= 12%",
                "condition": {"max_deadline_days": 5},
                "action": {"type": "set_surcharge", "pct": "12.0"},
            },
            {
                "id": "HP-05",
                "description": "Enterprise orders get Net-45 payment term clause",
                "condition": {"segment": "enterprise"},
                "action": {"type": "add_term", "clause_id": "CL-02"},
            },
            {
                "id": "HP-06",
                "description": "Startup orders require upfront deposit clause",
                "condition": {"segment": "startup"},
                "action": {"type": "add_term", "clause_id": "CL-03"},
            },
            {
                "id": "HP-07",
                "description": f"Maintain category margin floor >= 0.20 on {categories[0]}",
                "condition": {"category": categories[0]},
                "action": {"type": "margin_floor", "floor": "0.20"},
            },
        ],
    }

    buyer_profiles = {
        "domain": domain_cfg["domain"],
        "segments": {
            "startup": {
                "reservation_ratio": 1.05,
                "price_weight": -2.5,
                "scope_weight": 1.2,
                "deadline_weight": 1.0,
            },
            "smb": {
                "reservation_ratio": 1.15,
                "price_weight": -2.0,
                "scope_weight": 1.5,
                "deadline_weight": 1.2,
            },
            "enterprise": {
                "reservation_ratio": 1.30,
                "price_weight": -1.2,
                "scope_weight": 2.2,
                "deadline_weight": 1.8,
            },
        },
    }

    (sim_dir / "hidden_policies.yaml").write_text(
        yaml.safe_dump(hidden_policies, sort_keys=False), encoding="utf-8"
    )
    (sim_dir / "buyer_profiles.yaml").write_text(
        yaml.safe_dump(buyer_profiles, sort_keys=False), encoding="utf-8"
    )


def generate_domain_catalog(domain_name: str, client: LLMClient, seed: int) -> None:
    cfg_path = Path("config/domains") / f"{domain_name}.yaml"
    domain_cfg = yaml.safe_load(cfg_path.read_text(encoding="utf-8"))
    rng = random.Random(seed + hash(domain_name) % 10000)

    prefix = domain_cfg["id_prefix"]
    items: list[Item] = []
    near_dup_groups = 0

    for cat in domain_cfg["categories"]:
        gen_items = _generate_category_items(client, domain_name, cat)
        code = cat["code"]
        mu = float(cat["price_mu"])
        sigma = float(cat["price_sigma"])
        min_choices = cat["min_qty_choices"]
        max_choices = cat["max_qty_choices"]

        cat_has_dup = any(g.near_dup_pair for g in gen_items)
        if cat_has_dup:
            near_dup_groups += 1

        for idx, g in enumerate(gen_items, start=1):
            raw_price = math.exp(rng.gauss(mu, sigma))
            unit_price = _q(max(10.0, raw_price))
            margin = rng.uniform(0.18, 0.45)
            unit_cost = (unit_price * Decimal(str(1.0 - margin))).quantize(
                Decimal("0.01"), rounding=ROUND_HALF_UP
            )
            min_q = int(rng.choice(min_choices))
            max_q_raw = rng.choice(max_choices)
            max_q = int(max_q_raw) if max_q_raw is not None else None
            if max_q is not None and max_q < min_q:
                max_q = min_q + 5

            items.append(
                Item(
                    id=f"{prefix}-{code}-{idx:03d}",
                    name=g.name,
                    description=g.description,
                    category=cat["name"],
                    unit=cat["unit"],
                    unit_price=unit_price,
                    unit_cost=unit_cost,
                    min_qty=min_q,
                    max_qty=max_q,
                    tags=g.tags,
                    aliases=g.aliases,
                    tax_class=cat["tax_class"],
                )
            )

    targets = domain_cfg["targets"]
    relations, tier_rules = _build_relations_and_tiers(items, targets, rng)
    clauses = _generate_clauses(
        client, domain_name, items, int(targets.get("clauses", 12)), rng
    )

    tax_rules = [TaxRule.model_validate(t) for t in domain_cfg["tax_rules"]]
    discount_rules = [DiscountRule.model_validate(d) for d in domain_cfg["discount_rules"]]

    spec = DomainSpec(
        domain=domain_name,
        currency=domain_cfg["currency"],
        items=items,
        relations=relations,
        tier_rules=tier_rules,
        discount_rules=discount_rules,
        tax_rules=tax_rules,
        clauses=clauses,
        max_order_discount_pct=Decimal(str(domain_cfg["max_order_discount_pct"])),
        rush_deadline_days=int(domain_cfg["rush_deadline_days"]),
        rush_surcharge_pct=Decimal(str(domain_cfg["rush_surcharge_pct"])),
        margin_floor=Decimal(str(domain_cfg["margin_floor"])),
    )

    graph = build_graph(spec)
    validate_graph(graph)

    out_dir = Path("data/synthetic") / domain_name
    out_dir.mkdir(parents=True, exist_ok=True)
    dumped = spec.model_dump(mode="json")

    (out_dir / "catalog.json").write_text(
        json.dumps(dumped["items"], indent=2), encoding="utf-8"
    )
    (out_dir / "relations.json").write_text(
        json.dumps(dumped["relations"], indent=2), encoding="utf-8"
    )
    (out_dir / "clauses.json").write_text(
        json.dumps(dumped["clauses"], indent=2), encoding="utf-8"
    )
    rules_payload = {
        "currency": dumped["currency"],
        "tier_rules": dumped["tier_rules"],
        "discount_rules": dumped["discount_rules"],
        "tax_rules": dumped["tax_rules"],
        "max_order_discount_pct": dumped["max_order_discount_pct"],
        "rush_deadline_days": dumped["rush_deadline_days"],
        "rush_surcharge_pct": dumped["rush_surcharge_pct"],
        "margin_floor": dumped["margin_floor"],
    }
    (out_dir / "rules.json").write_text(
        json.dumps(rules_payload, indent=2), encoding="utf-8"
    )

    _write_sim_files(out_dir / "sim", domain_cfg, items, rng)
    (out_dir / "catalog_manifest.json").write_text(
        json.dumps(
            {
                "domain": domain_name,
                "provider": client.settings.env.llm_provider,
                "model": client.settings.env.llm_model,
                "seed": seed,
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    logger.info(
        "Generated %s: %d items, %d relations, %d tiers, %d clauses (near_dup_cats=%d)",
        domain_name,
        len(items),
        len(relations),
        len(tier_rules),
        len(clauses),
        near_dup_groups,
    )


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate synthetic domain catalogs.")
    parser.add_argument(
        "--domain",
        default="all",
        help="Domain name (it_agency, machinery, events) or 'all'",
    )
    args = parser.parse_args()

    settings = load_settings()
    set_seed(settings.seed)
    client = LLMClient(settings)
    domains = (
        ["it_agency", "machinery", "events"]
        if args.domain == "all"
        else [args.domain]
    )
    try:
        for d in domains:
            generate_domain_catalog(d, client, settings.seed)
    finally:
        client.close()
    print(f"Counters: {client.counters.model_dump()}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
