"""Execution: combo orders → fills at forward-filled prices (SPEC §6).

Fill price is the contract's last traded price at the fill timestamp (SPEC
§3.3). Costs model commission + slippage as a flat percentage of traded
notional (price × lot_size × quantity), applied on every leg execution.

``net_premium`` is the signed premium cash flow from the account's
perspective, before costs: cash comes in when selling premium (opening a
short leg, or selling out of a long leg on close) and goes out when buying.
"""

from dataclasses import dataclass
from datetime import datetime

from backtester.contracts.contract import OptionContract
from backtester.data.prices import PriceSource
from backtester.reference.lot_size import LotSizeTable
from backtester.strategy.orders import Action, ComboOrder, Direction


class UnpricedContractError(Exception):
    """A leg's contract has not traded yet at the requested fill time."""


@dataclass(frozen=True)
class FilledLeg:
    contract: OptionContract
    direction: Direction
    quantity: int
    price: float
    lot_size: int

    @property
    def notional(self) -> float:
        return self.price * self.lot_size * self.quantity


@dataclass(frozen=True)
class ComboFill:
    ts: datetime
    action: Action
    legs: tuple[FilledLeg, ...]
    net_premium: float
    costs: float


class ExecutionModel:
    """Fills whole combos atomically: if any leg is unpriced, nothing fills."""

    def __init__(self, prices: PriceSource, lot_sizes: LotSizeTable, cost_rate: float) -> None:
        if cost_rate < 0:
            raise ValueError(f"cost rate must be non-negative: {cost_rate}")
        self._prices = prices
        self._lot_sizes = lot_sizes
        self._cost_rate = cost_rate

    def fill(self, order: ComboOrder, ts: datetime) -> ComboFill:
        filled = []
        for leg in order.legs:
            price = self._prices.price_at(leg.contract, ts)
            if price is None:
                raise UnpricedContractError(
                    f"{leg.contract.ticker or leg.contract} has not traded by {ts}"
                )
            lot_size = self._lot_sizes.lot_size(leg.contract.underlying, ts.date())
            filled.append(FilledLeg(leg.contract, leg.direction, leg.quantity, price, lot_size))
        net_premium = sum(
            leg.notional if self._receives_premium(leg.direction, order.action) else -leg.notional
            for leg in filled
        )
        costs = self._cost_rate * sum(leg.notional for leg in filled)
        return ComboFill(ts, order.action, tuple(filled), net_premium, costs)

    @staticmethod
    def _receives_premium(direction: Direction, action: Action) -> bool:
        # Selling premium: opening a short leg, or selling a long leg on close.
        return (direction is Direction.SHORT) == (action is Action.OPEN)
