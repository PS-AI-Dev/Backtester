"""File loaders: raw feed files → normalized DataFrames.

Loaders know the file layouts (SPEC §3.1/§3.2) but delegate the two format
authorities: ticker strings to :class:`TickerParser`, raw date/time strings to
:class:`TimestampNormalizer`. They know nothing about storage.
"""

from pathlib import Path

import pandas as pd

from backtester.contracts.ticker_parser import TickerParser
from backtester.data.timestamps import TimestampNormalizer

OPTION_TICK_COLUMNS = [
    "underlying", "expiry", "strike", "option_type", "ticker",
    "ts", "open", "high", "low", "close", "volume", "open_interest",
]

UNDERLYING_BAR_COLUMNS = [
    "symbol", "ts", "open", "high", "low", "close", "volume", "open_interest",
]


class OptionTickLoader:
    """Loads a GFDL daily options CSV into the option-tick schema (SPEC §4.2).

    All contracts in the file are kept, whatever their underlying (the real
    "NIFTY" files also carry NIFTYNXT50); filtering happens at query time.
    """

    def __init__(self) -> None:
        self._parser = TickerParser()
        self._normalizer = TimestampNormalizer()

    def load(self, path: str | Path) -> pd.DataFrame:
        raw = pd.read_csv(path, dtype={"Date": str, "Time": str})
        # A few 2015–2017 files have corrupted header cells ("Ticker,Ticker.1,
        # Time", "Ticker,Date,a", a leading space in " Time"); the column ORDER
        # is fixed across all eras, so name the first three positionally.
        raw.columns = ["Ticker", "Date", "Time", *(c.strip() for c in raw.columns[3:])]
        # Cell values can carry stray spaces too (e.g. ' 23/12/2015').
        raw["Date"] = raw["Date"].astype(str).str.strip()
        raw["Time"] = raw["Time"].astype(str).str.strip()
        # Files are daily; the trade date disambiguates the two ticker eras.
        trade_date = min(
            self._normalizer.parse_option_date(d) for d in raw["Date"].unique()
        )
        # Parse each distinct ticker once (~1k distinct vs ~150k rows per day).
        contracts = [self._parser.parse(t, trade_date) for t in raw["Ticker"].unique()]
        identity = pd.DataFrame(
            [
                (c.ticker, c.underlying, pd.Timestamp(c.expiry), c.strike, c.option_type.value)
                for c in contracts
            ],
            columns=["Ticker", "underlying", "expiry", "strike", "option_type"],
        )
        out = raw.merge(identity, on="Ticker", how="left")
        # Same trick for timestamps: ≤375 distinct minutes per daily file.
        keys = out["Date"] + " " + out["Time"]
        ts_map = {k: self._normalizer.parse_option(*k.split(" ", 1)) for k in keys.unique()}
        out["ts"] = pd.to_datetime(keys.map(ts_map))
        out = out.rename(
            columns={
                "Ticker": "ticker", "Open": "open", "High": "high", "Low": "low",
                "Close": "close", "Volume": "volume", "Open Interest": "open_interest",
            }
        )
        # A file can print the same contract-minute twice (a stray post-close
        # print beside the real 15:30 bar, seen 13-Sep-2021); keep the
        # highest-volume row — the minute's real bar.
        out = out.sort_values("volume").drop_duplicates(["ticker", "ts"], keep="last")
        return out[OPTION_TICK_COLUMNS].sort_values(["ts", "ticker"], ignore_index=True)


class UnderlyingBarLoader:
    """Loads a monthly underlying-index file (headerless CSV) into the
    underlying-bar schema (SPEC §4.2).

    Real files arrive reverse-chronological and include a post-session 15:31
    bar; rows are sorted ascending and all bars are kept.
    """

    _RAW_COLUMNS = [
        "symbol", "date", "time", "open", "high", "low", "close", "volume", "open_interest",
    ]

    def __init__(self) -> None:
        self._normalizer = TimestampNormalizer()

    def load(self, path: str | Path) -> pd.DataFrame:
        raw = pd.read_csv(path, header=None, names=self._RAW_COLUMNS, dtype={"date": str, "time": str})
        keys = raw["date"] + " " + raw["time"]
        ts_map = {k: self._normalizer.parse_underlying(*k.split(" ")) for k in keys.unique()}
        raw["ts"] = pd.to_datetime(keys.map(ts_map))
        # Raw files occasionally repeat a bar verbatim (Oct-2022); exact
        # repeats are dropped, conflicting ones still fail loudly downstream.
        return (
            raw[UNDERLYING_BAR_COLUMNS]
            .drop_duplicates()
            .sort_values(["symbol", "ts"], ignore_index=True)
        )


class IndexCombinedDatetimeCsvLoader:
    """Loads the one-off index CSVs (``NIFTYBANK-INDEX 1min 2024 MAY.csv``)
    into the underlying-bar schema.

    Format: headerless ``symbol, DD/MM/YYYY HH:MM, open, high, low, close,
    volume`` — combined datetime, no open-interest column.
    """

    _RAW_COLUMNS = ["symbol", "datetime", "open", "high", "low", "close", "volume"]

    def __init__(self) -> None:
        self._normalizer = TimestampNormalizer()

    def load(self, path: str | Path) -> pd.DataFrame:
        raw = pd.read_csv(path, header=None, names=self._RAW_COLUMNS, dtype={"datetime": str})
        ts_map = {k: self._normalizer.parse_underlying_combined(k) for k in raw["datetime"].unique()}
        raw["ts"] = pd.to_datetime(raw["datetime"].map(ts_map))
        raw["open_interest"] = 0
        return (
            raw[UNDERLYING_BAR_COLUMNS]
            .drop_duplicates()
            .sort_values(["symbol", "ts"], ignore_index=True)
        )


class IndexYearlyCsvLoader:
    """Loads the 2015–2018-era yearly index CSVs into the underlying-bar
    schema.

    Format: header ``symbol,date,open,high,low,close,volume`` with ISO
    timestamps, no open-interest column, and symbols spelled ``NIFTY 50`` /
    ``NIFTY BANK`` — normalized here to the option-data symbols.
    """

    _SYMBOL_MAP = {"NIFTY 50": "NIFTY", "NIFTY BANK": "BANKNIFTY"}

    def __init__(self) -> None:
        self._normalizer = TimestampNormalizer()

    def load(self, path: str | Path) -> pd.DataFrame:
        raw = pd.read_csv(path, dtype={"date": str})
        raw["symbol"] = raw["symbol"].map(lambda s: self._SYMBOL_MAP.get(s, s))
        ts_map = {k: self._normalizer.parse_underlying_iso(k) for k in raw["date"].unique()}
        raw["ts"] = pd.to_datetime(raw["date"].map(ts_map))
        raw["open_interest"] = 0
        # The 2015 file prints a few minutes twice at sub-minute offsets
        # (11:54:01 and 11:54:10 both floor to 11:54); keep the minute's
        # latest print. ISO strings sort chronologically.
        raw = raw.sort_values("date").drop_duplicates(["symbol", "ts"], keep="last")
        return raw[UNDERLYING_BAR_COLUMNS].sort_values(["symbol", "ts"], ignore_index=True)
