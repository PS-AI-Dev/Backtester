"""Read-only presentation queries over the Parquet store.

The engine's :class:`DataRepository` stays engine-shaped (window queries);
the UI needs different cuts — coverage counts, one day's chart data, one
contract's series — so those live here, always partition-targeted so a
query touches one month's files at most.
"""

from datetime import date
from pathlib import Path

import duckdb

TF_MINUTES = {"1m": 1, "5m": 5, "15m": 15, "1h": 60, "1D": 1440}


class StoreQueries:
    def __init__(self, store: Path) -> None:
        self._store = Path(store)
        self._con = duckdb.connect()

    def coverage(self) -> list[dict]:
        """Per (symbol, year, month): option day-files present and index
        trading days — the two counts whose mismatch means a gap."""
        option_days: dict[tuple[str, int, int], int] = {}
        for path in (self._store / "option_ticks").rglob("*.parquet"):
            day, _, symbol = path.stem.partition("_")
            if not symbol:
                continue
            key = (symbol, int(day[:4]), int(day[4:6]))
            option_days[key] = option_days.get(key, 0) + 1

        bar_days: dict[tuple[str, int, int], int] = {}
        bars_glob = (self._store / "underlying_bars" / "**" / "*.parquet").as_posix()
        if any((self._store / "underlying_bars").rglob("*.parquet")):
            rows = self._con.execute(
                f"select symbol, year(ts), month(ts), count(distinct ts::date) "
                f"from read_parquet('{bars_glob}') group by 1, 2, 3"
            ).fetchall()
            bar_days = {(s, y, m): n for s, y, m, n in rows}

        return [
            {
                "symbol": symbol,
                "year": year,
                "month": month,
                "option_days": option_days.get((symbol, year, month), 0),
                "bar_days": bar_days.get((symbol, year, month), 0),
            }
            for symbol, year, month in sorted(set(option_days) | set(bar_days))
        ]

    def month_days(self, symbol: str, year: int, month: int) -> list[dict]:
        """Trading days in a month, with whether option data exists per day."""
        bars_file = (
            self._store / "underlying_bars" / f"year={year}" / f"month={month:02d}"
            / f"{symbol}_{year}{month:02d}.parquet"
        )
        if not bars_file.exists():
            return []
        rows = self._con.execute(
            f"select distinct ts::date from read_parquet('{bars_file.as_posix()}') order by 1"
        ).fetchall()
        return [
            {"date": str(d), "has_options": self._ticks_file(symbol, d).exists()}
            for (d,) in rows
        ]

    def bars(self, symbol: str, start: date, end: date, tf: str) -> list[dict]:
        """Underlying OHLC over a date range, resampled to a timeframe bucket."""
        minutes = TF_MINUTES[tf]
        files = []
        year, month = start.year, start.month
        while (year, month) <= (end.year, end.month):
            f = (
                self._store / "underlying_bars" / f"year={year}" / f"month={month:02d}"
                / f"{symbol}_{year}{month:02d}.parquet"
            )
            if f.exists():
                files.append(f.as_posix())
            year, month = (year + 1, 1) if month == 12 else (year, month + 1)
        if not files:
            return []
        rows = self._con.execute(
            f"select time_bucket(interval '{minutes} minutes', ts) as bucket, "
            f"arg_min(open, ts), max(high), min(low), arg_max(close, ts) "
            f"from read_parquet({files!r}) where ts::date between ? and ? "
            f"group by 1 order by 1",
            [start, end],
        ).fetchall()
        return [
            {"time": int(ts.timestamp()), "open": o, "high": h, "low": lo, "close": c}
            for ts, o, h, lo, c in rows
        ]

    def day(self, symbol: str, day: date) -> dict:
        """One trading day: index OHLC bars + every contract that traded."""
        bars_file = (
            self._store / "underlying_bars" / f"year={day.year}" / f"month={day.month:02d}"
            / f"{symbol}_{day.year}{day.month:02d}.parquet"
        )
        bars = []
        if bars_file.exists():
            rows = self._con.execute(
                f"select ts, open, high, low, close from read_parquet('{bars_file.as_posix()}') "
                f"where ts::date = ? order by ts",
                [day],
            ).fetchall()
            bars = [
                {"time": int(ts.timestamp()), "open": o, "high": h, "low": lo, "close": c}
                for ts, o, h, lo, c in rows
            ]

        contracts = []
        ticks_file = self._ticks_file(symbol, day)
        if ticks_file.exists():
            rows = self._con.execute(
                f"select expiry, strike, option_type, count(*) "
                f"from read_parquet('{ticks_file.as_posix()}') where underlying = ? "
                f"group by 1, 2, 3 order by expiry, strike, option_type",
                [symbol],
            ).fetchall()
            contracts = [
                {"expiry": str(expiry), "strike": strike, "type": opt_type, "ticks": n}
                for expiry, strike, opt_type, n in rows
            ]
        return {"bars": bars, "contracts": contracts}

    def contract_series(
        self, symbol: str, day: date, expiry: date, strike: float, option_type: str
    ) -> list[dict]:
        """One contract's minute candles for one day."""
        ticks_file = self._ticks_file(symbol, day)
        if not ticks_file.exists():
            return []
        rows = self._con.execute(
            f"select ts, open, high, low, close, volume "
            f"from read_parquet('{ticks_file.as_posix()}') "
            f"where underlying = ? and expiry = ? and strike = ? and option_type = ? "
            f"order by ts",
            [symbol, expiry, strike, option_type],
        ).fetchall()
        return [
            {"time": int(ts.timestamp()), "open": o, "high": h, "low": lo, "close": c, "volume": v}
            for ts, o, h, lo, c, v in rows
        ]

    def _ticks_file(self, symbol: str, day: date) -> Path:
        return (
            self._store / "option_ticks" / f"year={day.year}" / f"month={day.month:02d}"
            / f"{day:%Y%m%d}_{symbol}.parquet"
        )
