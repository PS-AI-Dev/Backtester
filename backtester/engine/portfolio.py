"""Account simulation: cash, open combo positions, buying power (SPEC §6).

Buying power = cash − margin blocked by open combos. An open that would push
buying power below zero is rejected whole, never auto-reduced — sizing is the
strategy's decision (SPEC §5). Closes always execute (an exit is never
refused), so cash can go negative on an adverse buyback; margin-call or
forced-liquidation simulation is out of scope.

A CLOSE fill is matched to the oldest open position (FIFO) whose legs are the
same multiset of (contract, direction, quantity) — combos close as a unit
(SPEC §2), so there are no partial closes.
"""

from collections import Counter
from dataclasses import dataclass
from datetime import datetime
from typing import Sequence

from backtester.engine.execution import ComboFill, FilledLeg
from backtester.engine.margin import MarginModel
from backtester.strategy.orders import Action

# Tolerance for float error when a trade exactly exhausts buying power.
_EPSILON = 1e-9


class InsufficientBuyingPowerError(Exception):
    """Opening the combo would push buying power below zero."""


class NoMatchingPositionError(Exception):
    """A CLOSE fill matches no open position."""


@dataclass(frozen=True, eq=False)  # identity equality: two like combos may both be open
class ComboPosition:
    legs: tuple[FilledLeg, ...]
    opened_at: datetime
    entry_cash_flow: float  # signed premium net of costs
    margin_requirement: float


@dataclass(frozen=True, eq=False)
class ClosedTrade:
    position: ComboPosition
    closed_at: datetime
    exit_cash_flow: float  # signed premium net of costs
    realized_pnl: float  # entry_cash_flow + exit_cash_flow


class Portfolio:
    def __init__(self, initial_cash: float, margin_model: MarginModel) -> None:
        if initial_cash < 0:
            raise ValueError(f"initial cash must be non-negative: {initial_cash}")
        self._cash = initial_cash
        self._margin_model = margin_model
        self._open: list[ComboPosition] = []
        self._closed: list[ClosedTrade] = []

    @property
    def cash(self) -> float:
        return self._cash

    @property
    def margin_used(self) -> float:
        return sum(position.margin_requirement for position in self._open)

    @property
    def buying_power(self) -> float:
        return self._cash - self.margin_used

    @property
    def open_positions(self) -> tuple[ComboPosition, ...]:
        return tuple(self._open)

    @property
    def closed_trades(self) -> tuple[ClosedTrade, ...]:
        return tuple(self._closed)

    def open_combo(self, fill: ComboFill) -> ComboPosition:
        if fill.action is not Action.OPEN:
            raise ValueError(f"open_combo requires an OPEN fill, got {fill.action}")
        requirement = self._margin_model.requirement(fill.legs)
        cash_flow = fill.net_premium - fill.costs
        new_cash = self._cash + cash_flow
        if new_cash - (self.margin_used + requirement) < -_EPSILON:
            raise InsufficientBuyingPowerError(
                f"combo needs {requirement:.2f} margin and {-cash_flow:.2f} cash; "
                f"buying power is {self.buying_power:.2f}"
            )
        position = ComboPosition(
            legs=fill.legs,
            opened_at=fill.ts,
            entry_cash_flow=cash_flow,
            margin_requirement=requirement,
        )
        self._cash = new_cash
        self._open.append(position)
        return position

    def close_combo(self, fill: ComboFill) -> ClosedTrade:
        if fill.action is not Action.CLOSE:
            raise ValueError(f"close_combo requires a CLOSE fill, got {fill.action}")
        position = self._find_match(fill.legs)
        cash_flow = fill.net_premium - fill.costs
        self._cash += cash_flow
        self._open.remove(position)
        trade = ClosedTrade(
            position=position,
            closed_at=fill.ts,
            exit_cash_flow=cash_flow,
            realized_pnl=position.entry_cash_flow + cash_flow,
        )
        self._closed.append(trade)
        return trade

    def settle_combo(
        self,
        position: ComboPosition,
        settlement_cash_flow: float,
        ts: datetime,
        residual_legs: Sequence[FilledLeg] = (),
    ) -> "ClosedTrade | ComboPosition":
        """Applies expiry cash settlement (SPEC §8) to an open position.

        With no residual legs the position closes. A partially expired combo
        is replaced by a residual position that carries the combined cash
        flows — so its eventual close realizes the whole combo's P&L — with
        margin recomputed for the remaining legs. Settlement is a cash event,
        not a trade: no execution costs, and it is never blocked.
        """
        if position not in self._open:
            raise NoMatchingPositionError("position is not open in this portfolio")
        self._cash += settlement_cash_flow
        self._open.remove(position)
        if residual_legs:
            residual = ComboPosition(
                legs=tuple(residual_legs),
                opened_at=position.opened_at,
                entry_cash_flow=position.entry_cash_flow + settlement_cash_flow,
                margin_requirement=self._margin_model.requirement(tuple(residual_legs)),
            )
            self._open.append(residual)
            return residual
        trade = ClosedTrade(
            position=position,
            closed_at=ts,
            exit_cash_flow=settlement_cash_flow,
            realized_pnl=position.entry_cash_flow + settlement_cash_flow,
        )
        self._closed.append(trade)
        return trade

    def _find_match(self, legs: Sequence[FilledLeg]) -> ComboPosition:
        key = _legs_key(legs)
        for position in self._open:  # insertion order, so oldest match wins
            if _legs_key(position.legs) == key:
                return position
        raise NoMatchingPositionError(f"no open position matches legs {key}")


def _legs_key(legs: Sequence[FilledLeg]) -> Counter:
    return Counter((leg.contract, leg.direction, leg.quantity) for leg in legs)
