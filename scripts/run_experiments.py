"""Unified resumable experiment runner (P9) with pre-run projection and exit-75 quota handling."""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
from pathlib import Path

_SRC = Path(__file__).resolve().parents[1] / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from quotegraph.core.config import load_settings

STAGE_SCRIPTS = {
    "E1": ("scripts.eval_extraction", 180, 770),
    "E3": ("scripts.eval_pipeline", 1560, 1200),
    "E4": ("scripts.eval_pipeline", 60, 1050),
    "E5": ("scripts.eval_learning", 2880, 1000),
    "E6": ("scripts.eval_negotiation", 180, 900),
}


def main() -> int:
    parser = argparse.ArgumentParser(description="Run QuoteGraph evaluation stage.")
    parser.add_argument(
        "--stage",
        required=True,
        choices=["E1", "E3", "E4", "E5", "E6"],
        help="Experiment stage to run",
    )
    parser.add_argument("--domain", default="all", help="Domain or 'all'")
    parser.add_argument("--n", type=int, default=None, help="Limit items per domain")
    parser.add_argument("--resume", action="store_true", default=True, help="Resume from disk cache")
    parser.add_argument("--env-file", default=None, help="Path to .env.<provider> file")
    parser.add_argument("--seed-mode", default="both", help="E3 seed mode (gold|e2e|both)")
    args = parser.parse_args()

    if args.env_file:
        os.environ["LLM_ENV_FILE"] = args.env_file

    settings = load_settings()
    module_name, est_calls, est_tok_per_call = STAGE_SCRIPTS[args.stage]
    if args.n is not None:
        est_calls = min(est_calls, args.n * 3)
    est_tokens = est_calls * est_tok_per_call
    cf_cap = settings.providers.get("cloudflare")
    is_cf = "cloudflare" in settings.env.openai_base_url.lower()
    if is_cf and cf_cap and cf_cap.daily_neurons_cap and cf_cap.neurons_per_call:
        proj_str = f"est_days_at_cap({cf_cap.daily_neurons_cap:,} neurons)={(est_calls * cf_cap.neurons_per_call) / cf_cap.daily_neurons_cap:.2f}"
    elif is_cf:
        proj_str = "est_days_at_cap=TBD (fill cloudflare neurons in config/settings.yaml)"
    else:
        groq_cap = settings.providers.get("groq")
        tpd_cap = groq_cap.tpd_cap if groq_cap and groq_cap.tpd_cap else 200_000
        proj_str = f"est_days_at_cap({tpd_cap:,} TPD)={est_tokens / max(1, tpd_cap):.2f}"

    print(
        f"[RUN {args.stage}] provider={settings.env.llm_provider} model={settings.env.llm_model} "
        f"env_file={os.getenv('LLM_ENV_FILE', '.env')}"
    )
    print(
        f"[PROJECTION] est_calls={est_calls:,} est_tokens={est_tokens:,} {proj_str}"
    )

    cmd = [sys.executable, "-m", module_name, "--domain", args.domain]
    if args.n is not None:
        cmd.extend(["--n", str(args.n)])
    if args.stage == "E4":
        cmd.append("--faithfulness-only")
    elif args.stage == "E3":
        cmd.extend(["--seed-mode", args.seed_mode])

    proc = subprocess.run(cmd, env=os.environ.copy())
    return proc.returncode


if __name__ == "__main__":
    sys.exit(main())
