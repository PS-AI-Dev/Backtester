from datetime import date, datetime

import pytest

from backtester.contracts.contract import OptionContract, OptionType
from backtester.data.prices import ForwardFillPriceResolver
from backtester.engine.execution import ExecutionModel, UnpricedContractError
from backtester.reference.lot_size import LotSizeEntry, LotSizeTable
from backtester.strategy.orders import Action, ComboOrder, Direction, LegOrder

PUT_22300 = OptionContract("NIFTY", date(2026, 5, 5), 22300.0, OptionType.PUT)
CALL_22500 = OptionContract("NIFTY", date(2026, 4, 7), 22500.0, OptionType.CALL)
NEVER_TRADED = OptionContract("NIFTY", date(2026, 4, 7), 24000.0, OptionType.CALL)

T0 = datetime(2026, 4, 1, 9, 15)
T1 = datetime(2026, 4, 1, 12, 0)


@pytest.fixture
def model() -> ExecutionModel:
    resolver = ForwardFillPriceResolver(
        {
            PUT_22300: [(datetime(2026, 4, 1, 10, 56), 290.0)],
            CALL_22500: [(T0, 180.0)],
            NEVER_TRADED: [(datetime(2026, 4, 2, 9, 15), 10.0)],
        }
    )
    # Lot size 65 for NIFTY, as current; table is swappable per SPEC §2.
    lots = LotSizeTable([LotSizeEntry("NIFTY", date(2026, 1, 1), None, 65)])
    return ExecutionModel(resolver, lots, cost_rate=0.001)


class TestSingleLegFills:
    def test_open_long_pays_premium(self, model):
        order = ComboOrder(Action.OPEN, [LegOrder(CALL_22500, Direction.LONG, 1)])
        fill = model.fill(order, T1)
        assert fill.legs[0].price == 180.0
        assert fill.legs[0].lot_size == 65
        assert fill.net_premium == -180.0 * 65
        assert fill.costs == pytest.approx(0.001 * 180.0 * 65)

    def test_open_short_receives_premium(self, model):
        order = ComboOrder(Action.OPEN, [LegOrder(CALL_22500, Direction.SHORT, 1)])
        fill = model.fill(order, T1)
        assert fill.net_premium == 180.0 * 65

    def test_close_long_receives_premium(self, model):
        order = ComboOrder(Action.CLOSE, [LegOrder(CALL_22500, Direction.LONG, 1)])
        fill = model.fill(order, T1)
        assert fill.net_premium == 180.0 * 65

    def test_close_short_pays_premium(self, model):
        order = ComboOrder(Action.CLOSE, [LegOrder(CALL_22500, Direction.SHORT, 1)])
        fill = model.fill(order, T1)
        assert fill.net_premium == -180.0 * 65

    def test_quantity_scales_premium_and_costs(self, model):
        order = ComboOrder(Action.OPEN, [LegOrder(CALL_22500, Direction.LONG, 3)])
        fill = model.fill(order, T1)
        assert fill.net_premium == -180.0 * 65 * 3
        assert fill.costs == pytest.approx(0.001 * 180.0 * 65 * 3)

    def test_fill_uses_forward_filled_price(self, model):
        # PUT_22300 last traded 10:56 at 290; a noon fill uses that price.
        order = ComboOrder(Action.OPEN, [LegOrder(PUT_22300, Direction.LONG, 1)])
        fill = model.fill(order, T1)
        assert fill.legs[0].price == 290.0


class TestMultiLegFills:
    def test_net_premium_nets_across_legs(self, model):
        # Sell the put (+290), buy the call (−180): net credit of 110/unit.
        order = ComboOrder(
            Action.OPEN,
            [
                LegOrder(PUT_22300, Direction.SHORT, 1),
                LegOrder(CALL_22500, Direction.LONG, 1),
            ],
        )
        fill = model.fill(order, T1)
        assert fill.net_premium == pytest.approx((290.0 - 180.0) * 65)

    def test_costs_apply_to_gross_notional_per_leg(self, model):
        order = ComboOrder(
            Action.OPEN,
            [
                LegOrder(PUT_22300, Direction.SHORT, 1),
                LegOrder(CALL_22500, Direction.LONG, 1),
            ],
        )
        fill = model.fill(order, T1)
        assert fill.costs == pytest.approx(0.001 * (290.0 + 180.0) * 65)

    def test_any_unpriced_leg_rejects_whole_combo(self, model):
        order = ComboOrder(
            Action.OPEN,
            [
                LegOrder(CALL_22500, Direction.LONG, 1),
                LegOrder(NEVER_TRADED, Direction.SHORT, 1),  # first trades 2 Apr
            ],
        )
        with pytest.raises(UnpricedContractError):
            model.fill(order, T1)


class TestValidation:
    def test_negative_cost_rate_rejected(self, model):
        with pytest.raises(ValueError):
            ExecutionModel(model._prices, model._lot_sizes, cost_rate=-0.001)

    def test_zero_cost_rate_means_free_execution(self):
        resolver = ForwardFillPriceResolver({CALL_22500: [(T0, 180.0)]})
        lots = LotSizeTable([LotSizeEntry("NIFTY", date(2026, 1, 1), None, 65)])
        model = ExecutionModel(resolver, lots, cost_rate=0.0)
        fill = model.fill(ComboOrder(Action.OPEN, [LegOrder(CALL_22500, Direction.LONG, 1)]), T1)
        assert fill.costs == 0.0
