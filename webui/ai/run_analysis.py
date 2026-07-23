"""AI narrative report for a finished backtest run.

Condenses the run directory's artifacts (config, final stats, monthly
summary, extreme trades) into a prompt, asks for a markdown report, and
persists it as ``analysis.md`` beside the other run outputs so it survives
UI restarts like everything else.
"""

import json
from datetime import datetime
from pathlib import Path

import pandas as pd

from webui.ai.client import AIClient
from webui.ai.market_context import regime_context, trade_context
from webui.storequeries import StoreQueries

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
        "## Recommendations — concrete, testable changes, split into these",
        "subsections (omit a subsection entirely if it genuinely doesn't apply",
        "to this strategy; 1-3 bullets each):",
        "### Stop-loss / target",
        "### Strategy logic",
        "### Timeframe",
        "### Positional vs intraday",
        "",
        "Ground every claim in the numbers provided, including the market-context",
        "lines showing the underlying's actual price action around flagged trades",
        "and over the run's full window — use them to explain *why* a trade won or",
        "lost, not just restate its P&L. If the sample is too short to support a",
        "conclusion, say so rather than extrapolating. Do not invent data that is",
        "not in the input.",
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


def _trade_market_context(store: StoreQueries, symbol: str, trades: list[dict]) -> list[str]:
    lines = []
    for trade in trades:
        if "opened_at" not in trade or "closed_at" not in trade:
            continue
        line = trade_context(
            store, symbol,
            datetime.fromisoformat(trade["opened_at"]),
            datetime.fromisoformat(trade["closed_at"]),
        )
        if line:
            lines.append(line)
    return lines


def build_prompt(run_dir: Path, store: StoreQueries) -> str:
    config = json.loads((run_dir / "config.json").read_text(encoding="utf-8"))
    stats = json.loads((run_dir / "results.json").read_text(encoding="utf-8"))
    monthly = (run_dir / "monthly_summary.csv").read_text(encoding="utf-8")
    extreme_trades = _extreme_trades(run_dir)
    symbol = config.get("symbol")

    market_context = []
    if symbol:
        regime = regime_context(store, symbol, config["start_month"], config["end_month"])
        if regime:
            market_context.append(regime)
        market_context.extend(_trade_market_context(store, symbol, extreme_trades))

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
            json.dumps(extreme_trades, indent=2, default=str),
            "",
            "## Actual market context (real underlying price action)",
            "\n".join(market_context) if market_context else "(unavailable for this run)",
        ]
    )


def analyze_run(client: AIClient, run_dir: Path, store: StoreQueries) -> str:
    """Generates the report, writes ``analysis.md``, returns the markdown."""
    report = client.complete(system=_SYSTEM, prompt=build_prompt(run_dir, store))
    (run_dir / ANALYSIS_FILE).write_text(report, encoding="utf-8")
    return report
