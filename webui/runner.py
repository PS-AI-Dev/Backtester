"""Backtest run executor — spawned by the runs API as a subprocess.

    python -m webui.runner <run_dir>

Reads ``<run_dir>/config.json``, executes the configured strategy month by
month (the engine loads a window's option ticks into memory, so long spans
are chunked; each chunk's window extends into the next month's first week so
a last-day or holiday-shifted expiry can settle, and entries are confined to
the chunk's own month by the strategy contract). Writes, into the run dir:

- ``progress.json`` — atomically replaced after every month (the API polls it)
- ``monthly_summary.csv`` — one row per completed month
- ``equity.csv`` — daily-close equity curve, appended per month
- ``trades.csv`` — every closed trade
- ``results.json`` — final stats

Everything is file-based so runs survive UI restarts and cancel = kill.
"""

import calendar
import json
import os
import sys
from datetime import date, datetime
from pathlib import Path

import duckdb
import pandas as pd

from backtester.data.repository import DuckDBRepository
from backtester.engine.backtest import BacktestEngine
from backtester.engine.margin import TieredMarginModel
from backtester.reference.lot_size import LotSizeTable
from webui.strategy_contract import MonthContext, load_strategy_module, safe_strategy_path


def month_range(first: tuple[int, int], last: tuple[int, int]):
    year, month = first
    while (year, month) <= last:
        yield year, month
        year, month = (year + 1, 1) if month == 12 else (year, month + 1)


def monthly_expiry(store: Path, symbol: str, year: int, month: int) -> date | None:
    """The month's final listed expiry, from the data itself."""
    last_day = date(year, month, calendar.monthrange(year, month)[1])
    glob = (store / "option_ticks" / f"year={year}" / f"month={month:02d}" / f"*_{symbol}.parquet")
    if not list(glob.parent.glob(glob.name)):
        return None
    row = duckdb.execute(
        f"select max(expiry) from read_parquet('{glob.as_posix()}') "
        f"where underlying = ? and expiry <= ?",
        [symbol, last_day],
    ).fetchone()
    return row[0] if row and row[0] else None


def _write_json(path: Path, payload: dict) -> None:
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(payload, default=str), encoding="utf-8")
    tmp.replace(path)


class Runner:
    def __init__(self, run_dir: Path) -> None:
        self.run_dir = run_dir
        self.config = json.loads((run_dir / "config.json").read_text(encoding="utf-8"))
        self.months = list(
            month_range(
                tuple(int(x) for x in self.config["start_month"].split("-")),
                tuple(int(x) for x in self.config["end_month"].split("-")),
            )
        )

    def _progress(self, status: str, done: int, **extra) -> None:
        _write_json(
            self.run_dir / "progress.json",
            {
                "status": status,
                "pid": os.getpid(),
                "months_total": len(self.months),
                "months_done": done,
                "updated": datetime.now().isoformat(timespec="seconds"),
                **extra,
            },
        )

    def run(self) -> int:
        try:
            self._execute()
            return 0
        except Exception as exc:  # noqa: BLE001 — reported via progress.json
            self._progress("failed", -1, error=f"{type(exc).__name__}: {exc}")
            return 1

    def _execute(self) -> None:
        cfg = self.config
        store = Path(cfg["store"])
        symbol = cfg["symbol"]
        module = load_strategy_module(
            safe_strategy_path(Path(cfg["strategies_dir"]), cfg["strategy_file"])
        )
        engine = BacktestEngine(
            DuckDBRepository(store),
            TieredMarginModel(naked_rate=float(cfg["naked_margin_rate"])),
            LotSizeTable.with_current_defaults(),
            cost_rate=float(cfg["cost_rate"]),
        )
        cash = float(cfg["initial_cash"])
        self._progress("running", 0)

        summary_rows, trade_rows, daily_parts = [], [], []
        for i, (year, month) in enumerate(self.months, 1):
            expiry = monthly_expiry(store, symbol, year, month)
            if expiry is None:
                raise RuntimeError(f"no option data in store for {symbol} {year}-{month:02d}")
            next_y, next_m = (year + 1, 1) if month == 12 else (year, month + 1)
            result = engine.run(
                module.create(cfg["strategy_params"], MonthContext(year, month, symbol, expiry)),
                symbol,
                start=datetime(year, month, 1, 9, 0),
                end=datetime(next_y, next_m, 7, 15, 31),
                initial_cash=cash,
            )
            if result.portfolio.open_positions:
                raise RuntimeError(
                    f"{year}-{month:02d}: strategy still holds a position at the chunk "
                    f"boundary — UI-run strategies must be flat by month end"
                )
            month_pnl = result.final_equity - cash
            cash = result.final_equity
            curve = result.equity_curve[result.equity_curve.index.month == month]
            daily_parts.append(curve.resample("D").last().dropna())
            for trade in result.portfolio.closed_trades:
                legs = "; ".join(
                    f"{leg.direction.value} {leg.quantity}x {leg.contract.underlying} "
                    f"{leg.contract.expiry} {leg.contract.strike:g} {leg.contract.option_type.value}"
                    for leg in trade.position.legs
                )
                trade_rows.append(
                    {
                        "month": f"{year}-{month:02d}",
                        "legs": legs,
                        "opened_at": trade.position.opened_at.isoformat(),
                        "closed_at": trade.closed_at.isoformat(),
                        "entry_cash_flow": round(trade.position.entry_cash_flow, 2),
                        "exit_cash_flow": round(trade.exit_cash_flow, 2),
                        "realized_pnl": round(trade.realized_pnl, 2),
                    }
                )
            summary_rows.append(
                {
                    "month": f"{year}-{month:02d}",
                    "expiry": str(expiry),
                    "trades": len(result.portfolio.closed_trades),
                    "rejections": len(result.rejections),
                    "month_pnl": round(month_pnl, 2),
                    "end_equity": round(cash, 2),
                }
            )
            pd.DataFrame(summary_rows).to_csv(self.run_dir / "monthly_summary.csv", index=False)
            pd.concat(daily_parts).rename("equity").to_frame().to_csv(self.run_dir / "equity.csv")
            trade_columns = [
                "month", "legs", "opened_at", "closed_at",
                "entry_cash_flow", "exit_cash_flow", "realized_pnl",
            ]
            pd.DataFrame(trade_rows, columns=trade_columns).to_csv(
                self.run_dir / "trades.csv", index=False
            )
            self._progress(
                "running", i, month=f"{year}-{month:02d}", equity=round(cash, 2),
                month_pnl=round(month_pnl, 2),
            )

        self._finalize(pd.concat(daily_parts), pd.DataFrame(summary_rows), float(cfg["initial_cash"]))
        self._progress("done", len(self.months), equity=round(cash, 2))

    def _finalize(self, daily: pd.Series, summary: pd.DataFrame, initial: float) -> None:
        peak = daily.cummax()
        drawdown = peak - daily
        years = max((daily.index[-1] - daily.index[0]).days / 365.25, 1 / 365.25)
        final = float(daily.iloc[-1])
        _write_json(
            self.run_dir / "results.json",
            {
                "initial": initial,
                "final": round(final, 2),
                "total_pnl": round(final - initial, 2),
                "total_return_pct": round((final / initial - 1) * 100, 2),
                "cagr_pct": round(((final / initial) ** (1 / years) - 1) * 100, 2),
                "max_dd": round(float(drawdown.max()), 2),
                "max_dd_pct": round(float((drawdown / peak).max()) * 100, 1),
                "trough": str(drawdown.idxmax().date()),
                "years": round(years, 1),
                "months": len(summary),
                "months_traded": int((summary["trades"] > 0).sum()),
                "win_rate": round(float((summary["month_pnl"] > 0).mean()) * 100),
                "best": round(float(summary["month_pnl"].max()), 2),
                "worst": round(float(summary["month_pnl"].min()), 2),
                "rejections": int(summary["rejections"].sum()),
            },
        )


def main() -> int:
    return Runner(Path(sys.argv[1])).run()


if __name__ == "__main__":
    sys.exit(main())
