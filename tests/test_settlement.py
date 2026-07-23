from datetime import date, datetime, time
from typing import Sequence

import pandas as pd
import pytest

from backtester.contracts.contract import OptionContract, OptionType
from backtester.data.loaders import OPTION_TICK_COLUMNS
from backtester.data.repository import DataRepository
from backtester.engine.execution import ComboFill, FilledLeg
from backtester.engine.margin import MarginModel
from backtester.engine.portfolio import ClosedTrade, ComboPosition, Portfolio
from backtester.engine.settlement import ExpirationSettler, SettlementDataError
from backtester.strategy.orders import Action, Direction

EXPIRY = date(2026, 4, 7)
FAR_EXPIRY = date(2026, 5, 5)
LOT = 65
T_OPEN = datetime(2026, 4, 6, 10, 0)


class FakeRepository(DataRepository):
    def __init__(self, bars: pd.DataFrame):
        self._bars = bars

    def option_ticks(self, underlying, start, end) -> pd.DataFrame:
        return pd.DataFrame(columns=OPTION_TICK_COLUMNS)

    def underlying_bars(self, symbol, start, end) -> pd.DataFrame:
        mask = (
            (self._bars["symbol"] == symbol)
            & (self._bars["ts"] >= start)
            & (self._bars["ts"] <= end)
        )
        return self._bars[mask].sort_values("ts").reset_index(drop=True)


def bars(rows: list[tuple[time, float]], day: date = EXPIRY, symbol: str = "NIFTY") -> pd.DataFrame:
    return pd.DataFrame(
        {
            "symbol": [symbol] * len(rows),
            "ts": [datetime.combine(day, t) for t, _ in rows],
            "close": [close for _, close in rows],
        }
    )


class FlatMargin(MarginModel):
    def __init__(self, amount: float):
        self._amount = amount

    def requirement(self, legs: Sequence[FilledLeg]) -> float:
        return self._amount


def leg(strike, option_type, direction, quantity=1, price=100.0, expiry=EXPIRY):
    contract = OptionContract("NIFTY", expiry, strike, option_type)
    return FilledLeg(contract, direction, quantity, price, LOT)


def open_position(portfolio, legs, net_premium, costs=0.0):
    return portfolio.open_combo(ComboFill(T_OPEN, Action.OPEN, tuple(legs), net_premium, costs))


class TestSettlementPrice:
    def test_mean_of_last_half_hour_closes(self):
        settler = ExpirationSettler(
            FakeRepository(
                bars(
                    [
                        (time(9, 15), 22500.0),
                        (time(15, 10), 22410.0),
                        (time(15, 20), 22400.0),
                        (time(15, 30), 22390.0),
                        (time(15, 31), 22940.0),  # post-session print: excluded
                    ]
                )
            )
        )
        assert settler.settlement_price("NIFTY", EXPIRY) == pytest.approx(22400.0)

    def test_falls_back_to_last_in_session_close(self):
        settler = ExpirationSettler(
            FakeRepository(bars([(time(9, 15), 22500.0), (time(10, 0), 22450.0)]))
        )
        assert settler.settlement_price("NIFTY", EXPIRY) == pytest.approx(22450.0)

    def test_fallback_ignores_post_session_print(self):
        settler = ExpirationSettler(
            FakeRepository(bars([(time(10, 0), 22450.0), (time(15, 31), 22999.0)]))
        )
        assert settler.settlement_price("NIFTY", EXPIRY) == pytest.approx(22450.0)

    def test_no_bars_raises(self):
        settler = ExpirationSettler(FakeRepository(bars([])))
        with pytest.raises(SettlementDataError):
            settler.settlement_price("NIFTY", EXPIRY)

    def test_holiday_expiry_falls_back_to_previous_trading_day(self):
        # No bars on the (approximated) expiry date; the nearest earlier day
        # within a week settles instead — using ITS last-half-hour window.
        previous_day = bars(
            [(time(15, 20), 22350.0), (time(15, 30), 22370.0)], day=date(2026, 4, 6)
        )
        settler = ExpirationSettler(FakeRepository(previous_day))
        assert settler.settlement_price("NIFTY", EXPIRY) == pytest.approx(22360.0)

    def test_only_post_session_bars_raises(self):
        settler = ExpirationSettler(FakeRepository(bars([(time(15, 31), 22999.0)])))
        with pytest.raises(SettlementDataError):
            settler.settlement_price("NIFTY", EXPIRY)


class TestSettle:
    @pytest.fixture
    def settler(self) -> ExpirationSettler:
        # Single in-window bar → settlement price 22400.
        return ExpirationSettler(FakeRepository(bars([(time(15, 30), 22400.0)])))

    def test_itm_long_call_receives_intrinsic(self, settler):
        portfolio = Portfolio(100_000.0, FlatMargin(0.0))
        open_position(
            portfolio, [leg(22300.0, OptionType.CALL, Direction.LONG)], net_premium=-10_000.0
        )
        outcomes = settler.settle(portfolio, EXPIRY)
        assert len(outcomes) == 1
        trade = outcomes[0]
        assert isinstance(trade, ClosedTrade)
        assert trade.exit_cash_flow == pytest.approx(100.0 * LOT)  # 22400 − 22300
        assert trade.realized_pnl == pytest.approx(-10_000.0 + 6_500.0)
        assert portfolio.cash == pytest.approx(96_500.0)
        assert portfolio.open_positions == ()

    def test_itm_short_call_pays_intrinsic(self, settler):
        portfolio = Portfolio(100_000.0, FlatMargin(50_000.0))
        open_position(
            portfolio, [leg(22300.0, OptionType.CALL, Direction.SHORT)], net_premium=8_000.0
        )
        settler.settle(portfolio, EXPIRY)
        assert portfolio.cash == pytest.approx(108_000.0 - 100.0 * LOT)
        assert portfolio.margin_used == 0.0  # released on settlement

    def test_otm_short_put_expires_worthless(self, settler):
        portfolio = Portfolio(100_000.0, FlatMargin(20_000.0))
        open_position(
            portfolio, [leg(22300.0, OptionType.PUT, Direction.SHORT)], net_premium=5_000.0
        )
        trade = settler.settle(portfolio, EXPIRY)[0]
        assert trade.exit_cash_flow == 0.0
        assert trade.realized_pnl == pytest.approx(5_000.0)  # full credit kept
        assert portfolio.cash == pytest.approx(105_000.0)

    def test_exact_strike_expires_worthless(self, settler):
        portfolio = Portfolio(100_000.0, FlatMargin(0.0))
        open_position(
            portfolio, [leg(22400.0, OptionType.CALL, Direction.LONG)], net_premium=-3_000.0
        )
        trade = settler.settle(portfolio, EXPIRY)[0]
        assert trade.exit_cash_flow == 0.0
        assert trade.realized_pnl == pytest.approx(-3_000.0)

    def test_multi_leg_combo_settles_as_one_trade(self, settler):
        # Short straddle at 22300: call pays 100/unit, put worthless.
        portfolio = Portfolio(200_000.0, FlatMargin(0.0))
        open_position(
            portfolio,
            [
                leg(22300.0, OptionType.CALL, Direction.SHORT),
                leg(22300.0, OptionType.PUT, Direction.SHORT),
            ],
            net_premium=20_000.0,
        )
        outcomes = settler.settle(portfolio, EXPIRY)
        assert len(outcomes) == 1
        assert outcomes[0].exit_cash_flow == pytest.approx(-100.0 * LOT)
        assert outcomes[0].realized_pnl == pytest.approx(20_000.0 - 6_500.0)

    def test_partial_expiry_leaves_residual_position(self, settler):
        # Calendar: short near call (expires ITM), long far call (stays open).
        portfolio = Portfolio(300_000.0, FlatMargin(7_777.0))
        far_leg = leg(22300.0, OptionType.CALL, Direction.LONG, expiry=FAR_EXPIRY)
        open_position(
            portfolio,
            [leg(22300.0, OptionType.CALL, Direction.SHORT), far_leg],
            net_premium=-2_000.0,
        )
        outcomes = settler.settle(portfolio, EXPIRY)
        residual = outcomes[0]
        assert isinstance(residual, ComboPosition)
        assert residual.legs == (far_leg,)
        assert residual.entry_cash_flow == pytest.approx(-2_000.0 - 6_500.0)
        assert residual.margin_requirement == 7_777.0  # recomputed for residual legs
        assert portfolio.open_positions == (residual,)
        assert portfolio.closed_trades == ()  # P&L realizes when the residual closes

    def test_positions_without_expiring_legs_untouched(self, settler):
        portfolio = Portfolio(100_000.0, FlatMargin(0.0))
        position = open_position(
            portfolio,
            [leg(22300.0, OptionType.CALL, Direction.LONG, expiry=FAR_EXPIRY)],
            net_premium=-5_000.0,
        )
        assert settler.settle(portfolio, EXPIRY) == []
        assert portfolio.open_positions == (position,)
        assert portfolio.cash == pytest.approx(95_000.0)
