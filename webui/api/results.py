"""Results payload for a finished (or in-flight) run — the dashboard's data."""

import json
from pathlib import Path

import pandas as pd
from fastapi import APIRouter, HTTPException, Request

router = APIRouter(tags=["results"])


@router.get("/runs/{run_id}/results")
def results(request: Request, run_id: str) -> dict:
    run_dir: Path = request.app.state.settings.runs_dir / run_id
    equity_file = run_dir / "equity.csv"
    if not equity_file.exists():
        raise HTTPException(404, "no results yet for this run")

    daily = pd.read_csv(equity_file, index_col=0, parse_dates=True)["equity"]
    peak = daily.cummax()
    summary = pd.read_csv(run_dir / "monthly_summary.csv")
    trades_file = run_dir / "trades.csv"
    try:
        trades = pd.read_csv(trades_file).to_dict(orient="records")
    except (FileNotFoundError, pd.errors.EmptyDataError):
        trades = []
    results_file = run_dir / "results.json"
    stats = json.loads(results_file.read_text(encoding="utf-8")) if results_file.exists() else None

    return {
        "stats": stats,
        "daily": [[ts.strftime("%Y-%m-%d"), round(v, 2)] for ts, v in daily.items()],
        "drawdown": [[ts.strftime("%Y-%m-%d"), round(v - p, 2)] for (ts, v), p in zip(daily.items(), peak)],
        "monthly": summary.to_dict(orient="records"),
        "yearly": [
            {"year": year, "pnl": round(pnl, 2)}
            for year, pnl in summary.assign(year=summary["month"].str[:4])
            .groupby("year")["month_pnl"]
            .sum()
            .items()
        ],
        "trades": trades,
    }
