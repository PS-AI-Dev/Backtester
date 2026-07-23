"""Parser for GFDL raw option ticker strings.

Two ticker formats exist across the data's history:

- **Day format** (~Feb 2019 onward): ``{SYMBOL}{DDMMMYY}{STRIKE}{CE|PE}.NFO``
  e.g. ``NIFTY05MAY2622300PE.NFO``.
- **Monthly format** (2010 – early 2019): ``{SYMBOL}{YYMMM}{STRIKE}{CE|PE}.NFO``
  e.g. ``NIFTY19DEC10000CE.NFO`` — no day; the contract expires on the last
  Thursday of that month (the NSE monthly-expiry rule of that era). Holiday
  shifts are approximated: settlement falls back to the nearest earlier
  trading day with data.

A monthly string is also syntactically a day-format string with the digits
split differently (``NIFTY19DEC10000CE`` would read as 19-Dec-2010 with
strike ``000``), so parsing takes the file's trade date as context. A reading
is accepted only if:

- the strike has no leading zero and is at most 500,000 — index strikes have
  never exceeded ~70k, while a misread of a day-format ticker embeds the
  two-digit year in the strike (``BANKNIFTY20APR1719900PE`` read as a
  monthly gives strike 1,719,900);
- the expiry falls within [trade_date - ~45 days, trade_date + ~6 years] —
  the grace window behind the trade date exists because real files carry
  stale rows quoting recently expired contracts (observed up to ~28 days
  after expiry in the 2016–2017 archives);
- for the monthly reading: the trade date predates the ~Apr-2019 ticker
  format switch. The monthly format ceased to exist with it, so any later
  monthly reading is spurious (``NIFTY24DEC2926000CE`` in a 2024 file is the
  24-Dec-2029 LEAPS @26000, not a Dec-2024 monthly).

Before the switch the formats coexisted — BANKNIFTY weeklies used the day
format from mid-2016 — so both readings can survive (e.g.
``BANKNIFTY17FEB20500CE``: monthly Feb-2017 @20500 or day 17-Feb-2020 @500).
Then a live reading beats an expired one, and between two live readings the
nearer expiry wins: spurious readings misinterpret day digits as a year and
land years out, while the real ticker mix is dominated by near-dated
contracts. Without a trade date only the day format is attempted (modern
files are pure day-format).

Symbols may end in digits (``NIFTYNXT50``) — the non-greedy symbol group with
the anchored tail handles that.
"""

import calendar
import re
from datetime import date, timedelta
from typing import Optional

from backtester.contracts.contract import OptionContract, OptionType

_DAY_FORMAT_RE = re.compile(
    r"^(?P<symbol>.+?)"
    r"(?P<day>\d{2})(?P<month>[A-Z]{3})(?P<year>\d{2})"
    r"(?P<strike>[1-9]\d*)"
    r"(?P<option_type>CE|PE)"
    r"\.NFO$"
)

_MONTHLY_FORMAT_RE = re.compile(
    r"^(?P<symbol>.+?)"
    r"(?P<year>\d{2})(?P<month>[A-Z]{3})"
    r"(?P<strike>[1-9]\d*)"
    r"(?P<option_type>CE|PE)"
    r"\.NFO$"
)

# Explicit month map instead of strptime %b, which is locale-dependent.
_MONTHS = {
    "JAN": 1, "FEB": 2, "MAR": 3, "APR": 4, "MAY": 5, "JUN": 6,
    "JUL": 7, "AUG": 8, "SEP": 9, "OCT": 10, "NOV": 11, "DEC": 12,
}

_MAX_TENOR = timedelta(days=2200)  # ~6 years; longest listed index options

# Files quote recently expired contracts for a few weeks after expiry.
_EXPIRY_GRACE = timedelta(days=45)

# Index strikes have never exceeded ~70k; spurious readings that swallow a
# two-digit year into the strike start at ~1.6 million.
_MAX_STRIKE = 500_000

# The archives switch from monthly (YYMMM) to day (DDMMMYY) tickers between
# Jan and Apr 2019; no monthly ticker exists on later trade dates.
_MONTHLY_FORMAT_END = date(2019, 5, 1)


class TickerParseError(ValueError):
    """Raised when a raw ticker string has no (or no unique) valid reading."""


def last_thursday(year: int, month: int) -> date:
    """NSE monthly expiry day for the monthly ticker format's era."""
    last = date(year, month, calendar.monthrange(year, month)[1])
    return last - timedelta(days=(last.weekday() - 3) % 7)


class TickerParser:
    """Parses raw ticker strings into :class:`OptionContract` values."""

    def parse(self, ticker: str, trade_date: Optional[date] = None) -> OptionContract:
        candidates = []
        day_expiry = self._day_format_expiry(ticker)
        if day_expiry is not None and self._plausible(day_expiry, trade_date):
            candidates.append(day_expiry)
        if trade_date is not None and trade_date < _MONTHLY_FORMAT_END:
            monthly = self._monthly_format_expiry(ticker)
            if monthly is not None and self._plausible(monthly, trade_date):
                candidates.append(monthly)
        if not candidates:
            context = f" (trade date {trade_date})" if trade_date else ""
            raise TickerParseError(f"unparseable ticker: {ticker!r}{context}")
        if len(candidates) == 2:
            # Both readings plausible: a live reading beats an expired one,
            # then the nearer expiry wins (see module docstring).
            candidates.sort(key=lambda c: (c[1] < trade_date, abs(c[1] - trade_date)))
        match, expiry = candidates[0]
        return OptionContract(
            underlying=match["symbol"],
            expiry=expiry,
            strike=float(match["strike"]),
            option_type=OptionType(match["option_type"]),
            ticker=ticker,
        )

    @staticmethod
    def _day_format_expiry(ticker: str):
        match = _DAY_FORMAT_RE.match(ticker)
        if match is None:
            return None
        month = _MONTHS.get(match["month"])
        if month is None:
            return None
        try:
            return match, date(2000 + int(match["year"]), month, int(match["day"]))
        except ValueError:
            return None

    @staticmethod
    def _monthly_format_expiry(ticker: str):
        match = _MONTHLY_FORMAT_RE.match(ticker)
        if match is None:
            return None
        month = _MONTHS.get(match["month"])
        if month is None:
            return None
        return match, last_thursday(2000 + int(match["year"]), month)

    @staticmethod
    def _plausible(candidate, trade_date: Optional[date]) -> bool:
        match, expiry = candidate
        if float(match["strike"]) > _MAX_STRIKE:
            return False
        if trade_date is None:
            return True
        return trade_date - _EXPIRY_GRACE <= expiry <= trade_date + _MAX_TENOR
