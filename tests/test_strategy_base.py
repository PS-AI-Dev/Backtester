from datetime import date, datetime
from typing import Optional, Sequence

import pytest

from backtester.contracts.contract import OptionContract, OptionType
from backtester.strategy.base import MarketView, Strategy
from backtester.strategy.orders import Action, ComboOrder, Direction, LegOrder


class FakeMarketView(MarketView):
    """Test double: fixed spot and option prices."""

    def __init__(self, ts: datetime, spot: float, option_prices: dict):
        self._ts = ts
        self._spot = spot
        self._option_prices = option_prices

    @property
    def ts(self) -> datetime:
        return self._ts

    def spot(self, symbol: str) -> float:
        return self._spot

    def option_price(self, contract: OptionContract) -> Optional[float]:
        return self._option_prices.get(contract)


class BuyPutWhenSpotDrops(Strategy):
    """Minimal concrete strategy for exercising the interface."""

    def __init__(self, trigger: float, put: OptionContract):
        self._trigger = trigger
        self._put = put

    def on_bar(self, market: MarketView) -> Sequence[ComboOrder]:
        if market.spot("NIFTY") < self._trigger and market.option_price(self._put) is not None:
            return [ComboOrder(Action.OPEN, [LegOrder(self._put, Direction.LONG, quantity=1)])]
        return []


@pytest.fixture
def put_22300() -> OptionContract:
    return OptionContract("NIFTY", date(2026, 5, 5), 22300.0, OptionType.PUT)


def test_strategy_abc_is_not_instantiable():
    with pytest.raises(TypeError):
        Strategy()


def test_market_view_abc_is_not_instantiable():
    with pytest.raises(TypeError):
        MarketView()


def test_concrete_strategy_works_through_base_type(put_22300):
    strategy: Strategy = BuyPutWhenSpotDrops(trigger=22800.0, put=put_22300)
    view = FakeMarketView(datetime(2026, 4, 1, 10, 56), spot=22750.0, option_prices={put_22300: 290.1})
    orders = strategy.on_bar(view)
    assert len(orders) == 1
    assert orders[0].action is Action.OPEN
    assert orders[0].legs[0].contract == put_22300


def test_strategy_can_do_nothing(put_22300):
    strategy: Strategy = BuyPutWhenSpotDrops(trigger=22800.0, put=put_22300)
    calm_market = FakeMarketView(datetime(2026, 4, 1, 10, 56), spot=22900.0, option_prices={put_22300: 290.1})
    assert list(strategy.on_bar(calm_market)) == []


def test_strategy_holds_off_while_contract_unpriced(put_22300):
    strategy: Strategy = BuyPutWhenSpotDrops(trigger=22800.0, put=put_22300)
    unpriced = FakeMarketView(datetime(2026, 4, 1, 9, 15), spot=22750.0, option_prices={})
    assert list(strategy.on_bar(unpriced)) == []
