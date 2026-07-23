"""One-off smoke check of the data layer against the real sample files.

Not part of the test suite (tests stay small and synthetic per CLAUDE.md);
run manually: python misc/smoke_load_real_files.py
"""

import tempfile
import time
from datetime import datetime
from pathlib import Path

from backtester.data.ingest import ParquetIngestor
from backtester.data.loaders import OptionTickLoader, UnderlyingBarLoader
from backtester.data.prices import ForwardFillPriceResolver
from backtester.data.repository import DuckDBRepository

ROOT = Path(__file__).resolve().parents[1]
OPTIONS_FILE = ROOT / "uploads" / "GFDLNFO_BACKADJUSTED_01042026_index_options_NIFTY.csv"
UNDERLYING_FILE = ROOT / "uploads" / "2026 APR NIFTY.txt"


def main() -> None:
    t0 = time.perf_counter()
    ticks = OptionTickLoader().load(OPTIONS_FILE)
    t1 = time.perf_counter()
    print(f"option ticks:     {len(ticks):>7,} rows, "
          f"{ticks['ticker'].nunique():,} contracts, "
          f"underlyings={sorted(set(ticks['underlying']))}  ({t1 - t0:.2f}s)")

    bars = UnderlyingBarLoader().load(UNDERLYING_FILE)
    t2 = time.perf_counter()
    print(f"underlying bars:  {len(bars):>7,} rows, "
          f"{bars['ts'].min()} .. {bars['ts'].max()}  ({t2 - t1:.2f}s)")

    with tempfile.TemporaryDirectory() as tmp:
        ingestor = ParquetIngestor(tmp)
        opt_files = ingestor.ingest_option_ticks(ticks)
        bar_files = ingestor.ingest_underlying_bars(bars)
        t3 = time.perf_counter()
        print(f"ingested:         {len(opt_files)} option file(s), "
              f"{len(bar_files)} bar file(s)  ({t3 - t2:.2f}s)")

        repo = DuckDBRepository(tmp)
        day = repo.option_ticks("NIFTY", datetime(2026, 4, 1, 9, 0), datetime(2026, 4, 1, 15, 31))
        t4 = time.perf_counter()
        print(f"queried back:     {len(day):>7,} NIFTY rows  ({t4 - t3:.2f}s)")

        resolver = ForwardFillPriceResolver.from_frame(day)
        t5 = time.perf_counter()
        print(f"resolver built:   {t5 - t4:.2f}s")


if __name__ == "__main__":
    main()
