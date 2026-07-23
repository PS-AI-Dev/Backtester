"""Normalization of the raw date/time formats to one representation.

The only place in the system that knows the source formats:

- options tick files:  ``DD/MM/YYYY`` (or ``DD-MM-YYYY`` in the 2021–2022
  archives) + ``HH:MM:SS``, stamped at ``:59``, the close of each minute;
  hours may be single-digit in old files (``9:37:59``)
- underlying monthly TXT files (2019+): ``YYYYMMDD`` + ``HH:MM``
- underlying yearly CSV files (2015–2018): ISO ``YYYY-MM-DD HH:MM:SS``
- one-off index CSVs (``NIFTYBANK-INDEX 1min 2024 MAY.csv``): combined
  ``DD/MM/YYYY HH:MM``

All normalize to naive-IST datetimes floored to the minute, so the option bar
stamped ``10:56:59`` and the underlying bar labeled ``10:56`` compare equal —
they describe the same market minute.
"""

from datetime import date, datetime

_OPTION_FORMATS = ("%d/%m/%Y %H:%M:%S", "%d-%m-%Y %H:%M:%S")


class TimestampNormalizer:
    """Parses raw feed timestamps into minute-floored naive-IST datetimes."""

    def parse_option(self, date_str: str, time_str: str) -> datetime:
        """``('01/04/2026', '10:56:59')`` -> ``2026-04-01 10:56``."""
        for fmt in _OPTION_FORMATS:
            try:
                dt = datetime.strptime(f"{date_str} {time_str}", fmt)
            except ValueError:
                continue
            return dt.replace(second=0, microsecond=0)
        raise ValueError(f"unrecognized option timestamp: {date_str!r} {time_str!r}")

    def parse_option_date(self, date_str: str) -> date:
        """``'01/04/2026'`` or ``'01-01-2021'`` -> the trade date."""
        return self.parse_option(date_str, "00:00:00").date()

    def parse_underlying(self, date_str: str, time_str: str) -> datetime:
        """``('20260401', '09:15')`` -> ``2026-04-01 09:15``."""
        return datetime.strptime(f"{date_str} {time_str}", "%Y%m%d %H:%M")

    def parse_underlying_iso(self, dt_str: str) -> datetime:
        """``'2015-01-09 09:15:00'`` (yearly index CSVs) -> ``2015-01-09 09:15``."""
        dt = datetime.strptime(dt_str, "%Y-%m-%d %H:%M:%S")
        return dt.replace(second=0, microsecond=0)

    def parse_underlying_combined(self, dt_str: str) -> datetime:
        """``'02/05/2024 09:15'`` (one-off index CSVs) -> ``2024-05-02 09:15``."""
        return datetime.strptime(dt_str, "%d/%m/%Y %H:%M")
