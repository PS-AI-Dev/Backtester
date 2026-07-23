"""Persists normalized frames as hive-partitioned Parquet (SPEC §4).

Partition granularity is year/month per SPEC §4.1; finer sub-partitioning by
underlying (§11.3) is deferred until real multi-year volume is known. File
names inside a partition are deterministic per source period (one file per
trading day for option ticks, one per symbol-month for underlying bars), so
re-ingesting the same data overwrites in place rather than duplicating rows.
"""

from pathlib import Path

import duckdb
import pandas as pd


class ParquetIngestor:
    """Writes option ticks and underlying bars under a Parquet root directory."""

    def __init__(self, root: str | Path) -> None:
        self._root = Path(root)

    def ingest_option_ticks(self, ticks: pd.DataFrame, label: str = "") -> list[Path]:
        """Writes one Parquet file per trading day; returns the paths written.

        ``label`` distinguishes same-day files from different sources (e.g.
        the NIFTY and BANKNIFTY daily archives) so they don't overwrite each
        other in the partition.
        """
        written = []
        suffix = f"_{label}" if label else ""
        for day, day_ticks in ticks.groupby(ticks["ts"].dt.date):
            path = (
                self._partition_dir("option_ticks", day.year, day.month)
                / f"{day:%Y%m%d}{suffix}.parquet"
            )
            self._write(
                day_ticks,
                "underlying, CAST(expiry AS DATE) AS expiry, strike, option_type, ticker, "
                "ts, open, high, low, close, volume, open_interest",
                order_by="ts, ticker",
                path=path,
            )
            written.append(path)
        return written

    def ingest_underlying_bars(self, bars: pd.DataFrame) -> list[Path]:
        """Writes one Parquet file per symbol per month; returns the paths written."""
        written = []
        for (symbol, period), group in bars.groupby([bars["symbol"], bars["ts"].dt.to_period("M")]):
            path = (
                self._partition_dir("underlying_bars", period.year, period.month)
                / f"{symbol}_{period.year}{period.month:02d}.parquet"
            )
            self._write(
                group,
                "symbol, ts, open, high, low, close, volume, open_interest",
                order_by="ts",
                path=path,
            )
            written.append(path)
        return written

    def _partition_dir(self, table: str, year: int, month: int) -> Path:
        return self._root / table / f"year={year}" / f"month={month:02d}"

    def _write(self, frame: pd.DataFrame, select_columns: str, order_by: str, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        # DuckDB's COPY stages into a 'tmp_'-prefixed sibling; a killed run
        # leaves it behind, and it matches *.parquet globs and breaks every
        # later read of the partition — remove any stale one first.
        path.with_name(f"tmp_{path.name}").unlink(missing_ok=True)
        con = duckdb.connect()
        try:
            con.register("frame", frame)
            con.execute(
                f"COPY (SELECT {select_columns} FROM frame ORDER BY {order_by}) "
                f"TO '{path.as_posix()}' (FORMAT PARQUET)"
            )
        finally:
            con.close()
