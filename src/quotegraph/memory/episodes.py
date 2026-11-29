"""SQLite episodic memory, deterministic edit_ops diff, and context_tags."""

from __future__ import annotations

import json
import sqlite3
from decimal import Decimal
from pathlib import Path

from quotegraph.core.schema import EditOp, Episode, Needs, OrderContext, Quote


def compute_edit_ops(draft: Quote, approved: Quote) -> list[EditOp]:
    """Compute typed edit operations transforming draft_quote into approved_quote."""
    ops: list[EditOp] = []
    d_lines = {ln.item_id: ln for ln in draft.lines}
    a_lines = {ln.item_id: ln for ln in approved.lines}

    for iid in sorted(set(a_lines) - set(d_lines)):
        ops.append(
            EditOp(op="ADD_ITEM", target=iid, old_value=None, new_value=a_lines[iid].qty)
        )
    for iid in sorted(set(d_lines) - set(a_lines)):
        ops.append(
            EditOp(op="REMOVE_ITEM", target=iid, old_value=d_lines[iid].qty, new_value=None)
        )
    for iid in sorted(set(d_lines) & set(a_lines)):
        if d_lines[iid].qty != a_lines[iid].qty:
            ops.append(
                EditOp(
                    op="SET_QTY",
                    target=iid,
                    old_value=d_lines[iid].qty,
                    new_value=a_lines[iid].qty,
                )
            )

    if draft.order_discount_total != approved.order_discount_total:
        ops.append(
            EditOp(
                op="SET_DISCOUNT",
                target="order_discount",
                old_value=str(draft.order_discount_total),
                new_value=str(approved.order_discount_total),
            )
        )
    if draft.surcharge_total != approved.surcharge_total:
        ops.append(
            EditOp(
                op="SET_SURCHARGE",
                target="surcharge",
                old_value=str(draft.surcharge_total),
                new_value=str(approved.surcharge_total),
            )
        )
    return ops


def compute_context_tags(
    needs: Needs,
    quote: Quote,
    order_ctx: OrderContext | None = None,
) -> dict[str, str]:
    """Compute deterministic context tags for episode/lesson matching."""
    segment = order_ctx.segment if order_ctx else (needs.segment_guess or "smb")
    sub = quote.subtotal
    if sub < Decimal("2000"):
        size_bucket = "small"
    elif sub < Decimal("10000"):
        size_bucket = "medium"
    else:
        size_bucket = "large"

    dl = order_ctx.deadline_days if order_ctx else needs.deadline_days
    if dl is not None and dl <= 5:
        deadline_bucket = "tight"
    elif dl is not None and dl <= 14:
        deadline_bucket = "normal"
    else:
        deadline_bucket = "flexible"

    return {
        "segment": segment,
        "size_bucket": size_bucket,
        "deadline_bucket": deadline_bucket,
    }


class EpisodeStore:
    """SQLite persistence for HITL episodes."""

    def __init__(self, db_path: Path | str = Path("data/stores/episodes.sqlite")) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(str(self.db_path))
        self._conn.execute(
            """
            CREATE TABLE IF NOT EXISTS episodes (
                id TEXT PRIMARY KEY,
                domain TEXT NOT NULL,
                request_id TEXT NOT NULL,
                ts TEXT NOT NULL,
                payload TEXT NOT NULL
            )
            """
        )
        self._conn.commit()

    def close(self) -> None:
        self._conn.close()

    def save(self, episode: Episode) -> None:
        self._conn.execute(
            "INSERT OR REPLACE INTO episodes (id, domain, request_id, ts, payload) VALUES (?, ?, ?, ?, ?)",
            (
                episode.id,
                episode.domain,
                episode.request_id,
                episode.ts,
                episode.model_dump_json(),
            ),
        )
        self._conn.commit()

    def get_recent(self, domain: str, limit: int = 20) -> list[Episode]:
        cur = self._conn.execute(
            "SELECT payload FROM episodes WHERE domain = ? ORDER BY rowid DESC LIMIT ?",
            (domain, limit),
        )
        return [Episode.model_validate_json(row[0]) for row in cur.fetchall()]

    def count(self, domain: str) -> int:
        cur = self._conn.execute(
            "SELECT COUNT(*) FROM episodes WHERE domain = ?", (domain,)
        )
        return int(cur.fetchone()[0])
