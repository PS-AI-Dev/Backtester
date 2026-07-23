# NIFTY Options Backtester

Research-grade backtesting engine for NIFTY/BANKNIFTY index options over
tick-derived minute data (2015–present), with a local web UI.

The domain/design spec is `SPEC.md`; working rules are `CLAUDE.md`.

## Layout

| Folder | What it is |
|---|---|
| `backtester/` | the engine: contracts, data layer, margin, portfolio, settlement, metrics |
| `webui/` | FastAPI backend + React frontend (`webui/frontend/`) |
| `strategies/` | strategy files runnable from the UI (see contract below) |
| `runs/` | one folder per backtest run: config, progress, results |
| `uploads/` | files ingested through the UI's drag-drop land here |
| `tests/` | pytest suite (engine + web API) |
| `misc/` | scratch scripts, the CLI multi-year driver, run outputs |

## Web UI

```
.venv\Scripts\python -m webui        # serves http://127.0.0.1:8765
```

- **Data** — coverage grid (option day-files vs index trading days per month),
  click month → day → candlestick chart of index bars with any traded option
  contract's minute candles below; drag-drop new raw files or rescan the
  archive folders for bulk drops.
- **Strategies** — create/edit/delete strategy files in a Monaco editor.
- **Runs** — launch a backtest (strategy + params + period + capital), watch
  per-month progress, cancel; history persists across restarts.
- **Results** — per-run equity/drawdown charts, yearly P&L, monthly table, trades.

Frontend rebuild after changes: `cd webui/frontend && npm install && npm run build`.
Data locations are configurable via `BT_STORE`, `BT_OPTIONS_ROOT`,
`BT_INDEX_ROOT`, `BT_STRATEGIES_DIR`, `BT_RUNS_DIR`, `BT_UPLOADS_DIR`
(defaults in `webui/settings.py`).

## Strategy file contract

A strategy file defines `NAME`, `DESCRIPTION`, `PARAMS` (rendered as the run
form) and `create(params, month) -> Strategy`. Runs execute as monthly chunks
(the engine loads a window's ticks into memory): `create` is called once per
month with that month's `(year, month, symbol, expiry)` and the strategy must
be flat again by month end — the runner fails the run otherwise. See
`strategies/monthly_short_straddle.py`.

## Bulk ingestion (CLI)

```
.venv\Scripts\python -m backtester.data.bulk_ingest ^
    --options-root "<...>\Python Sorted" --index-root "<...>\Data\Index" ^
    --store "<...>\ParquetStore" --symbols NIFTY BANKNIFTY --start-year 2015
```

Idempotent (re-runs overwrite in place). The raw archives are read-only;
their many format quirks (ticker-era ambiguity, mislabeled/swapped index
files, stale expired-contract quotes, corrupted headers, duplicate prints)
are handled in the loaders/parser — all with regression tests.

## Known caveats

- Lot sizes use today's values for all of history (SPEC §11.2 — historical
  table still unsourced), so early-year P&L scale is off by the lot-size ratio.
- Fills are last-traded-price with a flat cost rate; no slippage model.

## Tests

```
.venv\Scripts\python -m pytest tests -q
```
