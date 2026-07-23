"""Monthly short ATM straddle — the validated first strategy.

Sells one ATM call + put on the month's final expiry at the first
opportunity at/after 09:20 on the month's first trading day, holds to
expiration; the engine settles it. Flat by month end (settlement), so it
satisfies the runner's chunk contract.
"""

from datetime import time
from typing import Sequence

from backtester.contracts.contract import OptionContract, OptionType
from backtester.strategy.base import MarketView, Strategy
from backtester.strategy.orders import Action, ComboOrder, Direction, LegOrder

NAME = "Monthly short ATM straddle"
DESCRIPTION = (
    "Sell 1 ATM call + put on the month's final expiry at the month's first "
    "priced opportunity after 09:20; hold to expiration."
)
PARAMS = [
    {"name": "quantity", "label": "Lots per leg", "type": "int", "default": 1},
    {"name": "strike_step", "label": "Strike interval", "type": "int", "default": 50},
]


class MonthlyShortStraddle(Strategy):
    def __init__(self, month, quantity: int, strike_step: int) -> None:
        self._month = month
        self._quantity = quantity
        self._step = strike_step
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
        for offset in (0, self._step, -self._step, 2 * self._step, -2 * self._step):
            strike = float(atm + offset)
            call = OptionContract(self._month.symbol, self._month.expiry, strike, OptionType.CALL)
            put = OptionContract(self._month.symbol, self._month.expiry, strike, OptionType.PUT)
            if market.option_price(call) is not None and market.option_price(put) is not None:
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
        return []  # ATM neighbourhood not priced yet; retry next bar


def create(params: dict, month) -> Strategy:
    return MonthlyShortStraddle(
        month, quantity=int(params["quantity"]), strike_step=int(params["strike_step"])
    )
