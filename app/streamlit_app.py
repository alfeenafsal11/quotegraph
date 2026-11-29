"""Minimal Streamlit HITL UI (P7): upload -> needs -> quote editor -> approve -> PDF/email."""

from __future__ import annotations

import sys
from datetime import datetime, timezone
from pathlib import Path

_SRC = Path(__file__).resolve().parents[1] / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

import streamlit as st

from quotegraph.core.config import load_settings
from quotegraph.core.schema import Episode, Needs, OrderContext
from quotegraph.ingest.parser import parse, parse_text
from quotegraph.kg.builder import build_graph, load_domain
from quotegraph.kg.resolver import resolve
from quotegraph.memory.episodes import EpisodeStore, compute_context_tags, compute_edit_ops
from quotegraph.pricing.engine import price
from quotegraph.pricing.pdf_export import render_quote_pdf


def main() -> None:
    st.set_page_config(page_title="QuoteGraph HITL", layout="wide")
    st.title("QuoteGraph — Human-in-the-Loop Quotation Workbench")

    settings = load_settings(env_path=None)
    domain = st.sidebar.selectbox("Domain", ["it_agency", "machinery", "events"])
    dom_dir = Path("data/synthetic") / domain
    if not dom_dir.exists():
        st.warning(f"Domain directory {dom_dir} not found.")
        return

    spec = load_domain(dom_dir)
    graph = build_graph(spec)

    uploaded = st.file_uploader("Upload client request (.txt, .eml, .pdf)", type=["txt", "eml", "pdf"])
    raw_text = st.text_area("Or paste client request text", height=120)

    if uploaded is not None:
        tmp = Path("data/stores") / f"upload_{uploaded.name}"
        tmp.parent.mkdir(parents=True, exist_ok=True)
        tmp.write_bytes(uploaded.getvalue())
        parsed = parse(tmp)
    else:
        parsed = parse_text(raw_text or "Sample request")

    st.subheader("1. Parsed Document")
    st.text(parsed.text_md[:1000])

    st.subheader("2. Live Selection & Deterministic Pricing")
    item_ids = [it.id for it in spec.items]
    chosen_ids = st.multiselect("Select catalog items", item_ids, default=item_ids[:1])
    selection: dict[str, int] = {}
    for iid in chosen_ids:
        selection[iid] = st.number_input(f"Qty for {iid}", min_value=1, max_value=500, value=1)

    seg = st.selectbox("Segment", ["startup", "smb", "enterprise"], index=1)
    dl = st.number_input("Deadline (days)", min_value=1, max_value=90, value=14)
    early = st.checkbox("Early sign discount", value=False)

    if selection:
        res = resolve(selection, graph)
        ctx = OrderContext(segment=seg, deadline_days=int(dl), early_sign=early, currency=spec.currency)
        quote = price(res, ctx, spec)
        st.json(quote.model_dump(mode="json"))

        if st.button("Approve & Log Episode"):
            ep_store = EpisodeStore(settings.memory.episodes_db_path)
            ep = Episode(
                id=f"EP-UI-{datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S')}",
                domain=domain,
                request_id="UI-MANUAL",
                needs=Needs(segment_guess=seg, deadline_days=int(dl)),
                context_tags=compute_context_tags(Needs(), quote, ctx),
                draft_quote=quote,
                approved_quote=quote,
                edit_ops=compute_edit_ops(quote, quote),
                outcome="Won",
                ts=datetime.now(timezone.utc).isoformat(),
            )
            ep_store.save(ep)
            ep_store.close()
            pdf_out = render_quote_pdf(quote, None, spec.clauses[:2], Path("data/stores/ui_quote.pdf"))
            st.success(f"Episode logged! PDF rendered at {pdf_out}")


if __name__ == "__main__":
    main()
