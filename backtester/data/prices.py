"""Forward-fill price resolution (SPEC §3.3).

Option prices only update on an actual trade, so "price of contract X at
time T" means: the last traded price at or before T, carried forward
(unbounded, including across day boundaries) until the next trade. Before a
contract's first recorded trade its price is unknown — ``None``, never a
guess.
"""

from abc import ABC, abstractmethod
from bisect import bisect_right
from datetime import datetime
from typing import Iterable, Mapping, Optional

import pandas as pd

from backtester.contracts.contract import OptionContract, OptionType


class PriceSource(ABC):
    """Minimal price-lookup interface consumers depend on (ISP/DIP)."""

    @abstractmethod
    def price_at(self, contract: OptionContract, ts: datetime) -> Optional[float]:
        """Last traded price of ``contract`` at or before ``ts``; ``None`` if
        it has not traded yet by ``ts``."""


class ForwardFillSeries:
    """Forward-filled price series for a single contract."""

    def __init__(self, observations: Iterable[tuple[datetime, float]]):
        pairs = sorted(observations, key=lambda pair: pair[0])
        self._timestamps = [ts for ts, _ in pairs]
        self._prices = [price for _, price in pairs]
        for earlier, later in zip(self._timestamps, self._timestamps[1:]):
            if earlier == later:
                raise ValueError(f"duplicate observation timestamp: {earlier}")

    def price_at(self, ts: datetime) -> Optional[float]:
        index = bisect_right(self._timestamps, ts)
        if index == 0:
            return None
        return self._prices[index - 1]


class ForwardFillPriceResolver(PriceSource):
    """Forward-fill lookup across many contracts.

    Asking about a contract with no series at all is a programming error and
    raises ``KeyError`` — distinct from a known contract that simply has not
    traded yet by ``ts``, which returns ``None``.
    """

    def __init__(
        self, observations: Mapping[OptionContract, Iterable[tuple[datetime, float]]]
    ):
        self._series = {
            contract: ForwardFillSeries(obs) for contract, obs in observations.items()
        }

    @classmethod
    def from_frame(cls, ticks: pd.DataFrame) -> "ForwardFillPriceResolver":
        """Builds a resolver from normalized option ticks (the option-tick
        schema of SPEC §4.2: contract-identity columns plus ``ts``/``close``,
        one row per traded minute)."""
        observations: dict[OptionContract, list[tuple[datetime, float]]] = {}
        for (underlying, expiry, strike, option_type), group in ticks.groupby(
            ["underlying", "expiry", "strike", "option_type"], sort=False
        ):
            contract = OptionContract(
                underlying=underlying,
                expiry=pd.Timestamp(expiry).date(),
                strike=float(strike),
                option_type=OptionType(option_type),
            )
            observations[contract] = list(zip(group["ts"], group["close"]))
        return cls(observations)

    def price_at(self, contract: OptionContract, ts: datetime) -> Optional[float]:
        return self._series[contract].price_at(ts)
