"""The strategy-facing interface (SPEC §5).

``MarketView`` is deliberately small (ISP): it is everything a strategy may
know about the market at a point in time, and nothing about the engine's
internals. The engine implements it; tests can fake it.
"""

from abc import ABC, abstractmethod
from datetime import datetime
from typing import Optional, Sequence

from backtester.contracts.contract import OptionContract
from backtester.strategy.orders import ComboOrder


class MarketView(ABC):
    """What a strategy is allowed to see when deciding orders."""

    @property
    @abstractmethod
    def ts(self) -> datetime:
        """The current market timestamp (minute-floored, naive IST)."""

    @abstractmethod
    def spot(self, symbol: str) -> float:
        """The underlying's current price."""

    @abstractmethod
    def option_price(self, contract: OptionContract) -> Optional[float]:
        """The contract's forward-filled price (SPEC §3.3); ``None`` if it has
        not traded yet."""


class Strategy(ABC):
    """Emits combo orders in response to market state.

    ``on_bar`` is called once per engine time step (step granularity is the
    engine's decision, not the strategy's). Return an empty sequence to do
    nothing. The engine translates orders into cash, margin, and P&L — the
    strategy only decides what to trade and how much (SPEC §5).
    """

    @abstractmethod
    def on_bar(self, market: MarketView) -> Sequence[ComboOrder]: ...
