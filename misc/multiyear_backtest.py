"""First real multi-year backtest: monthly short ATM straddle on NIFTY.

On each month's first trading day at/after 09:20, sell 1 lot of the ATM
straddle on that month's final expiry (derived from the data itself, so
holiday shifts and the 2025 expiry-day changes are handled for free), hold
to expiration, and let the settlement engine do the rest.

The engine loads a run window's option ticks into memory, so the 11-year
span runs as monthly chunks with equity carried forward. Each chunk's window
extends into the first week of the NEXT month: when the expiry falls on the
month's last traded day (31-Dec-2015) or on a holiday-shifted date
(29-Mar-2018), the engine settles on the next traded day, which must be
inside the window for the chunk to end flat. Entries are confined to the
chunk's own month, the stitched equity curve is trimmed to it, and the
post-settlement final equity carries into the next chunk. Each completed
month is checkpointed under ``misc/output/multiyear/`` and already-done
months are skipped on restart, so an interrupted run resumes where it left
off. Delete that directory for a fresh run.

    python misc/multiyear_backtest.py

Caveat (SPEC §11.2): lot sizes are today's for all of history (NIFTY 65), so
absolute P&L in early years is overstated by the lot-size ratio.
"""

import calendar
import time as clock
from datetime import date, datetime, time
from pathlib import Path
from typing import Optional, Sequence

import duckdb
import pandas as pd

from backtester.contracts.contract import OptionContract, OptionType
from backtester.data.repository import DuckDBRepository
from backtester.engine.backtest import BacktestEngine
from backtester.engine.margin import TieredMarginModel
from backtester.reference.lot_size import LotSizeTable
from backtester.strategy.base import MarketView, Strategy
from backtester.strategy.orders import Action, ComboOrder, Direction, LegOrder

STORE = Path(r"C:\Users\PYTra\Desktop\Projects\Trading_Master\ParquetStore")
OUTPUT = Path(__file__).resolve().parent / "output" / "multiyear"
SYMBOL = "NIFTY"
INITIAL_CASH = 500_000.0
QUANTITY = 1  # lots per leg
STRIKE_STEP = 50

FIRST_MONTH = (2015, 1)
LAST_MONTH = (2026, 4)


class MonthlyShortStraddle(Strategy):
    """Sells 1 ATM straddle on the given expiry, once, as early in the entry
    month as both legs can be priced; the engine settles it at expiry."""

    def __init__(self, expiry: date, quantity: int, entry_month: tuple[int, int]) -> None:
        self._expiry = expiry
        self._quantity = quantity
        self._entry_month = entry_month
        self._entered = False

    def on_bar(self, market: MarketView) -> Sequence[ComboOrder]:
        if (
            self._entered
            or (market.ts.year, market.ts.month) != self._entry_month
            or market.ts.time() < time(9, 20)
            or market.ts.date() >= self._expiry
        ):
            return []
        atm = round(market.spot(SYMBOL) / STRIKE_STEP) * STRIKE_STEP
        for offset in (0, STRIKE_STEP, -STRIKE_STEP, 2 * STRIKE_STEP, -2 * STRIKE_STEP):
            strike = float(atm + offset)
            call = OptionContract(SYMBOL, self._expiry, strike, OptionType.CALL)
            put = OptionContract(SYMBOL, self._expiry, strike, OptionType.PUT)
            if market.option_price(call) is not None and market.option_price(put) is not None:
                self._entered = True
                return [
                    ComboOrder(
                        Action.OPEN,
                        [
                            LegOrder(call, Direction.SHORT, self._quantity),
                            LegOrder(put, Direction.SHORT, self._quantity),
                        ],
                    )
                ]
        return []  # ATM neighbourhood not priced yet; retry next bar


def month_range(first: tuple[int, int], last: tuple[int, int]):
    year, month = first
    while (year, month) <= last:
        yield year, month
        year, month = (year + 1, 1) if month == 12 else (year, month + 1)


def monthly_expiry(year: int, month: int) -> Optional[date]:
    """The month's final listed expiry — the monthly contract's real expiry."""
    last_day = date(year, month, calendar.monthrange(year, month)[1])
    glob = (STORE / "option_ticks" / f"year={year}" / f"month={month:02d}" / "*_NIFTY.parquet")
    row = duckdb.execute(
        f"select max(expiry) from read_parquet('{glob.as_posix()}') "
        f"where underlying = '{SYMBOL}' and expiry <= DATE '{last_day}'"
    ).fetchone()
    return row[0] if row and row[0] else None


def run_month(engine: BacktestEngine, year: int, month: int, cash: float):
    expiry = monthly_expiry(year, month)
    if expiry is None:
        raise RuntimeError(f"no expiry found in store for {year}-{month:02d}")
    next_year, next_month = (year + 1, 1) if month == 12 else (year, month + 1)
    # Extend into next month so a last-day/holiday-shifted expiry can settle
    # on the next traded day and the chunk ends flat (capped at data end).
    end = min(datetime(next_year, next_month, 7, 15, 31), datetime(2026, 4, 30, 15, 31))
    return expiry, engine.run(
        MonthlyShortStraddle(expiry, QUANTITY, entry_month=(year, month)),
        SYMBOL,
        start=datetime(year, month, 1, 9, 0),
        end=end,
        initial_cash=cash,
    )


def main() -> None:
    OUTPUT.mkdir(parents=True, exist_ok=True)
    summary_path = OUTPUT / "monthly_summary.csv"
    done: dict[str, dict] = {}
    if summary_path.exists():
        done = {row["month"]: row for _, row in pd.read_csv(summary_path).iterrows()}
        print(f"resuming: {len(done)} month(s) already complete")

    cash = float(list(done.values())[-1]["end_equity"]) if done else INITIAL_CASH
    engine = BacktestEngine(
        DuckDBRepository(STORE),
        TieredMarginModel(naked_rate=0.12),
        LotSizeTable.with_current_defaults(),
        cost_rate=0.001,
    )

    for year, month in month_range(FIRST_MONTH, LAST_MONTH):
        key = f"{year}-{month:02d}"
        if key in done:
            continue
        started = clock.perf_counter()
        expiry, result = run_month(engine, year, month, cash)
        if result.portfolio.open_positions:
            raise RuntimeError(f"{key}: position still open at window end — should have settled")
        month_pnl = result.final_equity - cash
        cash = result.final_equity
        # Trim to the entry month for the stitched curve: the extension days
        # belong to the next chunk (settlement P&L is in end_equity anyway).
        curve = result.equity_curve[result.equity_curve.index.month == month]
        curve.rename("equity").to_frame().to_csv(OUTPUT / f"equity_{year}{month:02d}.csv")
        row = {
            "month": key,
            "expiry": expiry,
            "trades": len(result.portfolio.closed_trades),
            "rejections": len(result.rejections),
            "month_pnl": round(month_pnl, 2),
            "end_equity": round(cash, 2),
        }
        pd.DataFrame([row]).to_csv(
            summary_path, mode="a", header=not summary_path.exists(), index=False
        )
        reasons = "; ".join(r.reason[:60] for r in result.rejections[:2])
        print(
            f"{key}  expiry {expiry}  trades {row['trades']}  pnl {month_pnl:>12,.2f}  "
            f"equity {cash:>14,.2f}  ({clock.perf_counter() - started:.1f}s)"
            + (f"  REJECTED: {reasons}" if result.rejections else ""),
            flush=True,
        )

    # ---- aggregate report over the stitched minute-level curve ----
    summary = pd.read_csv(summary_path)
    curves = [
        pd.read_csv(OUTPUT / f"equity_{key.replace('-', '')}.csv", index_col=0, parse_dates=True)
        for key in summary["month"]
    ]
    equity = pd.concat(curves)["equity"]
    peak = equity.cummax()
    drawdown = peak - equity
    years = (equity.index[-1] - equity.index[0]).days / 365.25
    final = float(equity.iloc[-1])
    print("\n==== MULTI-YEAR RESULT: monthly short ATM straddle, NIFTY, 1 lot ====")
    print(f"period:        {equity.index[0]:%Y-%m-%d} .. {equity.index[-1]:%Y-%m-%d}  ({years:.1f}y)")
    print(f"initial cash:  {INITIAL_CASH:>14,.2f}")
    print(f"final equity:  {final:>14,.2f}")
    print(f"total pnl:     {final - INITIAL_CASH:>14,.2f}  ({(final / INITIAL_CASH - 1):+.1%})")
    print(f"CAGR:          {(final / INITIAL_CASH) ** (1 / years) - 1:+.2%}")
    print(f"max drawdown:  {float(drawdown.max()):>14,.2f}  "
          f"({float((drawdown / peak).max()):.1%} from peak, "
          f"trough {drawdown.idxmax():%Y-%m-%d})")
    print(f"months:        {len(summary)}  with trade: {(summary['trades'] > 0).sum()}  "
          f"rejected-only: {((summary['trades'] == 0) & (summary['rejections'] > 0)).sum()}")
    print(f"month win rate: {(summary['month_pnl'] > 0).mean():.0%}   "
          f"best {summary['month_pnl'].max():+,.2f}   worst {summary['month_pnl'].min():+,.2f}")
    by_year = summary.assign(year=summary["month"].str[:4]).groupby("year")["month_pnl"].sum()
    print("\npnl by year:")
    for label, pnl in by_year.items():
        print(f"  {label}  {pnl:>12,.2f}")


if __name__ == "__main__":
    main()
