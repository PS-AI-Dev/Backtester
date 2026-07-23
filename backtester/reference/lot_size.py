"""Time-indexed contract lot sizes (SPEC §2, §4.2 ``contract_specs``).

NIFTY's lot size changes over time, so lookups are by (symbol, date) against
effective ranges — never a hardcoded constant at call sites.
"""

from dataclasses import dataclass
from datetime import date
from typing import Iterable, Optional


@dataclass(frozen=True)
class LotSizeEntry:
    """One effective range. Bounds are inclusive; ``effective_to`` of ``None``
    means still current."""

    symbol: str
    effective_from: date
    effective_to: Optional[date]
    lot_size: int


class LotSizeTable:
    """Looks up the lot size in effect for a symbol on a given date.

    Raises ``KeyError`` for a symbol with no entries at all, and
    ``LookupError`` for a date not covered by any of the symbol's ranges.
    """

    def __init__(self, entries: Iterable[LotSizeEntry]) -> None:
        self._by_symbol: dict[str, list[LotSizeEntry]] = {}
        for entry in entries:
            if entry.lot_size < 1:
                raise ValueError(f"lot size must be positive: {entry}")
            if entry.effective_to is not None and entry.effective_to < entry.effective_from:
                raise ValueError(f"effective_to precedes effective_from: {entry}")
            self._by_symbol.setdefault(entry.symbol, []).append(entry)
        for symbol, symbol_entries in self._by_symbol.items():
            symbol_entries.sort(key=lambda e: e.effective_from)
            for earlier, later in zip(symbol_entries, symbol_entries[1:]):
                if earlier.effective_to is None or earlier.effective_to >= later.effective_from:
                    raise ValueError(
                        f"overlapping lot-size ranges for {symbol}: "
                        f"{earlier} and {later}"
                    )

    def lot_size(self, symbol: str, on: date) -> int:
        entries = self._by_symbol.get(symbol)
        if entries is None:
            raise KeyError(f"no lot-size data for symbol {symbol!r}")
        for entry in entries:
            if entry.effective_from <= on and (entry.effective_to is None or on <= entry.effective_to):
                return entry.lot_size
        raise LookupError(f"no lot size for {symbol!r} on {on}")

    @classmethod
    def with_current_defaults(cls) -> "LotSizeTable":
        """Development placeholder (SPEC §11.2): only the current lot sizes
        are known — NIFTY 65 (user-confirmed) and BANKNIFTY 30 (derived from
        the volume GCD of the April-2026 archive) — so they apply to all
        dates. Historical margin/P&L scales are wrong by the lot-size ratio
        until sourced ranges replace this."""
        return cls(
            [
                LotSizeEntry("NIFTY", date.min, None, 65),
                LotSizeEntry("BANKNIFTY", date.min, None, 30),
            ]
        )
