"""Full-pipeline integration test (CLAUDE.md testing discipline).

Raw synthetic files → loaders → Parquet ingestion → DuckDB repository →
backtest engine (execution, margin, buying power, expiration settlement) →
metrics, asserting on exact final numbers, not just "it ran".

Scenario, two trading days with the 07-Apr-2026 weekly expiry:
- 06 Apr 10:00 — sell 1 naked 22300 PE @ 290 (credit 18,850; 12% strike
  margin = 173,940)
- 06 Apr 10:01 — buy 1 22500 CE @ 180 (debit 11,700)
- 06 Apr 14:00 — sell the call @ 210 (+13,650)
- 07 Apr        — settlement price = mean(22410, 22400, 22390) = 22400,
  so the short 22300 PE expires worthless and the full credit is kept.
"""

from datetime import date, datetime
from pathlib import Path
from typing import Sequence

import pytest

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

LOT = 65
COST_RATE = 0.001
INITIAL_CASH = 300_000.0
PUT = OptionContract("NIFTY", date(2026, 4, 7), 22300.0, OptionType.PUT)
CALL = OptionContract("NIFTY", date(2026, 4, 7), 22500.0, OptionType.CALL)

OPTIONS_DAY1 = """\
Ticker,Date,Time,Open,High,Low,Close,Volume,Open Interest
NIFTY07APR2622300PE.NFO,06/04/2026,10:00:59,290.0,290.0,290.0,290.0,65,100
NIFTY07APR2622500CE.NFO,06/04/2026,10:01:59,180.0,180.0,180.0,180.0,65,100
NIFTY07APR2622500CE.NFO,06/04/2026,14:00:59,210.0,210.0,210.0,210.0,65,100
"""

OPTIONS_DAY2 = """\
Ticker,Date,Time,Open,High,Low,Close,Volume,Open Interest
NIFTY07APR2622300PE.NFO,07/04/2026,10:00:59,60.0,60.0,60.0,60.0,65,100
"""

# Reverse-chronological with post-session 15:31 prints, like the real files.
UNDERLYING_APRIL = """\
NIFTY,20260407,15:31,22385.0,22385.0,22385.0,22385.0,0,0
NIFTY,20260407,15:30,22390.0,22390.0,22390.0,22390.0,0,0
NIFTY,20260407,15:20,22400.0,22400.0,22400.0,22400.0,0,0
NIFTY,20260407,15:10,22410.0,22410.0,22410.0,22410.0,0,0
NIFTY,20260407,10:00,22500.0,22500.0,22500.0,22500.0,0,0
NIFTY,20260406,15:30,22820.0,22820.0,22820.0,22820.0,0,0
NIFTY,20260406,14:00,22850.0,22850.0,22850.0,22850.0,0,0
NIFTY,20260406,10:01,22810.0,22810.0,22810.0,22810.0,0,0
NIFTY,20260406,10:00,22800.0,22800.0,22800.0,22800.0,0,0
"""


class ScriptedStrategy(Strategy):
    def __init__(self, script: dict[datetime, list[ComboOrder]]):
        self._script = script

    def on_bar(self, market: MarketView) -> Sequence[ComboOrder]:
        return self._script.get(market.ts, [])


@pytest.fixture
def repository(tmp_path) -> DuckDBRepository:
    raw = tmp_path / "raw"
    raw.mkdir()
    (raw / "options_day1.csv").write_text(OPTIONS_DAY1)
    (raw / "options_day2.csv").write_text(OPTIONS_DAY2)
    (raw / "underlying_april.txt").write_text(UNDERLYING_APRIL)

    store = tmp_path / "store"
    ingestor = ParquetIngestor(store)
    option_loader = OptionTickLoader()
    ingestor.ingest_option_ticks(option_loader.load(raw / "options_day1.csv"))
    ingestor.ingest_option_ticks(option_loader.load(raw / "options_day2.csv"))
    ingestor.ingest_underlying_bars(UnderlyingBarLoader().load(raw / "underlying_april.txt"))
    return DuckDBRepository(store)


def test_full_backtest_pipeline(repository):
    strategy = ScriptedStrategy(
        {
            datetime(2026, 4, 6, 10, 0): [
                ComboOrder(Action.OPEN, [LegOrder(PUT, Direction.SHORT, 1)])
            ],
            datetime(2026, 4, 6, 10, 1): [
                ComboOrder(Action.OPEN, [LegOrder(CALL, Direction.LONG, 1)])
            ],
            datetime(2026, 4, 6, 14, 0): [
                ComboOrder(Action.CLOSE, [LegOrder(CALL, Direction.LONG, 1)])
            ],
        }
    )
    engine = BacktestEngine(
        repository,
        TieredMarginModel(naked_rate=0.12),
        LotSizeTable.with_current_defaults(),
        cost_rate=COST_RATE,
    )
    result = engine.run(
        strategy,
        "NIFTY",
        start=datetime(2026, 4, 6, 9, 0),
        end=datetime(2026, 4, 7, 15, 31),
        initial_cash=INITIAL_CASH,
    )

    put_credit = 290.0 * LOT * (1 - COST_RATE)  # 18,831.15
    call_debit = 180.0 * LOT * (1 + COST_RATE)  # 11,711.70
    call_credit = 210.0 * LOT * (1 - COST_RATE)  # 13,636.35
    expected_final = INITIAL_CASH + put_credit - call_debit + call_credit

    # Cash and equity: everything is flat after expiry, margin fully released.
    assert result.rejections == ()
    assert result.portfolio.open_positions == ()
    assert result.portfolio.margin_used == 0.0
    assert result.portfolio.cash == pytest.approx(expected_final)
    assert result.final_equity == pytest.approx(expected_final)

    # Trades: the call round trip and the put settled worthless at expiry.
    trades = result.portfolio.closed_trades
    assert len(trades) == 2
    call_trade, put_trade = trades
    assert call_trade.realized_pnl == pytest.approx(call_credit - call_debit)
    assert put_trade.closed_at == datetime(2026, 4, 7, 15, 30)
    assert put_trade.exit_cash_flow == 0.0  # OTM: settlement 22400 > strike 22300
    assert put_trade.realized_pnl == pytest.approx(put_credit)

    # Equity is recorded once per underlying bar, including the 15:31 prints.
    assert len(result.equity_curve) == 9

    # Metrics agree with the raw numbers.
    report = MetricsReporter().compute(result)
    assert report.total_pnl == pytest.approx(expected_final - INITIAL_CASH)
    assert report.trade_count == 2
    assert report.win_count == 2
    assert report.win_rate == 1.0
    assert report.rejection_count == 0
    assert report.max_drawdown > 0.0  # the put marked against us intraday


def test_margin_blocks_second_naked_put_when_buying_power_exhausted(repository):
    # One naked put blocks 173,940; with 200k cash a second one must be blocked.
    strategy = ScriptedStrategy(
        {
            datetime(2026, 4, 6, 10, 0): [
                ComboOrder(Action.OPEN, [LegOrder(PUT, Direction.SHORT, 1)]),
                ComboOrder(Action.OPEN, [LegOrder(PUT, Direction.SHORT, 1)]),
            ]
        }
    )
    engine = BacktestEngine(
        repository,
        TieredMarginModel(naked_rate=0.12),
        LotSizeTable.with_current_defaults(),
        cost_rate=COST_RATE,
    )
    result = engine.run(
        strategy,
        "NIFTY",
        start=datetime(2026, 4, 6, 9, 0),
        end=datetime(2026, 4, 7, 15, 31),
        initial_cash=200_000.0,
    )
    assert len(result.portfolio.open_positions) == 0  # settled at expiry
    assert len(result.portfolio.closed_trades) == 1  # only the first put opened
    assert len(result.rejections) == 1
    assert "buying power" in result.rejections[0].reason
