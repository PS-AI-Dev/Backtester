from datetime import date, datetime
from typing import Sequence

import pandas as pd
import pytest

from backtester.contracts.contract import OptionContract, OptionType
from backtester.data.loaders import OPTION_TICK_COLUMNS
from backtester.data.repository import DataRepository
from backtester.engine.backtest import BacktestEngine
from backtester.engine.margin import TieredMarginModel
from backtester.reference.lot_size import LotSizeEntry, LotSizeTable
from backtester.strategy.base import MarketView, Strategy
from backtester.strategy.orders import Action, ComboOrder, Direction, LegOrder

LOT = 65
EXPIRY = date(2026, 4, 7)
CALL = OptionContract("NIFTY", EXPIRY, 22500.0, OptionType.CALL)
PUT = OptionContract("NIFTY", EXPIRY, 22300.0, OptionType.PUT)
NEVER_TRADED = OptionContract("NIFTY", EXPIRY, 22700.0, OptionType.CALL)

DAY1 = date(2026, 4, 6)
D1_1000 = datetime(2026, 4, 6, 10, 0)
D1_1001 = datetime(2026, 4, 6, 10, 1)
D1_1400 = datetime(2026, 4, 6, 14, 0)
D1_1530 = datetime(2026, 4, 6, 15, 30)
D2_1000 = datetime(2026, 4, 7, 10, 0)
D2_1530 = datetime(2026, 4, 7, 15, 30)

RUN_START = datetime(2026, 4, 6, 9, 0)
RUN_END = datetime(2026, 4, 7, 15, 31)


class FakeRepository(DataRepository):
    def __init__(self, bars: pd.DataFrame, ticks: pd.DataFrame):
        self._bars = bars
        self._ticks = ticks

    def option_ticks(self, underlying, start, end) -> pd.DataFrame:
        mask = (
            (self._ticks["underlying"] == underlying)
            & (self._ticks["ts"] >= start)
            & (self._ticks["ts"] <= end)
        )
        return self._ticks[mask].sort_values("ts").reset_index(drop=True)

    def underlying_bars(self, symbol, start, end) -> pd.DataFrame:
        mask = (
            (self._bars["symbol"] == symbol)
            & (self._bars["ts"] >= start)
            & (self._bars["ts"] <= end)
        )
        return self._bars[mask].sort_values("ts").reset_index(drop=True)


class ScriptedStrategy(Strategy):
    """Emits pre-scripted orders keyed by bar timestamp."""

    def __init__(self, script: dict[datetime, list[ComboOrder]]):
        self._script = script

    def on_bar(self, market: MarketView) -> Sequence[ComboOrder]:
        return self._script.get(market.ts, [])


def make_repository(day2_settlement_close: float = 22600.0) -> FakeRepository:
    bar_rows = [
        ("NIFTY", D1_1000, 22800.0),
        ("NIFTY", D1_1001, 22810.0),
        ("NIFTY", D1_1400, 22850.0),
        ("NIFTY", D1_1530, 22820.0),
        ("NIFTY", D2_1000, 22500.0),
        ("NIFTY", D2_1530, day2_settlement_close),
    ]
    bars = pd.DataFrame(
        {
            "symbol": [r[0] for r in bar_rows],
            "ts": [r[1] for r in bar_rows],
            "close": [r[2] for r in bar_rows],
        }
    )
    tick_rows = [
        (CALL, D1_1000, 180.0),
        (PUT, D1_1000, 290.0),
        (CALL, D1_1400, 210.0),
        (CALL, D2_1000, 50.0),
    ]
    ticks = pd.DataFrame(
        {
            "underlying": [c.underlying for c, _, _ in tick_rows],
            "expiry": [pd.Timestamp(c.expiry) for c, _, _ in tick_rows],
            "strike": [c.strike for c, _, _ in tick_rows],
            "option_type": [c.option_type.value for c, _, _ in tick_rows],
            "ticker": [""] * len(tick_rows),
            "ts": [ts for _, ts, _ in tick_rows],
            "close": [price for _, _, price in tick_rows],
        }
    )
    return FakeRepository(bars, ticks)


def make_engine(repository: FakeRepository) -> BacktestEngine:
    lots = LotSizeTable([LotSizeEntry("NIFTY", date(2026, 1, 1), None, LOT)])
    return BacktestEngine(repository, TieredMarginModel(0.12), lots, cost_rate=0.001)


def long_call(action: Action) -> ComboOrder:
    return ComboOrder(action, [LegOrder(CALL, Direction.LONG, 1)])


class TestEngineLoop:
    def test_open_close_round_trip(self):
        engine = make_engine(make_repository())
        result = engine.run(
            ScriptedStrategy({D1_1000: [long_call(Action.OPEN)], D1_1400: [long_call(Action.CLOSE)]}),
            "NIFTY", RUN_START, RUN_END, initial_cash=100_000.0,
        )
        expected_cash = 100_000.0 - 180.0 * LOT * 1.001 + 210.0 * LOT * 0.999
        assert result.portfolio.cash == pytest.approx(expected_cash)
        assert result.portfolio.open_positions == ()
        assert len(result.portfolio.closed_trades) == 1
        assert result.final_equity == pytest.approx(expected_cash)
        assert result.rejections == ()

    def test_equity_curve_marks_open_positions(self):
        engine = make_engine(make_repository())
        result = engine.run(
            ScriptedStrategy({D1_1000: [long_call(Action.OPEN)]}),
            "NIFTY", RUN_START, RUN_END, initial_cash=100_000.0,
        )
        # At the opening bar: cash lost premium+costs, mark returns the premium.
        assert result.equity_curve.loc[D1_1000] == pytest.approx(
            100_000.0 - 0.001 * 180.0 * LOT
        )
        # After the 14:00 print at 210 the mark rises by the price move.
        assert result.equity_curve.loc[D1_1400] == pytest.approx(
            100_000.0 - 0.001 * 180.0 * LOT + (210.0 - 180.0) * LOT
        )
        assert list(result.equity_curve.index) == [
            D1_1000, D1_1001, D1_1400, D1_1530, D2_1000, D2_1530,
        ]

    def test_itm_expiry_settles_at_close_of_expiry_day(self):
        engine = make_engine(make_repository(day2_settlement_close=22600.0))
        result = engine.run(
            ScriptedStrategy({D1_1000: [long_call(Action.OPEN)]}),
            "NIFTY", RUN_START, RUN_END, initial_cash=100_000.0,
        )
        intrinsic = (22600.0 - 22500.0) * LOT
        expected_cash = 100_000.0 - 180.0 * LOT * 1.001 + intrinsic
        assert result.portfolio.open_positions == ()
        trade = result.portfolio.closed_trades[0]
        assert trade.closed_at == D2_1530
        assert trade.exit_cash_flow == pytest.approx(intrinsic)
        assert result.final_equity == pytest.approx(expected_cash)

    def test_otm_expiry_settles_worthless(self):
        engine = make_engine(make_repository(day2_settlement_close=22400.0))
        result = engine.run(
            ScriptedStrategy({D1_1000: [long_call(Action.OPEN)]}),
            "NIFTY", RUN_START, RUN_END, initial_cash=100_000.0,
        )
        trade = result.portfolio.closed_trades[0]
        assert trade.exit_cash_flow == 0.0
        assert trade.realized_pnl == pytest.approx(-180.0 * LOT * 1.001)

    def test_unpriced_order_is_rejected_and_run_continues(self):
        engine = make_engine(make_repository())
        result = engine.run(
            ScriptedStrategy(
                {
                    D1_1000: [ComboOrder(Action.OPEN, [LegOrder(NEVER_TRADED, Direction.LONG, 1)])],
                    D1_1400: [long_call(Action.OPEN)],  # later valid order still fills
                }
            ),
            "NIFTY", RUN_START, RUN_END, initial_cash=100_000.0,
        )
        assert len(result.rejections) == 1
        assert result.rejections[0].ts == D1_1000
        # The valid order filled — and was then settled at the 07-Apr expiry.
        assert len(result.portfolio.closed_trades) == 1
        assert result.portfolio.closed_trades[0].closed_at == D2_1530

    def test_insufficient_buying_power_is_rejected(self):
        engine = make_engine(make_repository())
        result = engine.run(
            ScriptedStrategy({D1_1000: [long_call(Action.OPEN)]}),
            "NIFTY", RUN_START, RUN_END, initial_cash=5_000.0,
        )
        assert len(result.rejections) == 1
        assert "buying power" in result.rejections[0].reason
        assert result.portfolio.cash == 5_000.0
        assert result.final_equity == pytest.approx(5_000.0)

    def test_close_without_position_is_rejected(self):
        engine = make_engine(make_repository())
        result = engine.run(
            ScriptedStrategy({D1_1000: [long_call(Action.CLOSE)]}),
            "NIFTY", RUN_START, RUN_END, initial_cash=100_000.0,
        )
        assert len(result.rejections) == 1

    def test_expiry_on_non_trading_day_settles_next_traded_day(self):
        # Contract "expires" Sat 2026-04-11 (an approximated monthly expiry
        # can land on a holiday); the next bar day is Mon 13th. The leg must
        # settle at Monday's close using Friday-the-10th's settlement price.
        weekend_call = OptionContract("NIFTY", date(2026, 4, 11), 22500.0, OptionType.CALL)
        fri_1000 = datetime(2026, 4, 10, 10, 0)
        fri_1530 = datetime(2026, 4, 10, 15, 30)
        mon_1530 = datetime(2026, 4, 13, 15, 30)
        bars = pd.DataFrame(
            {
                "symbol": ["NIFTY"] * 3,
                "ts": [fri_1000, fri_1530, mon_1530],
                "close": [22800.0, 22700.0, 22900.0],
            }
        )
        ticks = pd.DataFrame(
            {
                "underlying": ["NIFTY"],
                "expiry": [pd.Timestamp(2026, 4, 11)],
                "strike": [22500.0],
                "option_type": ["CE"],
                "ticker": [""],
                "ts": [fri_1000],
                "close": [250.0],
            }
        )
        engine = make_engine(FakeRepository(bars, ticks))
        result = engine.run(
            ScriptedStrategy(
                {fri_1000: [ComboOrder(Action.OPEN, [LegOrder(weekend_call, Direction.LONG, 1)])]}
            ),
            "NIFTY", fri_1000, mon_1530, initial_cash=100_000.0,
        )
        trade = result.portfolio.closed_trades[0]
        assert trade.closed_at == mon_1530
        # Settlement price = Friday's 15:30 close (22700), not Monday's.
        assert trade.exit_cash_flow == pytest.approx((22700.0 - 22500.0) * LOT)
        assert result.portfolio.open_positions == ()

    def test_no_underlying_bars_raises(self):
        engine = make_engine(make_repository())
        with pytest.raises(ValueError):
            engine.run(
                ScriptedStrategy({}), "NIFTY",
                datetime(2025, 1, 1), datetime(2025, 1, 2), initial_cash=100_000.0,
            )


class TestMarketViewThroughEngine:
    def test_strategy_sees_bar_timestamps_and_spot(self):
        seen: list[tuple[datetime, float]] = []

        class Recorder(Strategy):
            def on_bar(self, market: MarketView) -> Sequence[ComboOrder]:
                seen.append((market.ts, market.spot("NIFTY")))
                return []

        make_engine(make_repository()).run(
            Recorder(), "NIFTY", RUN_START, RUN_END, initial_cash=100_000.0
        )
        assert seen[0] == (D1_1000, 22800.0)
        assert seen[-1] == (D2_1530, 22600.0)
        assert len(seen) == 6

    def test_option_price_is_forward_filled_and_none_when_unknown(self):
        seen: dict[str, float | None] = {}

        class Prober(Strategy):
            def on_bar(self, market: MarketView) -> Sequence[ComboOrder]:
                if market.ts == D1_1001:
                    seen["call"] = market.option_price(CALL)  # traded 10:00 @180
                    seen["never"] = market.option_price(NEVER_TRADED)
                return []

        make_engine(make_repository()).run(
            Prober(), "NIFTY", RUN_START, RUN_END, initial_cash=100_000.0
        )
        assert seen["call"] == 180.0
        assert seen["never"] is None
