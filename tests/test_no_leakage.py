"""Ensure runtime code outside simulation/ and scripts/eval_* never reads sim/."""

from __future__ import annotations

import re
from pathlib import Path

FORBIDDEN_PATTERNS = [
    re.compile(r"""['"/\\]sim['"/\\]"""),
    re.compile(r"\bhidden_policies\b"),
    re.compile(r"\bbuyer_profiles\b"),
]


def test_no_sim_leakage_in_runtime_code() -> None:
    src_root = Path("src/quotegraph")
    scripts_root = Path("scripts")

    checked_files: list[Path] = []
    for py_file in src_root.rglob("*.py"):
        if "simulation" in py_file.parts:
            continue
        checked_files.append(py_file)

    for py_file in scripts_root.rglob("*.py"):
        if py_file.name.startswith("eval_") or py_file.name.startswith("generate_"):
            continue
        checked_files.append(py_file)

    assert len(checked_files) > 0
    violations: list[str] = []
    for fpath in checked_files:
        content = fpath.read_text(encoding="utf-8")
        for pat in FORBIDDEN_PATTERNS:
            if pat.search(content):
                violations.append(f"{fpath}: matched {pat.pattern}")

    assert not violations, "Sim leakage detected:\n" + "\n".join(violations)
