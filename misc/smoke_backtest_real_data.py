"""One-off smoke check: run a real backtest over the real sample files.

Buys one lot of the NIFTY 07-Apr-2026 22900 CE at 10:00 on 1 Apr 2026 and
sells it at 14:00 the same day. Not part of the test suite (tests stay small
and synthetic per CLAUDE.md); run manually:

    python misc/smoke_backtest_real_data.py
"""

import tempfile
import time
from datetime import date, datetime
from pathlib import Path
from typing import Sequence

from backtester.contracts.contract import OptionContract, OptionType
from backtester.data.ingest import ParquetIngestor
from backtester.data.loaders import OptionTickLoader, UnderlyingBarLoader
from backtester.data.repository import DuckDBRepository
from backtester.engine.backtest import BacktestEngine
from backtester.engine.margin import TieredMarginModel
from backtester.reference.lot_size import LotSizeTable
from backtester.reporting.metrics import MetricsReporter
from backtester.strategy.base import MarketView, Strategy
from backtester.strategy.orders import Action, ComboOrder, Direction, LegOrder

ROOT = Path(__file__).resolve().parents[1]
CALL = OptionContract("NIFTY", date(2026, 4, 7), 22900.0, OptionType.CALL)


class BuyMorningSellAfternoon(Strategy):
    def on_bar(self, market: MarketView) -> Sequence[ComboOrder]:
        if market.ts == datetime(2026, 4, 1, 10, 0):
            return [ComboOrder(Action.OPEN, [LegOrder(CALL, Direction.LONG, 1)])]
        if market.ts == datetime(2026, 4, 1, 14, 0):
            return [ComboOrder(Action.CLOSE, [LegOrder(CALL, Direction.LONG, 1)])]
        return []


def main() -> None:
    t0 = time.perf_counter()
    with tempfile.TemporaryDirectory() as tmp:
        ingestor = ParquetIngestor(tmp)
        ingestor.ingest_option_ticks(
            OptionTickLoader().load(
                ROOT / "uploads" / "GFDLNFO_BACKADJUSTED_01042026_index_options_NIFTY.csv"
            )
        )
        ingestor.ingest_underlying_bars(
            UnderlyingBarLoader().load(ROOT / "uploads" / "2026 APR NIFTY.txt")
        )
        t1 = time.perf_counter()
        engine = BacktestEngine(
            DuckDBRepository(tmp),
            TieredMarginModel(naked_rate=0.12),
            LotSizeTable.with_current_defaults(),
            cost_rate=0.001,
        )
        result = engine.run(
            BuyMorningSellAfternoon(),
            "NIFTY",
            start=datetime(2026, 4, 1, 9, 0),
            end=datetime(2026, 4, 1, 15, 31),
            initial_cash=200_000.0,
        )
        t2 = time.perf_counter()
    report = MetricsReporter().compute(result)
    print(f"ingest: {t1 - t0:.2f}s   run: {t2 - t1:.2f}s   bars: {len(result.equity_curve)}")
    print(f"trades: {report.trade_count}   rejections: {report.rejection_count}")
    for trade in result.portfolio.closed_trades:
        print(f"  entry flow {trade.position.entry_cash_flow:,.2f}  "
              f"exit flow {trade.exit_cash_flow:,.2f}  pnl {trade.realized_pnl:,.2f}")
    print(f"final equity: {report.final_equity:,.2f}   "
          f"pnl: {report.total_pnl:,.2f} ({report.total_return_pct:+.3%})   "
          f"max drawdown: {report.max_drawdown:,.2f}")


if __name__ == "__main__":
    main()
