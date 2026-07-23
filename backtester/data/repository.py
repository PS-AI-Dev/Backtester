"""Query interface over stored market data (SPEC §4).

The engine depends on the :class:`DataRepository` abstraction (DIP); DuckDB
over hive-partitioned Parquet is one implementation detail behind it.
"""

from abc import ABC, abstractmethod
from datetime import datetime
from pathlib import Path

import duckdb
import pandas as pd

from backtester.data.loaders import OPTION_TICK_COLUMNS, UNDERLYING_BAR_COLUMNS


class DataRepository(ABC):
    """Market-data queries the rest of the system is allowed to depend on."""

    @abstractmethod
    def option_ticks(self, underlying: str, start: datetime, end: datetime) -> pd.DataFrame:
        """All option ticks for ``underlying`` with ``start <= ts <= end``,
        in the option-tick schema, ordered by (ts, ticker)."""

    @abstractmethod
    def underlying_bars(self, symbol: str, start: datetime, end: datetime) -> pd.DataFrame:
        """All index bars for ``symbol`` with ``start <= ts <= end``, in the
        underlying-bar schema, ordered by ts."""


class DuckDBRepository(DataRepository):
    """Reads the hive-partitioned Parquet tree written by ``ParquetIngestor``."""

    def __init__(self, root: str | Path) -> None:
        self._root = Path(root)
        self._con = duckdb.connect()

    def option_ticks(self, underlying: str, start: datetime, end: datetime) -> pd.DataFrame:
        return self._query(
            "option_ticks", OPTION_TICK_COLUMNS, "underlying", underlying,
            start, end, order_by="ts, ticker",
        )

    def underlying_bars(self, symbol: str, start: datetime, end: datetime) -> pd.DataFrame:
        return self._query(
            "underlying_bars", UNDERLYING_BAR_COLUMNS, "symbol", symbol,
            start, end, order_by="ts",
        )

    def _query(
        self,
        table: str,
        columns: list[str],
        key_column: str,
        key: str,
        start: datetime,
        end: datetime,
        order_by: str,
    ) -> pd.DataFrame:
        table_dir = self._root / table
        if not any(table_dir.glob("year=*/month=*/*.parquet")):
            return pd.DataFrame(columns=columns)
        pattern = (table_dir / "year=*" / "month=*" / "*.parquet").as_posix()
        # The year/month predicate is on hive partition columns, so DuckDB
        # skips partitions outside the requested range entirely.
        sql = f"""
            SELECT {", ".join(columns)}
            FROM read_parquet('{pattern}', hive_partitioning = true)
            WHERE CAST(year AS INT) * 100 + CAST(month AS INT) BETWEEN ? AND ?
              AND {key_column} = ?
              AND ts BETWEEN ? AND ?
            ORDER BY {order_by}
        """
        year_month = (start.year * 100 + start.month, end.year * 100 + end.month)
        return self._con.execute(sql, [*year_month, key, start, end]).df()
