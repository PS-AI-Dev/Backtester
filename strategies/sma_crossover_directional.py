"""SMA crossover directional option buyer (indicator-based).

Logic:
- Maintains a rolling simple moving average of the underlying's spot price
  over `fast_period` and `slow_period` bars (updated every bar of the month).
- On a bullish crossover (fast average crosses above slow) with no call
  already open: buys 1 ATM call, closing any open put first.
- On a bearish crossover (fast crosses below slow) with no put already open:
  buys 1 ATM put, closing any open call first.
- Only one directional leg is open at a time; the strike is picked fresh
  (nearest ATM at that moment) on every new entry.
- Never opens a new position on the month's expiry date itself.
- Any position still open at month end is held to expiration and cash-
  settled by the engine (SPEC S8) — no explicit end-of-month close.
"""

from collections import deque
from enum import Enum
from typing import Optional, Sequence

from backtester.contracts.contract import OptionContract, OptionType
from backtester.strategy.base import MarketView, Strategy
from backtester.strategy.orders import Action, ComboOrder, Direction, LegOrder

NAME = "SMA crossover (directional option buyer)"
DESCRIPTION = "Buys ATM calls/puts on a fast/slow SMA crossover of the underlying spot."
PARAMS = [
    {"name": "quantity", "label": "Lots", "type": "int", "default": 1},
    {"name": "strike_step", "label": "Strike interval", "type": "int", "default": 50},
    {"name": "fast_period", "label": "Fast SMA period (bars)", "type": "int", "default": 9},
    {"name": "slow_period", "label": "Slow SMA period (bars)", "type": "int", "default": 21},
]


class _Side(Enum):
    CALL = "call"
    PUT = "put"


class SmaCrossoverDirectional(Strategy):
    def __init__(self, month, quantity: int, strike_step: int, fast_period: int, slow_period: int) -> None:
        if fast_period >= slow_period:
            raise ValueError("fast_period must be shorter than slow_period")
        self._month = month
        self._quantity = quantity
        self._step = strike_step
        self._fast_period = fast_period
        self._slow_period = slow_period
        self._prices: "deque[float]" = deque(maxlen=slow_period)
        self._prev_fast: Optional[float] = None
        self._prev_slow: Optional[float] = None
        self._side: Optional[_Side] = None
        self._contract: Optional[OptionContract] = None

    def on_bar(self, market: MarketView) -> Sequence[ComboOrder]:
        ts = market.ts
        if (ts.year, ts.month) != (self._month.year, self._month.month):
            return []

        spot = market.spot(self._month.symbol)
        self._prices.append(spot)
        if len(self._prices) < self._slow_period:
            return []

        fast = sum(list(self._prices)[-self._fast_period :]) / self._fast_period
        slow = sum(self._prices) / self._slow_period

        orders: list[ComboOrder] = []
        if self._prev_fast is not None and self._prev_slow is not None and ts.date() < self._month.expiry:
            crossed_up = self._prev_fast <= self._prev_slow and fast > slow
            crossed_down = self._prev_fast >= self._prev_slow and fast < slow
            if crossed_up and self._side != _Side.CALL:
                orders += self._close_current()
                orders += self._open(market, spot, _Side.CALL)
            elif crossed_down and self._side != _Side.PUT:
                orders += self._close_current()
                orders += self._open(market, spot, _Side.PUT)

        self._prev_fast, self._prev_slow = fast, slow
        return orders

    def _close_current(self) -> list[ComboOrder]:
        if self._contract is None:
            return []
        combo = ComboOrder(Action.CLOSE, [LegOrder(self._contract, Direction.LONG, self._quantity)])
        self._contract = None
        self._side = None
        return [combo]

    def _open(self, market: MarketView, spot: float, side: "_Side") -> list[ComboOrder]:
        atm = round(spot / self._step) * self._step
        option_type = OptionType.CALL if side == _Side.CALL else OptionType.PUT
        contract = OptionContract(self._month.symbol, self._month.expiry, float(atm), option_type)
        if market.option_price(contract) is None:
            return []  # not priced yet; skip this signal rather than force a bad fill
        self._contract = contract
        self._side = side
        return [ComboOrder(Action.OPEN, [LegOrder(contract, Direction.LONG, self._quantity)])]


def create(params: dict, month) -> Strategy:
    return SmaCrossoverDirectional(
        month,
        quantity=int(params["quantity"]),
        strike_step=int(params["strike_step"]),
        fast_period=int(params["fast_period"]),
        slow_period=int(params["slow_period"]),
    )
