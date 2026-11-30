"""Streamlit HITL Workbench (P7): upload/sample -> pipeline -> evidence/conflicts -> edit -> approve -> PDF."""

from __future__ import annotations

import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

_SRC = Path(__file__).resolve().parents[1] / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

import streamlit as st

from quotegraph.core.config import load_settings
from quotegraph.core.llm_client import LLMClient, LLMResponseError
from quotegraph.core.schema import Needs, OrderContext, Episode
from quotegraph.ingest.parser import parse, parse_text
from quotegraph.kg.builder import build_graph, load_domain
from quotegraph.kg.resolver import resolve
from quotegraph.kg.subgraph import expand, to_context_text
from quotegraph.memory.episodes import EpisodeStore, compute_context_tags, compute_edit_ops
from quotegraph.pipeline import run_pipeline
from quotegraph.pricing.engine import price
from quotegraph.pricing.pdf_export import render_quote_pdf
from quotegraph.retrieval.embedder import SentenceTransformerEmbedder
from quotegraph.retrieval.index import DomainIndex
from quotegraph.retrieval.reranker import CrossEncoderReranker
from quotegraph.retrieval.retriever import Retriever


@st.cache_resource
def _load_domain_assets(domain: str):
    dom_dir = Path("data/synthetic") / domain
    spec = load_domain(dom_dir)
    graph = build_graph(spec)
    return spec, graph


@st.cache_resource
def _load_retriever(domain: str, emb_model: str, prefix: str, rerank_model: str, chroma_dir: str):
    spec, _ = _load_domain_assets(domain)
    embedder = SentenceTransformerEmbedder(emb_model, prefix)
    reranker = CrossEncoderReranker(rerank_model)
    idx = DomainIndex(spec, embedder=embedder, chroma_dir=Path(chroma_dir))
    return Retriever(idx, reranker=reranker)


def main() -> None:
    st.set_page_config(page_title="QuoteGraph HITL", layout="wide")
    st.title("QuoteGraph — Human-in-the-Loop Quotation Workbench")

    settings = load_settings()
    domain = st.sidebar.selectbox("Domain", ["it_agency", "machinery", "events"])
    dom_dir = Path("data/synthetic") / domain
    if not dom_dir.exists():
        st.error(f"Domain directory {dom_dir} not found.")
        return

    spec, graph = _load_domain_assets(domain)
    use_live_llm = st.sidebar.toggle(
        "Use Live LLM Pipeline (A4)",
        value=False,
        help="Uses LLM_ENV_FILE / .env when enabled; otherwise runs in offline deterministic/gold-seed mode.",
    )
    st.sidebar.caption(
        f"Env: `{os.getenv('LLM_ENV_FILE', '.env')}` | `{settings.env.llm_provider}/{settings.env.llm_model}`"
    )

    # Load rendered sample requests for quick demo selection
    req_path = dom_dir / "requests.jsonl"
    sample_reqs = []
    if req_path.exists():
        sample_reqs = [
            json.loads(ln)
            for ln in req_path.read_text(encoding="utf-8").splitlines()
            if ln.strip()
        ]
        sample_reqs = [r for r in sample_reqs if r.get("text")]

    st.subheader("1. Client Request Input")
    in_col1, in_col2 = st.columns([1, 2])
    with in_col1:
        sample_ids = ["(Manual / Upload)"] + [f"{r['id']} ({r['style']})" for r in sample_reqs[:25]]
        picked = st.selectbox("Load benchmark request", sample_ids)
        uploaded = st.file_uploader("Or upload (.txt, .eml, .pdf)", type=["txt", "eml", "pdf"])

    picked_rec = None
    if picked != "(Manual / Upload)":
        pid = picked.split(" ", 1)[0]
        picked_rec = next((r for r in sample_reqs if r["id"] == pid), None)

    with in_col2:
        default_text = picked_rec["text"] if picked_rec else "We need 3 backend sprints and 1 security audit within 10 days."
        raw_text = st.text_area("Request text", value=default_text, height=140)

    if uploaded is not None:
        tmp = Path("data/stores") / f"upload_{uploaded.name}"
        tmp.parent.mkdir(parents=True, exist_ok=True)
        tmp.write_bytes(uploaded.getvalue())
        parsed = parse(tmp)
    elif picked_rec and picked_rec.get("pdf") and (dom_dir / picked_rec["pdf"]).exists():
        parsed = parse(dom_dir / picked_rec["pdf"])
    else:
        parsed = parse_text(raw_text, source=picked_rec["id"] if picked_rec else "manual")

    if use_live_llm and st.button("Run Full A4 Pipeline (LLM + GraphRAG + Pricer + Writer)"):
        try:
            retriever = _load_retriever(
                domain,
                settings.retrieval.embedding_model,
                settings.retrieval.query_instruction_prefix,
                settings.retrieval.reranker_model,
                str(settings.memory.chroma_dir),
            )
            client = LLMClient(settings)
            ctx_init = OrderContext(
                segment=picked_rec["context"]["segment"] if picked_rec else "smb",
                deadline_days=picked_rec["context"].get("deadline_days") if picked_rec else 14,
                currency=spec.currency,
            )
            pipe_res = run_pipeline(
                parsed=parsed,
                spec=spec,
                graph=graph,
                retriever=retriever,
                client=client,
                order_ctx=ctx_init,
                arm="A4",
                seed_mode="e2e",
                run_writer=True,
            )
            client.close()
            st.session_state["pipe_res"] = pipe_res.model_dump(mode="json")
        except LLMResponseError as exc:
            st.error(f"LLM pipeline error: {exc}")

    pipe_data = st.session_state.get("pipe_res")
    default_sel = (
        pipe_data["selected_items"]
        if pipe_data and pipe_data.get("selected_items")
        else ({g["item_id"]: g["qty"] for g in picked_rec["gold"]["items"]} if picked_rec else {spec.items[0].id: 1})
    )

    st.subheader("2. Needs, Evidence & Live Quote Editor (Deterministic Python)")
    item_ids = [it.id for it in spec.items]
    chosen_ids = st.multiselect(
        "Selected catalog items (pre-closure)",
        item_ids,
        default=[i for i in default_sel if i in item_ids] or item_ids[:1],
    )
    selection: dict[str, int] = {}
    qty_cols = st.columns(min(4, max(1, len(chosen_ids))))
    for idx, iid in enumerate(chosen_ids):
        with qty_cols[idx % len(qty_cols)]:
            selection[iid] = int(
                st.number_input(
                    f"Qty ({iid})",
                    min_value=1,
                    max_value=500,
                    value=int(default_sel.get(iid, 1)),
                    key=f"qty_{domain}_{iid}",
                )
            )

    c1, c2, c3, c4 = st.columns(4)
    seg = c1.selectbox("Segment", ["startup", "smb", "enterprise"], index=1)
    dl = c2.number_input("Deadline (days)", min_value=1, max_value=90, value=14)
    early = c3.checkbox("Early sign", value=False)
    loyalty = c4.checkbox("Loyalty", value=False)

    if selection:
        res = resolve(selection, graph)
        ctx = OrderContext(
            segment=seg,
            deadline_days=int(dl),
            early_sign=early,
            loyalty=loyalty,
            currency=spec.currency,
        )
        quote = price(res, ctx, spec)

        m1, m2, m3, m4 = st.columns(4)
        m1.metric("Subtotal", f"{quote.currency} {quote.subtotal}")
        m2.metric("Grand Total", f"{quote.currency} {quote.total}")
        m3.metric("Margin", f"{float(quote.margin):.1%}")
        m4.metric("Status", quote.status)

        if res.conflicts:
            st.error(f"Exclusion Conflicts: {[c.model_dump() for c in res.conflicts]}")
        if res.violations:
            st.warning(f"Quantity Violations: {[v.model_dump() for v in res.violations]}")
        if res.added_because:
            st.info(f"Transitive Closure Provenance: {res.added_because}")

        with st.expander("Line Items & Pricing Audit Trace", expanded=True):
            st.dataframe(
                [
                    {
                        "item_id": ln.item_id,
                        "name": ln.name,
                        "qty": ln.qty,
                        "unit_price": str(ln.unit_price),
                        "line_net": str(ln.line_net),
                        "tax": str(ln.tax_amount),
                        "line_total": str(ln.line_total),
                        "trace": " | ".join(ln.trace),
                    }
                    for ln in quote.lines
                ],
                use_container_width=True,
            )

        with st.expander("2-Hop Knowledge Graph Context"):
            st.text(to_context_text(expand(graph, list(res.final_items), hops=2), max_tokens=600))

        if pipe_data and pipe_data.get("proposal"):
            prop = pipe_data["proposal"]
            with st.expander("Generated Proposal & Faithfulness Check"):
                st.write(f"**Subject:** {prop['subject']}")
                st.write(prop["email_body"])
                st.write(f"**Faithfulness OK:** `{pipe_data.get('faithfulness_ok')}`")

        if st.button("Approve, Log Episode & Export PDF"):
            draft_q = price(resolve(default_sel, graph), ctx, spec) if default_sel else quote
            ops = compute_edit_ops(draft_q, quote)
            ep_store = EpisodeStore(settings.memory.episodes_db_path)
            ep = Episode(
                id=f"EP-UI-{datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S')}",
                domain=domain,
                request_id=picked_rec["id"] if picked_rec else "UI-MANUAL",
                needs=Needs(segment_guess=seg, deadline_days=int(dl)),
                context_tags=compute_context_tags(Needs(), quote, ctx),
                draft_quote=draft_q,
                approved_quote=quote,
                edit_ops=ops,
                outcome="Won",
                ts=datetime.now(timezone.utc).isoformat(),
            )
            ep_store.save(ep)
            ep_store.close()
            pdf_out = render_quote_pdf(quote, None, spec.clauses[:3], Path("data/stores/ui_quote.pdf"))
            st.success(f"Logged episode `{ep.id}` ({len(ops)} edit_ops) and rendered PDF!")
            st.download_button(
                "Download Verified Proposal PDF",
                data=pdf_out.read_bytes(),
                file_name=f"quote_{domain}.pdf",
                mime="application/pdf",
            )


if __name__ == "__main__":
    main()
