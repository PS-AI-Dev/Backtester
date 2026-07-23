import dataclasses
from datetime import date

import pytest

from backtester.contracts.contract import OptionContract, OptionType
from backtester.strategy.orders import Action, ComboOrder, Direction, LegOrder


@pytest.fixture
def call_22500() -> OptionContract:
    return OptionContract("NIFTY", date(2026, 4, 7), 22500.0, OptionType.CALL)


@pytest.fixture
def call_22700() -> OptionContract:
    return OptionContract("NIFTY", date(2026, 4, 7), 22700.0, OptionType.CALL)


class TestLegOrder:
    def test_holds_contract_direction_quantity(self, call_22500):
        leg = LegOrder(call_22500, Direction.SHORT, quantity=2)
        assert leg.contract == call_22500
        assert leg.direction is Direction.SHORT
        assert leg.quantity == 2

    @pytest.mark.parametrize("quantity", [0, -1])
    def test_nonpositive_quantity_rejected(self, call_22500, quantity):
        with pytest.raises(ValueError):
            LegOrder(call_22500, Direction.LONG, quantity=quantity)

    @pytest.mark.parametrize("quantity", [1.5, "2", True])
    def test_non_integer_quantity_rejected(self, call_22500, quantity):
        with pytest.raises(TypeError):
            LegOrder(call_22500, Direction.LONG, quantity=quantity)

    def test_immutable(self, call_22500):
        leg = LegOrder(call_22500, Direction.LONG, quantity=1)
        with pytest.raises(dataclasses.FrozenInstanceError):
            leg.quantity = 5


class TestComboOrder:
    def test_vertical_spread(self, call_22500, call_22700):
        combo = ComboOrder(
            Action.OPEN,
            [
                LegOrder(call_22500, Direction.SHORT, quantity=1),
                LegOrder(call_22700, Direction.LONG, quantity=1),
            ],
        )
        assert combo.action is Action.OPEN
        assert len(combo.legs) == 2
        assert isinstance(combo.legs, tuple)

    def test_legs_preserve_order(self, call_22500, call_22700):
        legs = [
            LegOrder(call_22700, Direction.LONG, quantity=1),
            LegOrder(call_22500, Direction.SHORT, quantity=1),
        ]
        combo = ComboOrder(Action.CLOSE, legs)
        assert [leg.contract for leg in combo.legs] == [call_22700, call_22500]

    def test_empty_legs_rejected(self):
        with pytest.raises(ValueError):
            ComboOrder(Action.OPEN, [])

    def test_immutable(self, call_22500):
        combo = ComboOrder(Action.OPEN, [LegOrder(call_22500, Direction.LONG, quantity=1)])
        with pytest.raises(dataclasses.FrozenInstanceError):
            combo.action = Action.CLOSE

    def test_value_equality(self, call_22500):
        legs = [LegOrder(call_22500, Direction.LONG, quantity=1)]
        assert ComboOrder(Action.OPEN, legs) == ComboOrder(Action.OPEN, legs)
        assert ComboOrder(Action.OPEN, legs) != ComboOrder(Action.CLOSE, legs)
