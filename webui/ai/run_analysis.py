"""AI narrative report for a finished backtest run.

Condenses the run directory's artifacts (config, final stats, monthly
summary, extreme trades) into a prompt, asks for a markdown report, and
persists it as ``analysis.md`` beside the other run outputs so it survives
UI restarts like everything else.
"""

import json
from pathlib import Path

import pandas as pd

from webui.ai.client import AIClient

ANALYSIS_FILE = "analysis.md"

_SYSTEM = "\n".join(
    [
        "You are a quantitative analyst reviewing a NIFTY index-options backtest.",
        "All money amounts are INR. Write a markdown report with these sections:",
        "",
        "## Verdict — two or three sentences: is this strategy worth pursuing?",
        "## P&L drivers — where the profit and loss actually came from",
        "## Risk — drawdowns, losing streaks, tail months, margin pressure",
        "## Patterns — seasonality, regime sensitivity, anything systematic",
        "## Next experiments — 3-5 concrete parameter or rule changes to test",
        "",
        "Ground every claim in the numbers provided; quote the figures you use.",
        "If the sample is too short to support a conclusion, say so rather than",
        "extrapolating. Do not invent data that is not in the input.",
    ]
)


def _extreme_trades(run_dir: Path, count: int = 10) -> list[dict]:
    try:
        trades = pd.read_csv(run_dir / "trades.csv")
    except (FileNotFoundError, pd.errors.EmptyDataError):
        return []
    ranked = trades.sort_values("realized_pnl")
    return pd.concat([ranked.head(count), ranked.tail(count)]).drop_duplicates().to_dict(
        orient="records"
    )


def build_prompt(run_dir: Path) -> str:
    config = json.loads((run_dir / "config.json").read_text(encoding="utf-8"))
    stats = json.loads((run_dir / "results.json").read_text(encoding="utf-8"))
    monthly = (run_dir / "monthly_summary.csv").read_text(encoding="utf-8")
    return "\n".join(
        [
            "## Run configuration",
            json.dumps(config, indent=2, default=str),
            "",
            "## Final statistics",
            json.dumps(stats, indent=2, default=str),
            "",
            "## Monthly summary (CSV)",
            monthly,
            "",
            "## Largest winning and losing trades",
            json.dumps(_extreme_trades(run_dir), indent=2, default=str),
        ]
    )


def analyze_run(client: AIClient, run_dir: Path) -> str:
    """Generates the report, writes ``analysis.md``, returns the markdown."""
    report = client.complete(system=_SYSTEM, prompt=build_prompt(run_dir))
    (run_dir / ANALYSIS_FILE).write_text(report, encoding="utf-8")
    return report
