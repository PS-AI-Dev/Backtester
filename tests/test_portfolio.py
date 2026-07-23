from datetime import date, datetime
from typing import Sequence

import pytest

from backtester.contracts.contract import OptionContract, OptionType
from backtester.data.prices import ForwardFillPriceResolver
from backtester.engine.execution import ComboFill, ExecutionModel, FilledLeg
from backtester.engine.margin import MarginModel
from backtester.engine.portfolio import (
    InsufficientBuyingPowerError,
    NoMatchingPositionError,
    Portfolio,
)
from backtester.reference.lot_size import LotSizeEntry, LotSizeTable
from backtester.strategy.orders import Action, ComboOrder, Direction, LegOrder

CALL_22500 = OptionContract("NIFTY", date(2026, 4, 7), 22500.0, OptionType.CALL)
PUT_22300 = OptionContract("NIFTY", date(2026, 5, 5), 22300.0, OptionType.PUT)

T_OPEN = datetime(2026, 4, 1, 10, 0)
T_CLOSE = datetime(2026, 4, 1, 14, 0)


class FlatMargin(MarginModel):
    """Test double: every combo requires the same fixed margin."""

    def __init__(self, amount: float):
        self._amount = amount

    def requirement(self, legs: Sequence[FilledLeg]) -> float:
        return self._amount


def leg(contract=CALL_22500, direction=Direction.LONG, quantity=1, price=100.0, lot_size=50):
    return FilledLeg(contract, direction, quantity, price, lot_size)


def fill(action, legs, net_premium, costs=0.0, ts=T_OPEN):
    return ComboFill(ts, action, tuple(legs), net_premium, costs)


class TestOpening:
    def test_open_updates_cash_margin_and_positions(self):
        portfolio = Portfolio(100_000.0, FlatMargin(20_000.0))
        short = leg(direction=Direction.SHORT)
        position = portfolio.open_combo(fill(Action.OPEN, [short], net_premium=5_000.0, costs=5.0))
        assert portfolio.cash == 104_995.0
        assert portfolio.margin_used == 20_000.0
        assert portfolio.buying_power == 84_995.0
        assert portfolio.open_positions == (position,)
        assert position.entry_cash_flow == 4_995.0

    def test_open_blocked_when_premium_exceeds_cash(self):
        portfolio = Portfolio(1_000.0, FlatMargin(0.0))
        with pytest.raises(InsufficientBuyingPowerError):
            portfolio.open_combo(fill(Action.OPEN, [leg()], net_premium=-5_000.0))

    def test_open_blocked_when_margin_exceeds_buying_power(self):
        portfolio = Portfolio(10_000.0, FlatMargin(15_000.0))
        with pytest.raises(InsufficientBuyingPowerError):
            portfolio.open_combo(
                fill(Action.OPEN, [leg(direction=Direction.SHORT)], net_premium=2_000.0)
            )

    def test_blocked_open_leaves_state_untouched(self):
        portfolio = Portfolio(1_000.0, FlatMargin(0.0))
        with pytest.raises(InsufficientBuyingPowerError):
            portfolio.open_combo(fill(Action.OPEN, [leg()], net_premium=-5_000.0))
        assert portfolio.cash == 1_000.0
        assert portfolio.margin_used == 0.0
        assert portfolio.open_positions == ()

    def test_trade_that_exactly_exhausts_buying_power_is_allowed(self):
        portfolio = Portfolio(5_000.0, FlatMargin(2_500.0))
        portfolio.open_combo(fill(Action.OPEN, [leg()], net_premium=-2_500.0))
        assert portfolio.buying_power == 0.0

    def test_second_combo_margin_stacks(self):
        portfolio = Portfolio(100_000.0, FlatMargin(30_000.0))
        portfolio.open_combo(fill(Action.OPEN, [leg()], net_premium=-1_000.0))
        portfolio.open_combo(
            fill(Action.OPEN, [leg(contract=PUT_22300)], net_premium=-1_000.0)
        )
        assert portfolio.margin_used == 60_000.0

    def test_close_fill_rejected_by_open_combo(self):
        portfolio = Portfolio(10_000.0, FlatMargin(0.0))
        with pytest.raises(ValueError):
            portfolio.open_combo(fill(Action.CLOSE, [leg()], net_premium=1_000.0))

    def test_negative_initial_cash_rejected(self):
        with pytest.raises(ValueError):
            Portfolio(-1.0, FlatMargin(0.0))


class TestClosing:
    def test_round_trip_profit(self):
        portfolio = Portfolio(100_000.0, FlatMargin(0.0))
        long_leg = leg(price=100.0)
        portfolio.open_combo(fill(Action.OPEN, [long_leg], net_premium=-5_000.0, costs=5.0))
        exit_leg = leg(price=120.0)
        trade = portfolio.close_combo(
            fill(Action.CLOSE, [exit_leg], net_premium=6_000.0, costs=6.0, ts=T_CLOSE)
        )
        assert trade.realized_pnl == pytest.approx(989.0)  # 1000 gross − 11 costs
        assert portfolio.cash == pytest.approx(100_989.0)
        assert portfolio.open_positions == ()
        assert portfolio.closed_trades == (trade,)

    def test_round_trip_loss_releases_margin(self):
        portfolio = Portfolio(50_000.0, FlatMargin(20_000.0))
        short_leg = leg(direction=Direction.SHORT, price=100.0)
        portfolio.open_combo(fill(Action.OPEN, [short_leg], net_premium=5_000.0))
        trade = portfolio.close_combo(
            fill(Action.CLOSE, [leg(direction=Direction.SHORT, price=160.0)],
                 net_premium=-8_000.0, ts=T_CLOSE)
        )
        assert trade.realized_pnl == pytest.approx(-3_000.0)
        assert portfolio.margin_used == 0.0
        assert portfolio.buying_power == pytest.approx(47_000.0)

    def test_close_can_take_cash_negative(self):
        # Closes always execute; a blowout loss is recorded, not refused.
        portfolio = Portfolio(6_000.0, FlatMargin(1_000.0))
        portfolio.open_combo(
            fill(Action.OPEN, [leg(direction=Direction.SHORT)], net_premium=5_000.0)
        )
        portfolio.close_combo(
            fill(Action.CLOSE, [leg(direction=Direction.SHORT)], net_premium=-20_000.0, ts=T_CLOSE)
        )
        assert portfolio.cash == pytest.approx(-9_000.0)

    def test_close_without_matching_position_raises(self):
        portfolio = Portfolio(10_000.0, FlatMargin(0.0))
        with pytest.raises(NoMatchingPositionError):
            portfolio.close_combo(fill(Action.CLOSE, [leg()], net_premium=1_000.0))

    def test_close_requires_same_direction_and_quantity(self):
        portfolio = Portfolio(100_000.0, FlatMargin(0.0))
        portfolio.open_combo(fill(Action.OPEN, [leg(quantity=2)], net_premium=-10_000.0))
        with pytest.raises(NoMatchingPositionError):
            portfolio.close_combo(fill(Action.CLOSE, [leg(quantity=1)], net_premium=5_000.0))

    def test_identical_combos_close_fifo(self):
        portfolio = Portfolio(100_000.0, FlatMargin(0.0))
        first = portfolio.open_combo(fill(Action.OPEN, [leg()], net_premium=-5_000.0, ts=T_OPEN))
        second = portfolio.open_combo(
            fill(Action.OPEN, [leg()], net_premium=-5_100.0, ts=datetime(2026, 4, 1, 11, 0))
        )
        trade = portfolio.close_combo(fill(Action.CLOSE, [leg()], net_premium=5_500.0, ts=T_CLOSE))
        assert trade.position is first
        assert portfolio.open_positions == (second,)

    def test_multi_leg_close_matches_leg_multiset_in_any_order(self):
        portfolio = Portfolio(100_000.0, FlatMargin(0.0))
        leg_a = leg(contract=CALL_22500, direction=Direction.SHORT, price=180.0)
        leg_b = leg(contract=PUT_22300, direction=Direction.LONG, price=290.0)
        portfolio.open_combo(fill(Action.OPEN, [leg_a, leg_b], net_premium=-5_500.0))
        trade = portfolio.close_combo(
            fill(Action.CLOSE, [leg_b, leg_a], net_premium=6_000.0, ts=T_CLOSE)
        )
        assert trade.realized_pnl == pytest.approx(500.0)


class TestEndToEndWithRealComponents:
    def test_long_put_round_trip_through_execution(self):
        """Resolver → ExecutionModel → Portfolio, prices from the real 1 Apr data."""
        put = OptionContract("NIFTY", date(2026, 5, 5), 22700.0, OptionType.PUT)
        resolver = ForwardFillPriceResolver(
            {put: [(datetime(2026, 4, 1, 11, 3), 490.0), (datetime(2026, 4, 1, 13, 40), 583.0)]}
        )
        lots = LotSizeTable([LotSizeEntry("NIFTY", date(2026, 1, 1), None, 65)])
        execution = ExecutionModel(resolver, lots, cost_rate=0.001)
        portfolio = Portfolio(100_000.0, FlatMargin(0.0))

        buy = ComboOrder(Action.OPEN, [LegOrder(put, Direction.LONG, 1)])
        portfolio.open_combo(execution.fill(buy, datetime(2026, 4, 1, 11, 3)))
        assert portfolio.cash == pytest.approx(100_000.0 - 490.0 * 65 * 1.001)

        sell = ComboOrder(Action.CLOSE, [LegOrder(put, Direction.LONG, 1)])
        trade = portfolio.close_combo(execution.fill(sell, datetime(2026, 4, 1, 14, 0)))
        gross = (583.0 - 490.0) * 65
        costs = 0.001 * (490.0 + 583.0) * 65
        assert trade.realized_pnl == pytest.approx(gross - costs)
        assert portfolio.cash == pytest.approx(100_000.0 + gross - costs)
