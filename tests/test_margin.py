from datetime import date, datetime

import pytest

from backtester.contracts.contract import OptionContract, OptionType
from backtester.engine.execution import ComboFill, FilledLeg
from backtester.engine.margin import TieredMarginModel
from backtester.engine.portfolio import Portfolio
from backtester.strategy.orders import Action, Direction

EXPIRY = date(2026, 4, 7)
FAR_EXPIRY = date(2026, 5, 5)
LOT = 65
RATE = 0.12


def leg(
    strike: float,
    option_type: OptionType,
    direction: Direction,
    quantity: int = 1,
    price: float = 100.0,
    expiry: date = EXPIRY,
    underlying: str = "NIFTY",
    lot_size: int = LOT,
) -> FilledLeg:
    contract = OptionContract(underlying, expiry, strike, option_type)
    return FilledLeg(contract, direction, quantity, price, lot_size)


@pytest.fixture
def model() -> TieredMarginModel:
    return TieredMarginModel(naked_rate=RATE)


class TestNakedTier:
    def test_lone_short_put(self, model):
        legs = [leg(22300.0, OptionType.PUT, Direction.SHORT)]
        assert model.requirement(legs) == pytest.approx(RATE * 22300.0 * LOT)

    def test_lone_short_call(self, model):
        legs = [leg(22500.0, OptionType.CALL, Direction.SHORT)]
        assert model.requirement(legs) == pytest.approx(RATE * 22500.0 * LOT)

    def test_short_straddle_margins_both_legs(self, model):
        legs = [
            leg(22500.0, OptionType.CALL, Direction.SHORT),
            leg(22500.0, OptionType.PUT, Direction.SHORT),
        ]
        assert model.requirement(legs) == pytest.approx(2 * RATE * 22500.0 * LOT)

    def test_quantity_scales_requirement(self, model):
        legs = [leg(22300.0, OptionType.PUT, Direction.SHORT, quantity=3)]
        assert model.requirement(legs) == pytest.approx(3 * RATE * 22300.0 * LOT)

    def test_uncovered_ratio_spread_is_naked_on_all_shorts(self, model):
        # Short 2, long 1: shorts not fully covered → naked tier.
        legs = [
            leg(22700.0, OptionType.CALL, Direction.SHORT, quantity=2),
            leg(22500.0, OptionType.CALL, Direction.LONG, quantity=1),
        ]
        assert model.requirement(legs) == pytest.approx(2 * RATE * 22700.0 * LOT)

    def test_calendar_spread_is_naked_tier(self, model):
        # Same strike/type across two expiries: max loss at "expiry" is not
        # well-defined, so the short leg is margined as naked (conservative).
        legs = [
            leg(22500.0, OptionType.CALL, Direction.SHORT, expiry=EXPIRY),
            leg(22500.0, OptionType.CALL, Direction.LONG, expiry=FAR_EXPIRY),
        ]
        assert model.requirement(legs) == pytest.approx(RATE * 22500.0 * LOT)

    def test_multi_underlying_combo_is_naked_tier(self, model):
        legs = [
            leg(22500.0, OptionType.CALL, Direction.SHORT, underlying="NIFTY"),
            leg(64000.0, OptionType.CALL, Direction.LONG, underlying="NIFTYNXT50", lot_size=25),
        ]
        assert model.requirement(legs) == pytest.approx(RATE * 22500.0 * LOT)

    def test_long_legs_add_no_margin_in_naked_tier(self, model):
        with_hedge_elsewhere = [
            leg(22300.0, OptionType.PUT, Direction.SHORT),
            leg(22100.0, OptionType.CALL, Direction.LONG),  # wrong type: not cover
        ]
        assert model.requirement(with_hedge_elsewhere) == pytest.approx(RATE * 22300.0 * LOT)


class TestDefinedRiskTier:
    def test_long_single_option_needs_no_margin(self, model):
        assert model.requirement([leg(22500.0, OptionType.CALL, Direction.LONG)]) == 0.0

    def test_credit_call_spread_blocks_width(self, model):
        # Premium is excluded: buying power = +credit − width×lot = −(max loss).
        legs = [
            leg(22500.0, OptionType.CALL, Direction.SHORT),
            leg(22700.0, OptionType.CALL, Direction.LONG),
        ]
        assert model.requirement(legs) == pytest.approx(200.0 * LOT)

    def test_credit_put_spread_blocks_width(self, model):
        legs = [
            leg(22300.0, OptionType.PUT, Direction.SHORT),
            leg(22100.0, OptionType.PUT, Direction.LONG),
        ]
        assert model.requirement(legs) == pytest.approx(200.0 * LOT)

    def test_debit_spread_blocks_nothing(self, model):
        # Max loss is the debit, already paid in cash — no double count.
        legs = [
            leg(22500.0, OptionType.CALL, Direction.LONG),
            leg(22700.0, OptionType.CALL, Direction.SHORT),
        ]
        assert model.requirement(legs) == 0.0

    def test_iron_condor_blocks_widest_side(self, model):
        legs = [
            leg(22100.0, OptionType.PUT, Direction.LONG),
            leg(22300.0, OptionType.PUT, Direction.SHORT),
            leg(22900.0, OptionType.CALL, Direction.SHORT),
            leg(23200.0, OptionType.CALL, Direction.LONG),  # call side wider: 300
        ]
        assert model.requirement(legs) == pytest.approx(300.0 * LOT)

    def test_long_butterfly_blocks_nothing(self, model):
        legs = [
            leg(22300.0, OptionType.CALL, Direction.LONG),
            leg(22500.0, OptionType.CALL, Direction.SHORT, quantity=2),
            leg(22700.0, OptionType.CALL, Direction.LONG),
        ]
        assert model.requirement(legs) == 0.0

    def test_short_butterfly_blocks_wing_width(self, model):
        legs = [
            leg(22300.0, OptionType.CALL, Direction.SHORT),
            leg(22500.0, OptionType.CALL, Direction.LONG, quantity=2),
            leg(22700.0, OptionType.CALL, Direction.SHORT),
        ]
        assert model.requirement(legs) == pytest.approx(200.0 * LOT)

    def test_covered_ratio_blocks_loss_at_long_strike(self, model):
        # Short 1 @22500, long 2 @22700: worst case at S=22700 → 200/unit.
        legs = [
            leg(22500.0, OptionType.CALL, Direction.SHORT),
            leg(22700.0, OptionType.CALL, Direction.LONG, quantity=2),
        ]
        assert model.requirement(legs) == pytest.approx(200.0 * LOT)

    def test_quantity_scales_spread_margin(self, model):
        legs = [
            leg(22500.0, OptionType.CALL, Direction.SHORT, quantity=4),
            leg(22700.0, OptionType.CALL, Direction.LONG, quantity=4),
        ]
        assert model.requirement(legs) == pytest.approx(4 * 200.0 * LOT)


class TestValidation:
    def test_negative_rate_rejected(self):
        with pytest.raises(ValueError):
            TieredMarginModel(naked_rate=-0.01)


class TestBuyingPowerIntegration:
    def test_credit_spread_reduces_buying_power_by_exactly_max_loss(self, model):
        portfolio = Portfolio(50_000.0, model)
        credit = (180.0 - 100.0) * LOT  # sell 22500CE @180, buy 22700CE @100
        fill = ComboFill(
            ts=datetime(2026, 4, 1, 10, 0),
            action=Action.OPEN,
            legs=(
                leg(22500.0, OptionType.CALL, Direction.SHORT, price=180.0),
                leg(22700.0, OptionType.CALL, Direction.LONG, price=100.0),
            ),
            net_premium=credit,
            costs=0.0,
        )
        portfolio.open_combo(fill)
        max_loss = 200.0 * LOT - credit
        assert portfolio.buying_power == pytest.approx(50_000.0 - max_loss)

    def test_naked_short_put_blocks_twelve_percent_of_strike_notional(self, model):
        portfolio = Portfolio(200_000.0, model)
        premium = 290.0 * LOT
        fill = ComboFill(
            ts=datetime(2026, 4, 1, 10, 0),
            action=Action.OPEN,
            legs=(leg(22300.0, OptionType.PUT, Direction.SHORT, price=290.0),),
            net_premium=premium,
            costs=0.0,
        )
        portfolio.open_combo(fill)
        assert portfolio.margin_used == pytest.approx(0.12 * 22300.0 * LOT)
        assert portfolio.buying_power == pytest.approx(200_000.0 + premium - 0.12 * 22300.0 * LOT)
