"""Generate Markdown (.md), LaTeX (.tex) tables T1-T4 and figure F2 from reports/results/."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any


def _write_table(
    tbl_dir: Path,
    stem: str,
    title: str,
    headers: list[str],
    rows: list[list[str]],
) -> None:
    md_lines = [
        f"# {title}",
        "",
        "| " + " | ".join(headers) + " |",
        "| " + " | ".join(["---"] * len(headers)) + " |",
    ]
    for r in rows:
        md_lines.append("| " + " | ".join(r) + " |")
    (tbl_dir / f"{stem}.md").write_text("\n".join(md_lines) + "\n", encoding="utf-8")

    col_spec = "l" * len(headers)
    tex_lines = [
        "\\begin{table}[h]",
        "\\centering",
        f"\\caption{{{title}}}",
        f"\\begin{{tabular}}{{{col_spec}}}",
        "\\hline",
        " & ".join(headers) + " \\\\",
        "\\hline",
    ]
    for r in rows:
        esc = [c.replace("_", "\\_").replace("%", "\\%") for c in r]
        tex_lines.append(" & ".join(esc) + " \\\\")
    tex_lines.extend(["\\hline", "\\end{tabular}", "\\end{table}"])
    (tbl_dir / f"{stem}.tex").write_text("\n".join(tex_lines) + "\n", encoding="utf-8")


def generate_all_tables(
    res_dir: Path = Path("reports/results"),
    tbl_dir: Path = Path("reports/tables"),
    manifest_path: Path = Path("data/synthetic/MANIFEST.json"),
) -> list[Path]:
    tbl_dir.mkdir(parents=True, exist_ok=True)
    written: list[Path] = []

    # T1: Dataset stats from MANIFEST.json
    if manifest_path.exists():
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        domains = manifest.get("domains", {})
        if domains:
            rows = []
            for d, s in sorted(domains.items()):
                rows.append(
                    [
                        d,
                        str(s.get("items", 0)),
                        str(s.get("requires", 0)),
                        str(s.get("excludes_pairs", 0)),
                        str(s.get("bundles", 0)),
                        str(s.get("requests", 0)),
                        str(s.get("rendered_requests", s.get("requests", 0))),
                        str(s.get("depth_ge2", 0)),
                    ]
                )
            _write_table(
                tbl_dir,
                "T1_dataset_stats",
                "Dataset Statistics (QuoteGraph-Bench)",
                ["Domain", "Items", "REQUIRES", "EXCLUDES", "Bundles", "Requests", "Rendered", "Depth>=2"],
                rows,
            )
            written.extend([tbl_dir / "T1_dataset_stats.md", tbl_dir / "T1_dataset_stats.tex"])

    # T2: Retrieval ablation (E2)
    e2_files = sorted(res_dir.glob("E2_*.json"))
    if e2_files:
        rows = []
        for jf in e2_files:
            data = json.loads(jf.read_text(encoding="utf-8"))
            dom = data.get("domain", jf.stem)
            for arm, m in data.get("arms", {}).items():
                rows.append(
                    [
                        dom,
                        arm,
                        f"{m.get('recall@1', 0):.3f}",
                        f"{m.get('recall@3', 0):.3f}",
                        f"{m.get('recall@5', 0):.3f}",
                        f"{m.get('recall@10', 0):.3f}",
                        f"{m.get('mrr', 0):.3f}",
                        f"{m.get('ndcg@10', 0):.3f}",
                    ]
                )
        if rows:
            _write_table(
                tbl_dir,
                "T2_retrieval",
                "Retrieval Ablation (E2)",
                ["Domain", "Arm", "R@1", "R@3", "R@5", "R@10", "MRR", "nDCG@10"],
                rows,
            )
            written.extend([tbl_dir / "T2_retrieval.md", tbl_dir / "T2_retrieval.tex"])

    # T3: Pipeline ablation (E3) + F2 figure
    e3_files = sorted(res_dir.glob("E3_*.json"))
    if e3_files:
        rows = []
        depth_agg: dict[str, dict[str, list[float]]] = {}
        for jf in e3_files:
            data = json.loads(jf.read_text(encoding="utf-8"))
            dom = data.get("domain", jf.stem)
            mode = data.get("seed_mode", "gold")
            for arm, m in data.get("arms", {}).items():
                by_d = m.get("dep_recall_by_depth", {})
                rows.append(
                    [
                        dom,
                        mode,
                        arm,
                        f"{m.get('dep_recall', 0):.3f}",
                        f"{by_d.get('1', 0):.3f}/{by_d.get('2', 0):.3f}/{by_d.get('3', 0):.3f}",
                        str(m.get("silent_excl_violations", 0)),
                        f"{m.get('total_em', 0):.3f}",
                        f"{m.get('mape', 0):.3f}",
                    ]
                )
                if by_d:
                    depth_agg.setdefault(arm, {"1": [], "2": [], "3": []})
                    for dk in ("1", "2", "3"):
                        if dk in by_d:
                            depth_agg[arm][dk].append(float(by_d[dk]))

        if rows:
            _write_table(
                tbl_dir,
                "T3_pipeline",
                "End-to-End Pipeline Ablation (E3)",
                ["Domain", "Mode", "Arm", "DepRecall", "D1/D2/D3", "SilentExcl", "TotalEM", "MAPE"],
                rows,
            )
            written.extend([tbl_dir / "T3_pipeline.md", tbl_dir / "T3_pipeline.tex"])

        if depth_agg:
            import matplotlib

            matplotlib.use("Agg")
            import matplotlib.pyplot as plt

            fig, ax = plt.subplots(figsize=(6, 4))
            depths = ["1", "2", "3"]
            for arm in sorted(depth_agg):
                vals = [
                    sum(depth_agg[arm][d]) / max(1, len(depth_agg[arm][d]))
                    for d in depths
                ]
                ax.plot([1, 2, 3], vals, marker="o", label=arm)
            ax.set_xticks([1, 2, 3])
            ax.set_xlabel("Dependency Hop Depth")
            ax.set_ylabel("Dependency Recall")
            ax.set_ylim(0, 1.05)
            ax.set_title("Dependency Recall by Hop Depth (E3)")
            ax.legend()
            ax.grid(True, linestyle="--", alpha=0.4)
            fig_path = tbl_dir / "F2_dep_recall_by_depth.png"
            fig.tight_layout()
            fig.savefig(fig_path, dpi=150)
            plt.close(fig)
            written.append(fig_path)

    # T4: Faithfulness (E4)
    e4_path = res_dir / "E4_faithfulness.json"
    if e4_path.exists():
        e4_data: dict[str, Any] = json.loads(e4_path.read_text(encoding="utf-8"))
        rows = []
        for dom, m in sorted(e4_data.items()):
            rows.append(
                [
                    dom,
                    str(m.get("n", 0)),
                    f"{m.get('violation_rate_before', 0):.3f}",
                    f"{m.get('violation_rate_after', 0):.3f}",
                    f"{m.get('clause_citation_validity', 0):.3f}",
                    f"{m.get('section_coverage', 0):.3f}",
                ]
            )
        if rows:
            _write_table(
                tbl_dir,
                "T4_faithfulness",
                "Writer Numeric Faithfulness (E4)",
                ["Domain", "N", "ViolBefore", "ViolAfter", "ClauseValid", "SectionCov"],
                rows,
            )
            written.extend([tbl_dir / "T4_faithfulness.md", tbl_dir / "T4_faithfulness.tex"])

    return written


def main() -> int:
    written = generate_all_tables()
    print(f"Generated {len(written)} table/figure artifacts: {[str(p) for p in written]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
