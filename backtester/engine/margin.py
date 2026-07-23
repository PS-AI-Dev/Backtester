"""Margin models (SPEC §7).

Margin here means: the worst possible FUTURE cash outflow a combo can still
produce, blocked while it stays open. Entry premium is excluded — it already
moved through cash when the combo opened — so buying power drops by exactly
the combo's maximum possible loss, with no double-counting for debit combos
(a debit spread's max loss is prepaid; it blocks no additional margin).

The requirement is computed once from the opening fill and held constant
until close (no mark-to-market re-margining). Models are swappable (OCP):
the naked-leg approximation below is explicitly a placeholder for a real
SPAN formula.
"""

from abc import ABC, abstractmethod
from typing import Sequence

from backtester.contracts.contract import OptionType
from backtester.engine.execution import FilledLeg
from backtester.strategy.orders import Direction


class MarginModel(ABC):
    """Computes the margin a combo blocks while it stays open."""

    @abstractmethod
    def requirement(self, legs: Sequence[FilledLeg]) -> float: ...


class TieredMarginModel(MarginModel):
    """The two-tier model of SPEC §7.

    **Defined-risk tier** — single underlying, single expiry, and every short
    leg's quantity covered by long legs of the same option type: margin is
    the worst settlement outflow over all expiry spot levels (the payoff is
    piecewise linear, so checking S = 0 and every strike suffices). This
    yields width × lot − nothing-extra for credit spreads, zero for debit
    combos and long-only combos, and generalizes to condors, butterflies,
    and covered ratios without shape-specific formulas.

    **Naked tier** — everything else, including multi-expiry combos such as
    calendars (an expiry-payoff max loss is not well-defined across expiries,
    so they are treated conservatively): ``naked_rate`` × strike × lot ×
    quantity per short leg; long legs add nothing. Strike notional stands in
    for spot notional to keep this model free of market-data dependencies —
    part of the documented SPEC §11.1 approximation (chosen: 12%).
    """

    def __init__(self, naked_rate: float) -> None:
        if naked_rate < 0:
            raise ValueError(f"naked margin rate must be non-negative: {naked_rate}")
        self._naked_rate = naked_rate

    def requirement(self, legs: Sequence[FilledLeg]) -> float:
        if self._is_defined_risk(legs):
            return self._max_settlement_outflow(legs)
        return sum(
            self._naked_rate * leg.contract.strike * leg.lot_size * leg.quantity
            for leg in legs
            if leg.direction is Direction.SHORT
        )

    @staticmethod
    def _is_defined_risk(legs: Sequence[FilledLeg]) -> bool:
        if len({leg.contract.underlying for leg in legs}) > 1:
            return False
        if len({leg.contract.expiry for leg in legs}) > 1:
            return False
        for option_type in OptionType:
            short_qty = sum(
                leg.quantity for leg in legs
                if leg.direction is Direction.SHORT and leg.contract.option_type is option_type
            )
            long_qty = sum(
                leg.quantity for leg in legs
                if leg.direction is Direction.LONG and leg.contract.option_type is option_type
            )
            if short_qty > long_qty:
                return False
        return True

    @classmethod
    def _max_settlement_outflow(cls, legs: Sequence[FilledLeg]) -> float:
        spot_candidates = {0.0} | {leg.contract.strike for leg in legs}
        worst = min(cls._settlement_value(legs, spot) for spot in spot_candidates)
        return max(0.0, -worst)

    @staticmethod
    def _settlement_value(legs: Sequence[FilledLeg], spot: float) -> float:
        total = 0.0
        for leg in legs:
            if leg.contract.option_type is OptionType.CALL:
                intrinsic = max(0.0, spot - leg.contract.strike)
            else:
                intrinsic = max(0.0, leg.contract.strike - spot)
            sign = 1.0 if leg.direction is Direction.LONG else -1.0
            total += sign * intrinsic * leg.lot_size * leg.quantity
        return total
