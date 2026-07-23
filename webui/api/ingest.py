"""Getting new raw data into the store.

- **Upload**: files land in the uploads folder (the raw archive trees are
  read-only by project rule) and are classified by the same filename rules
  bulk_ingest uses, loaded with the validated loaders, and ingested. A
  monthly index TXT arrives alone, so its symbol can't use bulk_ingest's
  pairwise price-level rule — instead the file's median close is compared
  against the store's own recent level for each symbol (labels lie in this
  archive; price levels don't).
- **Rescan**: ingests any option day-file present in the archive but missing
  from the store, and re-runs the (fast, pairwise-corrected) index ingest.
"""

import re
from datetime import date
from pathlib import Path

import duckdb
from fastapi import APIRouter, Request, UploadFile

from backtester.data.bulk_ingest import discover_option_files, run as bulk_run
from backtester.data.ingest import ParquetIngestor
from backtester.data.loaders import (
    IndexCombinedDatetimeCsvLoader,
    IndexYearlyCsvLoader,
    OptionTickLoader,
    UnderlyingBarLoader,
)

router = APIRouter(tags=["ingest"])

_OPTION_RE = re.compile(r"(\d{2})(\d{2})(\d{4})_index_options_(NIFTY|BANKNIFTY)\.csv$")


def _nearest_store_level(store: Path, symbol: str, year: int, month: int) -> float | None:
    """Median close of the symbol's bars in the nearest month with data."""
    con = duckdb.connect()
    for y, m in [(year, month)] + [
        (year, month - k) if month - k >= 1 else (year - 1, 12 + month - k) for k in (1, 2, 3)
    ]:
        path = store / "underlying_bars" / f"year={y}" / f"month={m:02d}" / f"{symbol}_{y}{m:02d}.parquet"
        if path.exists():
            return con.execute(
                f"select median(close) from read_parquet('{path.as_posix()}')"
            ).fetchone()[0]
    return None


def _ingest_index_txt(store: Path, path: Path) -> dict:
    frame = UnderlyingBarLoader().load(path)
    first_ts = frame["ts"].iloc[0]
    median = float(frame["close"].median())
    candidates = {}
    for symbol in ("NIFTY", "BANKNIFTY"):
        level = _nearest_store_level(store, symbol, first_ts.year, first_ts.month)
        if level:
            candidates[symbol] = abs((median / level) - 1)
    if candidates:
        symbol = min(candidates, key=candidates.get)
        if candidates[symbol] > 0.5:
            raise ValueError(
                f"median close {median:,.0f} matches neither NIFTY nor BANKNIFTY "
                f"levels near {first_ts:%Y-%m} — refusing to guess"
            )
    else:  # empty store: fall back to the content label
        symbol = str(frame["symbol"].iloc[0])
    frame["symbol"] = symbol
    ParquetIngestor(store).ingest_underlying_bars(frame)
    return {"kind": "index_bars", "symbol": symbol, "rows": len(frame)}


def _ingest_upload(store: Path, path: Path) -> dict:
    name = path.name
    match = _OPTION_RE.search(name)
    if match:
        symbol = match.group(4)
        frame = OptionTickLoader().load(path)
        ParquetIngestor(store).ingest_option_ticks(frame, label=symbol)
        return {"kind": "option_ticks", "symbol": symbol, "rows": len(frame)}
    if name.lower().endswith(".txt"):
        return _ingest_index_txt(store, path)
    if "-INDEX" in name.upper():
        frame = IndexCombinedDatetimeCsvLoader().load(path)
        return _ingest_index_txt_frame(store, frame)
    if "minute" in name.lower():
        frame = IndexYearlyCsvLoader().load(path)
        ParquetIngestor(store).ingest_underlying_bars(frame)
        return {"kind": "index_bars", "symbol": ",".join(sorted(set(frame["symbol"]))), "rows": len(frame)}
    raise ValueError(
        "unrecognized filename — expected a daily options CSV "
        "(*_index_options_SYMBOL.csv), a monthly index TXT, or a yearly index CSV"
    )


def _ingest_index_txt_frame(store: Path, frame) -> dict:
    symbol = str(frame["symbol"].iloc[0])
    ParquetIngestor(store).ingest_underlying_bars(frame)
    return {"kind": "index_bars", "symbol": symbol, "rows": len(frame)}


@router.post("/ingest/upload")
async def upload(request: Request, files: list[UploadFile]) -> list[dict]:
    settings = request.app.state.settings
    settings.uploads_dir.mkdir(parents=True, exist_ok=True)
    report = []
    for file in files:
        target = settings.uploads_dir / Path(file.filename).name
        target.write_bytes(await file.read())
        try:
            report.append({"file": target.name, **_ingest_upload(settings.store, target)})
        except Exception as exc:  # noqa: BLE001 — per-file report, never fatal
            report.append({"file": target.name, "error": f"{type(exc).__name__}: {exc}"})
    return report


@router.post("/ingest/rescan")
def rescan(request: Request, start_year: int = 2015) -> dict:
    settings = request.app.state.settings
    discovered = discover_option_files(
        settings.options_root, ["NIFTY", "BANKNIFTY"], start_year=start_year
    )
    missing = []
    for path, symbol in discovered:
        match = _OPTION_RE.search(path.name)
        day, month, year = (int(g) for g in match.groups()[:3])
        target = (
            settings.store / "option_ticks" / f"year={year}" / f"month={month:02d}"
            / f"{date(year, month, day):%Y%m%d}_{symbol}.parquet"
        )
        if not target.exists():
            missing.append((path, symbol))

    ingestor = ParquetIngestor(settings.store)
    loader = OptionTickLoader()
    errors = []
    for path, symbol in missing:
        try:
            ingestor.ingest_option_ticks(loader.load(path), label=symbol)
        except Exception as exc:  # noqa: BLE001
            errors.append({"file": path.name, "error": f"{type(exc).__name__}: {exc}"})

    # Index bars: cheap enough to re-run in full, with the pairwise symbol rule.
    index_errors = 0
    if settings.index_root.is_dir():
        index_errors = bulk_run(
            settings.options_root, settings.index_root, settings.store,
            ["NIFTY", "BANKNIFTY"], start_year=9999,  # options skipped; index only
        )
    return {
        "option_files_ingested": len(missing) - len(errors),
        "errors": errors,
        "index_reingested": settings.index_root.is_dir() and index_errors == 0,
    }
