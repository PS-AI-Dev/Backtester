"""Bulk ingestion of the raw historical archives into the Parquet store.

Usage::

    python -m backtester.data.bulk_ingest ^
        --options-root "C:\\...\\Python Sorted" ^
        --index-root "C:\\...\\Data\\Index" ^
        --store "C:\\...\\ParquetStore" ^
        --symbols NIFTY BANKNIFTY --start-year 2015

The raw archives are treated as strictly read-only; only the store directory
is written. A file that fails to load is skipped and reported at the end —
never silently dropped mid-run, never fatal to the rest of the run.
Re-running is safe: file names in the store are deterministic, so existing
days are overwritten in place, not duplicated.
"""

import argparse
import re
import sys
import time
from pathlib import Path

from backtester.data.ingest import ParquetIngestor
from backtester.data.loaders import (
    IndexCombinedDatetimeCsvLoader,
    IndexYearlyCsvLoader,
    OptionTickLoader,
    UnderlyingBarLoader,
)

# e.g. GFDLNFO_BACKADJUSTED_01042026_index_options_NIFTY.csv,
#      GFDLNFO_01092010_..., bare 01012021_... — the date is DDMMYYYY.
_OPTION_FILE_RE = re.compile(r"(\d{2})(\d{2})(\d{4})_index_options")

# Index TXT filename suffix → symbol HINT (fallback only — see run()).
# "BNF" is the archive's name for BANKNIFTY; "NF" ("2020 OCT NF.txt") and the
# "BIFTY" typo ("2020 FEB BIFTY.txt") both mean NIFTY. Order matters: "BNF"
# must match before "NF". The kaggle export is redundant (same range as the
# yearly CSVs).
_INDEX_TXT_SUFFIXES = {"NIFTY": "NIFTY", "BIFTY": "NIFTY", "BNF": "BANKNIFTY", "NF": "NIFTY"}

# One-off index CSVs like "NIFTYBANK-INDEX 1min 2024 MAY.csv" — the archive's
# replacement for the mislabeled "2024 MAY BNF.txt".
_INDEX_COMBINED_PREFIXES = {"NIFTYBANK": "BANKNIFTY", "NIFTY": "NIFTY"}


def discover_option_files(root: Path, symbols: list[str], start_year: int) -> list[tuple[Path, str]]:
    """(path, symbol) for every daily option archive in scope, date-ordered."""
    found = []
    for symbol in symbols:
        for path in root.rglob(f"*index_options_{symbol}.csv"):
            match = _OPTION_FILE_RE.search(path.name)
            if match is None:
                continue
            day, month, year = (int(g) for g in match.groups())
            if year >= start_year:
                found.append(((year, month, day), path, symbol))
    found.sort(key=lambda item: item[0])
    return [(path, symbol) for _, path, symbol in found]


def discover_index_files(root: Path, symbols: list[str]) -> list[tuple[Path, str, str]]:
    """(path, loader kind, symbol hint) for every index-bar file in scope.

    For monthly TXTs the symbol is only a HINT: both label sources lie in
    this archive (the "2021 JULY"/"2023 JAN" NIFTY-vs-BNF filenames are
    swapped; "2024 MAY BNF.txt" labels its BANKNIFTY rows NIFTY), so ALL
    monthly TXTs are returned regardless of the requested symbols and run()
    assigns the real symbol pairwise by price level.
    """
    found = []
    for path in sorted(root.rglob("*.txt")):
        if "kaggle" in path.name.lower():
            continue
        for suffix, symbol in _INDEX_TXT_SUFFIXES.items():
            if path.stem.upper().endswith(suffix):
                found.append((path, "monthly_txt", symbol))
                break
    for path in sorted(root.rglob("*-INDEX 1min*.csv")):
        symbol = _INDEX_COMBINED_PREFIXES.get(path.name.split("-INDEX")[0].upper())
        if symbol in symbols:
            found.append((path, "combined_csv", symbol))
    yearly_patterns = {"NIFTY": "NIFTY_50_minute_*.csv", "BANKNIFTY": "NIFTY_BANK_minute_*.csv"}
    for symbol, pattern in yearly_patterns.items():
        if symbol in symbols:
            found.extend((path, "yearly_csv", symbol) for path in sorted(root.rglob(pattern)))
    return found


def run(options_root: Path, index_root: Path, store: Path, symbols: list[str], start_year: int) -> int:
    ingestor = ParquetIngestor(store)
    errors: list[tuple[Path, Exception]] = []

    index_files = discover_index_files(index_root, symbols)
    print(f"index files: {len(index_files)}", flush=True)
    loaders = {
        "monthly_txt": UnderlyingBarLoader(),
        "yearly_csv": IndexYearlyCsvLoader(),
        "combined_csv": IndexCombinedDatetimeCsvLoader(),
    }
    # Monthly TXTs are paired per (folder, year, month token) and their real
    # symbol decided by price level — BANKNIFTY trades far above NIFTY in
    # every month of the archive, and it's the only label that never lies.
    monthly_pairs: dict[tuple, list] = {}
    for path, kind, symbol in index_files:
        try:
            frame = loaders[kind].load(path)
        except Exception as exc:  # noqa: BLE001 — skip-and-report per file
            errors.append((path, exc))
            continue
        if kind == "monthly_txt":
            key = (path.parent, *path.stem.upper().split()[:2])
            monthly_pairs.setdefault(key, []).append((path, symbol, frame))
            continue
        if kind == "combined_csv":
            frame["symbol"] = symbol
        try:
            ingestor.ingest_underlying_bars(frame)
        except Exception as exc:  # noqa: BLE001
            errors.append((path, exc))
    for group in monthly_pairs.values():
        if len(group) == 2:
            group.sort(key=lambda item: item[2]["close"].median())
            assigned = ["NIFTY", "BANKNIFTY"]  # lower level → NIFTY
        else:  # unpaired file: fall back to the filename hint
            assigned = [symbol for _, symbol, _ in group]
        for (path, _, frame), symbol in zip(group, assigned):
            if symbol not in symbols:
                continue
            frame["symbol"] = symbol
            try:
                ingestor.ingest_underlying_bars(frame)
            except Exception as exc:  # noqa: BLE001
                errors.append((path, exc))

    option_files = discover_option_files(options_root, symbols, start_year)
    print(f"option files: {len(option_files)} (from {start_year})", flush=True)
    option_loader = OptionTickLoader()
    started = time.perf_counter()
    for i, (path, symbol) in enumerate(option_files, 1):
        try:
            ingestor.ingest_option_ticks(option_loader.load(path), label=symbol)
        except Exception as exc:  # noqa: BLE001
            errors.append((path, exc))
        if i % 100 == 0 or i == len(option_files):
            rate = i / (time.perf_counter() - started)
            remaining = (len(option_files) - i) / rate if rate else 0
            print(f"  {i}/{len(option_files)} option files "
                  f"({rate:.1f}/s, ~{remaining / 60:.0f} min left)", flush=True)

    if errors:
        print(f"\n{len(errors)} file(s) FAILED and were skipped:", flush=True)
        for path, exc in errors:
            print(f"  {path}: {type(exc).__name__}: {exc}", flush=True)
    print(f"\ndone in {(time.perf_counter() - started) / 60:.1f} min, "
          f"{len(errors)} error(s)", flush=True)
    return 1 if errors else 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--options-root", type=Path, required=True)
    parser.add_argument("--index-root", type=Path, required=True)
    parser.add_argument("--store", type=Path, required=True)
    parser.add_argument("--symbols", nargs="+", default=["NIFTY", "BANKNIFTY"])
    parser.add_argument("--start-year", type=int, default=2015)
    args = parser.parse_args()
    return run(args.options_root, args.index_root, args.store, args.symbols, args.start_year)


if __name__ == "__main__":
    sys.exit(main())
