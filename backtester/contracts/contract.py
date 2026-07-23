"""Option contract identity value object."""

from dataclasses import dataclass, field
from datetime import date
from enum import Enum


class OptionType(Enum):
    CALL = "CE"
    PUT = "PE"


@dataclass(frozen=True)
class OptionContract:
    """Immutable identity of a single option contract.

    ``ticker`` keeps the original raw string for traceability (SPEC §4.2) but
    is excluded from equality/hash: two contracts are the same instrument iff
    underlying, expiry, strike, and type match.
    """

    underlying: str
    expiry: date
    strike: float
    option_type: OptionType
    ticker: str = field(default="", compare=False)
