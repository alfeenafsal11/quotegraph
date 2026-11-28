"""Deterministic Decimal pricing engine (Appendix B + D-003)."""

from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP

from quotegraph.core.schema import (
    DiscountRule,
    DomainSpec,
    Item,
    OrderContext,
    Quote,
    QuoteLine,
    Resolution,
    TierRule,
)

TWO_PLACES = Decimal("0.01")
FOUR_PLACES = Decimal("0.0001")
HUNDRED = Decimal("100")


def _q(val: Decimal) -> Decimal:
    return val.quantize(TWO_PLACES, rounding=ROUND_HALF_UP)


def _allocate_cents(
    total_amount: Decimal,
    weights: list[tuple[str, Decimal]],
) -> dict[str, Decimal]:
    """Pro-rate total_amount across items in cents by largest remainder (ties by item_id)."""
    total_cents = int((total_amount * HUNDRED).to_integral_value(rounding=ROUND_HALF_UP))
    if total_cents == 0 or not weights:
        return {item_id: Decimal("0.00") for item_id, _ in weights}

    total_weight = sum(w for _, w in weights)
    if total_weight <= 0:
        return {item_id: Decimal("0.00") for item_id, _ in weights}

    floors: dict[str, int] = {}
    remainders: list[tuple[Decimal, str]] = []
    for item_id, weight in weights:
        exact = Decimal(total_cents) * weight / total_weight
        floor_c = int(exact)
        floors[item_id] = floor_c
        remainders.append((exact - Decimal(floor_c), item_id))

    leftover = total_cents - sum(floors.values())
    remainders.sort(key=lambda pair: (-pair[0], pair[1]))
    for i in range(leftover):
        _, win_id = remainders[i]
        floors[win_id] += 1

    return {
        item_id: (Decimal(cents) / HUNDRED).quantize(TWO_PLACES)
        for item_id, cents in floors.items()
    }


def _find_tier_pct(item: Item, qty: int, tier_rules: list[TierRule]) -> tuple[Decimal, str]:
    item_rule = next((r for r in tier_rules if r.item_id == item.id), None)
    rule = item_rule or next(
        (r for r in tier_rules if r.item_id is None and r.category == item.category),
        None,
    )
    if rule is None:
        return Decimal("0"), "none"

    matched_pct = Decimal("0")
    for min_q, pct in rule.brackets:
        if qty >= min_q:
            matched_pct = pct
    source = "item" if item_rule is not None else f"category:{item.category}"
    return matched_pct, source


def _eligible_order_discount_pct(
    spec: DomainSpec,
    order_ctx: OrderContext,
    subtotal: Decimal,
) -> tuple[Decimal, list[str]]:
    eligible: list[DiscountRule] = []
    for rule in spec.discount_rules:
        if rule.kind not in {"early_sign", "loyalty"}:
            continue
        if rule.kind == "early_sign" and not order_ctx.early_sign:
            continue
        if rule.kind == "loyalty" and not order_ctx.loyalty:
            continue
        seg = rule.conditions.get("segment")
        if seg is not None and seg != order_ctx.segment:
            continue
        min_sub = rule.conditions.get("min_subtotal")
        if min_sub is not None and subtotal < Decimal(str(min_sub)):
            continue
        eligible.append(rule)

    raw_sum = sum((r.pct for r in eligible), Decimal("0"))
    capped = min(raw_sum, spec.max_order_discount_pct)
    rule_ids = [r.id for r in eligible]
    return capped, rule_ids


def price(
    resolution: Resolution,
    order_ctx: OrderContext,
    spec: DomainSpec,
) -> Quote:
    """Compute a deterministic Quote from a Resolution, OrderContext, and DomainSpec."""
    items_by_id = {item.id: item for item in spec.items}
    tax_by_class = {tr.tax_class: tr.rate_pct for tr in spec.tax_rules}
    present_ids = set(resolution.final_items)

    # Active bundle discounts: max pct per item across active BUNDLES_WITH pairs
    bundle_pct_by_item: dict[str, Decimal] = {}
    for rel in spec.relations:
        if (
            rel.type == "BUNDLES_WITH"
            and rel.bundle_discount_pct is not None
            and rel.src in present_ids
            and rel.dst in present_ids
        ):
            for member in (rel.src, rel.dst):
                prev = bundle_pct_by_item.get(member, Decimal("0"))
                if rel.bundle_discount_pct > prev:
                    bundle_pct_by_item[member] = rel.bundle_discount_pct

    # Steps 1-3 in full Decimal precision, then quantize each line after bundle step
    pre_lines: list[dict] = []
    for item_id in sorted(resolution.final_items):
        qty = resolution.final_items[item_id]
        item = items_by_id[item_id]
        trace: list[str] = []

        line_base = Decimal(qty) * item.unit_price
        trace.append(f"base: {qty} * {item.unit_price} = {line_base}")

        tier_pct, tier_src = _find_tier_pct(item, qty, spec.tier_rules)
        line_after_tier = line_base * (HUNDRED - tier_pct) / HUNDRED
        if tier_pct > 0:
            trace.append(f"tier({tier_src}): -{tier_pct}% -> {line_after_tier}")

        bundle_pct = bundle_pct_by_item.get(item_id, Decimal("0"))
        line_after_bundle_raw = line_after_tier * (HUNDRED - bundle_pct) / HUNDRED
        line_after_bundle = _q(line_after_bundle_raw)
        if bundle_pct > 0:
            trace.append(
                f"bundle: -{bundle_pct}% -> {line_after_bundle_raw} (quantized {line_after_bundle})"
            )
        else:
            trace.append(f"after_bundle: {line_after_bundle}")

        pre_lines.append(
            {
                "item": item,
                "qty": qty,
                "line_base": _q(line_base),
                "tier_pct": tier_pct,
                "line_after_tier": _q(line_after_tier),
                "bundle_pct": bundle_pct,
                "line_after_bundle": line_after_bundle,
                "trace": trace,
            }
        )

    subtotal = sum((pl["line_after_bundle"] for pl in pre_lines), Decimal("0.00"))

    # Step 4: Order-level discount
    capped_disc_pct, disc_ids = _eligible_order_discount_pct(spec, order_ctx, subtotal)
    order_discount_total = _q(subtotal * capped_disc_pct / HUNDRED)
    disc_alloc = _allocate_cents(
        order_discount_total,
        [(pl["item"].id, pl["line_after_bundle"]) for pl in pre_lines],
    )

    # Step 5: Rush surcharge on discounted subtotal
    is_rush = (
        order_ctx.deadline_days is not None
        and order_ctx.deadline_days < spec.rush_deadline_days
    )
    rush_pct = spec.rush_surcharge_pct if is_rush else Decimal("0")
    discounted_subtotal = subtotal - order_discount_total
    surcharge_total = _q(discounted_subtotal * rush_pct / HUNDRED)
    surcharge_alloc = _allocate_cents(
        surcharge_total,
        [
            (pl["item"].id, pl["line_after_bundle"] - disc_alloc[pl["item"].id])
            for pl in pre_lines
        ],
    )

    # Steps 6-7: Line net, tax per line, line total
    quote_lines: list[QuoteLine] = []
    for pl in pre_lines:
        item = pl["item"]
        alloc_disc = disc_alloc[item.id]
        alloc_sur = surcharge_alloc[item.id]
        line_net = pl["line_after_bundle"] - alloc_disc + alloc_sur
        tax_rate = tax_by_class.get(item.tax_class, Decimal("0"))
        tax_amount = _q(line_net * tax_rate / HUNDRED)
        line_total = line_net + tax_amount

        trace = list(pl["trace"])
        if alloc_disc > 0:
            trace.append(
                f"order_discount({','.join(disc_ids)} @ {capped_disc_pct}%): -{alloc_disc}"
            )
        if alloc_sur > 0:
            trace.append(f"rush_surcharge({rush_pct}%): +{alloc_sur}")
        trace.append(f"net={line_net}, tax({item.tax_class} {tax_rate}%)={tax_amount}, total={line_total}")

        quote_lines.append(
            QuoteLine(
                item_id=item.id,
                name=item.name,
                qty=pl["qty"],
                unit_price=item.unit_price,
                unit_cost=item.unit_cost,
                tax_class=item.tax_class,
                line_base=pl["line_base"],
                tier_discount_pct=pl["tier_pct"],
                line_after_tier=pl["line_after_tier"],
                bundle_discount_pct=pl["bundle_pct"],
                line_after_bundle=pl["line_after_bundle"],
                allocated_order_discount=alloc_disc,
                allocated_surcharge=alloc_sur,
                line_net=line_net,
                tax_rate_pct=tax_rate,
                tax_amount=tax_amount,
                line_total=line_total,
                trace=trace,
            )
        )

    # Step 8: Totals and margin
    net_revenue = sum((ln.line_net for ln in quote_lines), Decimal("0.00"))
    tax_total = sum((ln.tax_amount for ln in quote_lines), Decimal("0.00"))
    total = sum((ln.line_total for ln in quote_lines), Decimal("0.00"))
    total_cost = _q(
        sum((Decimal(ln.qty) * ln.unit_cost for ln in quote_lines), Decimal("0.00"))
    )
    if net_revenue > 0:
        margin = ((net_revenue - total_cost) / net_revenue).quantize(
            FOUR_PLACES, rounding=ROUND_HALF_UP
        )
    else:
        margin = Decimal("0.0000")

    below_floor = margin < spec.margin_floor
    status = (
        "needs_review"
        if (resolution.status == "needs_review" or below_floor)
        else "ready"
    )

    return Quote(
        currency=order_ctx.currency or spec.currency,
        lines=quote_lines,
        subtotal=subtotal,
        order_discount_total=order_discount_total,
        surcharge_total=surcharge_total,
        net_revenue=net_revenue,
        tax_total=tax_total,
        total=total,
        total_cost=total_cost,
        margin=margin,
        below_floor=below_floor,
        status=status,
    )
