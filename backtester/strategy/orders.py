"""Order value objects a strategy emits (SPEC §5).

A combo's legs open and close together as a unit (SPEC §2), so ``action``
lives on the combo: an OPEN establishes every leg, a CLOSE unwinds every leg.
Legs always state the position's held direction — a CLOSE re-states the
directions as held, and the engine performs the opposite trades.

``quantity`` is an explicit number of contracts (lots): premium is quoted per
unit of underlying and one contract covers ``lot_size`` units, so the cash
impact of a fill is price × lot_size × quantity. Lot-size lookup is the
engine's job, never the strategy's. Sizing is entirely the strategy author's
decision — the engine never computes it (SPEC §5).
"""

from dataclasses import dataclass
from enum import Enum

from backtester.contracts.contract import OptionContract


class Action(Enum):
    OPEN = "open"
    CLOSE = "close"


class Direction(Enum):
    LONG = "long"
    SHORT = "short"


@dataclass(frozen=True)
class LegOrder:
    contract: OptionContract
    direction: Direction
    quantity: int

    def __post_init__(self) -> None:
        if not isinstance(self.quantity, int) or isinstance(self.quantity, bool):
            raise TypeError(f"quantity must be a whole number of contracts: {self.quantity!r}")
        if self.quantity < 1:
            raise ValueError(f"quantity must be positive: {self.quantity}")


@dataclass(frozen=True)
class ComboOrder:
    action: Action
    legs: tuple[LegOrder, ...]  # any iterable accepted; stored as a tuple

    def __post_init__(self) -> None:
        object.__setattr__(self, "legs", tuple(self.legs))
        if not self.legs:
            raise ValueError("a combo order must have at least one leg")
