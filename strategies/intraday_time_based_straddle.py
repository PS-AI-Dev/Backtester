"""Intraday time-based short straddle — a fresh trade every trading day.

Logic:
- Every trading day of the month (not just once at the start), sells 1 ATM
  call and 1 ATM put on the month's final expiry at `entry_time`.
- Buys them back (closes the combo) the same day at `exit_time`, regardless
  of profit or loss — a pure time-based exit, no price-based rule.
- If either leg isn't priced yet at the target entry time, retries on later
  bars of that same day (up to `exit_time`); if the day ends with no fill,
  that day is skipped — no carry-over into the next day.
- Never holds a position overnight, so it is always flat by month end.
"""

from datetime import date, time
from typing import Optional, Sequence

from backtester.contracts.contract import OptionContract, OptionType
from backtester.strategy.base import MarketView, Strategy
from backtester.strategy.orders import Action, ComboOrder, Direction, LegOrder

NAME = "Intraday time-based short straddle"
DESCRIPTION = "Sells an ATM straddle every day at a fixed entry time, closes it at a fixed exit time."
PARAMS = [
    {"name": "quantity", "label": "Lots per leg", "type": "int", "default": 1},
    {"name": "strike_step", "label": "Strike interval", "type": "int", "default": 50},
    {"name": "entry_hour", "label": "Entry hour (24h)", "type": "int", "default": 9},
    {"name": "entry_minute", "label": "Entry minute", "type": "int", "default": 20},
    {"name": "exit_hour", "label": "Exit hour (24h)", "type": "int", "default": 15},
    {"name": "exit_minute", "label": "Exit minute", "type": "int", "default": 15},
]


class IntradayTimeBasedStraddle(Strategy):
    def __init__(
        self,
        month,
        quantity: int,
        strike_step: int,
        entry_hour: int,
        entry_minute: int,
        exit_hour: int,
        exit_minute: int,
    ) -> None:
        self._month = month
        self._quantity = quantity
        self._step = strike_step
        self._entry_time = time(entry_hour, entry_minute)
        self._exit_time = time(exit_hour, exit_minute)
        self._call: Optional[OptionContract] = None
        self._put: Optional[OptionContract] = None
        self._traded_date: Optional[date] = None  # date this day's combo was opened (and/or closed)

    def on_bar(self, market: MarketView) -> Sequence[ComboOrder]:
        ts = market.ts
        if (ts.year, ts.month) != (self._month.year, self._month.month):
            return []
        if self._call is not None:
            return self._maybe_exit(ts)
        return self._maybe_enter(market, ts)

    def _maybe_enter(self, market: MarketView, ts) -> Sequence[ComboOrder]:
        if ts.date() == self._traded_date:
            return []  # already traded (and exited) today
        if ts.time() < self._entry_time or ts.time() >= self._exit_time:
            return []
        atm = round(market.spot(self._month.symbol) / self._step) * self._step
        call = OptionContract(self._month.symbol, self._month.expiry, float(atm), OptionType.CALL)
        put = OptionContract(self._month.symbol, self._month.expiry, float(atm), OptionType.PUT)
        if market.option_price(call) is None or market.option_price(put) is None:
            return []  # not priced yet; retry on a later bar today (still before exit_time)
        self._call, self._put = call, put
        self._traded_date = ts.date()
        return [
            ComboOrder(
                Action.OPEN,
                [
                    LegOrder(call, Direction.SHORT, self._quantity),
                    LegOrder(put, Direction.SHORT, self._quantity),
                ],
            )
        ]

    def _maybe_exit(self, ts) -> Sequence[ComboOrder]:
        if ts.time() < self._exit_time:
            return []
        call, put = self._call, self._put
        self._call = self._put = None
        return [
            ComboOrder(
                Action.CLOSE,
                [
                    LegOrder(call, Direction.SHORT, self._quantity),
                    LegOrder(put, Direction.SHORT, self._quantity),
                ],
            )
        ]


def create(params: dict, month) -> Strategy:
    return IntradayTimeBasedStraddle(
        month,
        quantity=int(params["quantity"]),
        strike_step=int(params["strike_step"]),
        entry_hour=int(params["entry_hour"]),
        entry_minute=int(params["entry_minute"]),
        exit_hour=int(params["exit_hour"]),
        exit_minute=int(params["exit_minute"]),
    )
