"""Monthly short strangle — sell OTM call and put on the month's final expiry.

Logic:
- Sell 1 OTM call and 1 OTM put, each offset a configurable number of strike
  steps away from the day's ATM strike, on the month's final expiry.
- Enter at the first priced opportunity at/after 09:20 on the month's first
  trading day.
- Hold to expiration; the engine settles the position.
"""

from datetime import time
from typing import Sequence

from backtester.contracts.contract import OptionContract, OptionType
from backtester.strategy.base import MarketView, Strategy
from backtester.strategy.orders import Action, ComboOrder, Direction, LegOrder

NAME = "Monthly short strangle"
DESCRIPTION = "Sell 1 OTM call + put, offset from ATM, on the month's final expiry; hold to expiration."
PARAMS = [
    {"name": "quantity", "label": "Lots per leg", "type": "int", "default": 1},
    {"name": "strike_step", "label": "Strike interval", "type": "int", "default": 50},
    {"name": "otm_steps", "label": "OTM offset (strike steps)", "type": "int", "default": 4},
]


class MonthlyShortStrangle(Strategy):
    def __init__(self, month, quantity: int, strike_step: int, otm_steps: int) -> None:
        self._month = month
        self._quantity = quantity
        self._step = strike_step
        self._otm = otm_steps
        self._entered = False

    def on_bar(self, market: MarketView) -> Sequence[ComboOrder]:
        ts = market.ts
        if (
            self._entered
            or (ts.year, ts.month) != (self._month.year, self._month.month)
            or ts.time() < time(9, 20)
            or ts.date() >= self._month.expiry
        ):
            return []
        atm = round(market.spot(self._month.symbol) / self._step) * self._step
        call = OptionContract(
            self._month.symbol, self._month.expiry, float(atm + self._otm * self._step), OptionType.CALL
        )
        put = OptionContract(
            self._month.symbol, self._month.expiry, float(atm - self._otm * self._step), OptionType.PUT
        )
        if market.option_price(call) is None or market.option_price(put) is None:
            return []  # target strikes not priced yet; retry next bar
        self._entered = True
        return [
            ComboOrder(
                Action.OPEN,
                [
                    LegOrder(call, Direction.SHORT, self._quantity),
                    LegOrder(put, Direction.SHORT, self._quantity),
                ],
            )
        ]


def create(params: dict, month) -> Strategy:
    return MonthlyShortStrangle(
        month,
        quantity=int(params["quantity"]),
        strike_step=int(params["strike_step"]),
        otm_steps=int(params["otm_steps"]),
    )
