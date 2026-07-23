"""Monthly short straddle with a profit-target / stop-loss exit.

Logic:
- Sell 1 ATM call and 1 ATM put on the month's final expiry, entering at the
  first priced opportunity at/after 09:20 on the month's first trading day
  (same entry rule as the plain monthly straddle).
- Track the combined entry premium (call + put).
- On every later bar, compare the combined current premium to the entry
  premium:
  - Decayed to `profit_target_pct` or less of entry -> close for a profit.
  - Grown to `stop_loss_pct` or more of entry -> close for a loss.
- If neither trigger fires, hold to expiration and let the engine settle it.
- Only ever holds one straddle per month — no re-entry after an early exit.
"""

from datetime import time
from typing import Optional, Sequence

from backtester.contracts.contract import OptionContract, OptionType
from backtester.strategy.base import MarketView, Strategy
from backtester.strategy.orders import Action, ComboOrder, Direction, LegOrder

NAME = "Monthly short straddle (profit target / stop loss)"
DESCRIPTION = (
    "Sell 1 ATM call + put on the month's final expiry; exit early on a profit "
    "target or stop loss, otherwise hold to expiration."
)
PARAMS = [
    {"name": "quantity", "label": "Lots per leg", "type": "int", "default": 1},
    {"name": "strike_step", "label": "Strike interval", "type": "int", "default": 50},
    {"name": "profit_target_pct", "label": "Exit at % of entry premium (profit)", "type": "float", "default": 50},
    {"name": "stop_loss_pct", "label": "Exit at % of entry premium (loss)", "type": "float", "default": 200},
]


class StraddleWithTargets(Strategy):
    def __init__(
        self, month, quantity: int, strike_step: int, profit_target_pct: float, stop_loss_pct: float
    ) -> None:
        self._month = month
        self._quantity = quantity
        self._step = strike_step
        self._profit_target = profit_target_pct / 100.0
        self._stop_loss = stop_loss_pct / 100.0
        self._call: Optional[OptionContract] = None
        self._put: Optional[OptionContract] = None
        self._entry_premium: Optional[float] = None
        self._exited = False

    def on_bar(self, market: MarketView) -> Sequence[ComboOrder]:
        ts = market.ts
        if (ts.year, ts.month) != (self._month.year, self._month.month) or ts.date() > self._month.expiry:
            return []
        if self._exited:
            return []
        if self._call is None:
            return self._try_enter(market, ts)
        return self._check_exit(market)

    def _try_enter(self, market: MarketView, ts) -> Sequence[ComboOrder]:
        if ts.time() < time(9, 20) or ts.date() >= self._month.expiry:
            return []
        atm = round(market.spot(self._month.symbol) / self._step) * self._step
        for offset in (0, self._step, -self._step, 2 * self._step, -2 * self._step):
            strike = float(atm + offset)
            call = OptionContract(self._month.symbol, self._month.expiry, strike, OptionType.CALL)
            put = OptionContract(self._month.symbol, self._month.expiry, strike, OptionType.PUT)
            call_price = market.option_price(call)
            put_price = market.option_price(put)
            if call_price is not None and put_price is not None:
                self._call, self._put = call, put
                self._entry_premium = call_price + put_price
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

    def _check_exit(self, market: MarketView) -> Sequence[ComboOrder]:
        call_price = market.option_price(self._call)
        put_price = market.option_price(self._put)
        if call_price is None or put_price is None:
            return []  # a leg hasn't traded on this bar; wait
        current = call_price + put_price
        hit_target = current <= self._entry_premium * self._profit_target
        hit_stop = current >= self._entry_premium * self._stop_loss
        if not (hit_target or hit_stop):
            return []
        self._exited = True
        return [
            ComboOrder(
                Action.CLOSE,
                [
                    LegOrder(self._call, Direction.SHORT, self._quantity),
                    LegOrder(self._put, Direction.SHORT, self._quantity),
                ],
            )
        ]


def create(params: dict, month) -> Strategy:
    return StraddleWithTargets(
        month,
        quantity=int(params["quantity"]),
        strike_step=int(params["strike_step"]),
        profit_target_pct=float(params["profit_target_pct"]),
        stop_loss_pct=float(params["stop_loss_pct"]),
    )
