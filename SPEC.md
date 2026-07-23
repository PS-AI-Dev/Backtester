# NIFTY Options Backtester — Project Specification

This document captures the full design discussion for the project: what it does, the
data it works with, and the architectural decisions made so far. It is meant to be the
single source of truth handed to an engineering agent (or a human) starting
implementation.

---

## 1. Purpose

A local, research-grade backtesting engine for **NIFTY index options** trading
strategies, supporting single-leg and multi-leg (combo) positions, on intraday
(tick-level) historical data, with realistic cost, margin, and expiration handling.

This is a **research/offline tool**, not a live trading system. Correctness and
clarity take priority over raw execution speed, though the design should not
preclude scaling to several years of tick data on a single machine.

---

## 2. Instrument Scope

- **Underlying:** NIFTY index (and structured so other indices/underlyings can be
  added later without a redesign).
- **Instrument type:** Index options only for now (no equity/stock options, no
  futures).
- **Exercise style:** European — no early exercise/assignment. Settlement only
  happens at expiration.
- **Settlement:** Cash-settled, based on the underlying's price at expiry vs. the
  strike (standard index option settlement — no physical delivery).
- **Position types:** Both single-leg (buy/sell a call or put) and multi-leg combos
  (vertical spreads, straddles, strangles, iron condors, etc.). Legs of a combo are
  opened and closed together as a unit.
- **Contract multiplier (lot size):** Not a constant. NIFTY's lot size has changed
  over time (currently 65) and will change again. This must be modeled as a
  **time-indexed reference table** (`effective_from`, `effective_to`, `lot_size`),
  not a hardcoded constant. For initial development, hardcode the current value
  (65) but build the lookup mechanism so the table can be populated later without
  changing any calling code.

---

## 3. Source Data

Two distinct data feeds, confirmed from real sample files provided:

### 3.1 Options tick data (daily files)

Example: `GFDLNFO_BACKADJUSTED_01042026_index_options_NIFTY.csv`

```
Ticker,Date,Time,Open,High,Low,Close,Volume,Open Interest
NIFTY05MAY2622300PE.NFO,01/04/2026,10:56:59,290.1,290.1,290.1,290.1,65,0
NIFTY05MAY2622700PE.NFO,01/04/2026,11:03:59,325.25,490.0,325.25,490.0,130,0
```

Key properties:
- **One file per trading day.** A multi-day/multi-month backtest requires loading
  and concatenating many of these.
- **~1,000+ distinct contracts per day** for NIFTY alone.
- **Sparse, trade-driven bars** — a contract only gets a row when it actually
  trades. There is no guarantee of a bar every minute for every contract. Between
  two recorded bars, the price is unknown by construction (this is real tick data,
  not a resampled grid).
- **Ticker format:** `{SYMBOL}{DDMMMYY}{STRIKE}{CE|PE}.NFO`
  e.g. `NIFTY05MAY2622300PE.NFO` → symbol=`NIFTY`, expiry=`05-MAY-2026`,
  strike=`22300`, type=`PE` (put). Must be parsed with a robust pattern (strike
  digit-length varies, expiry is `DDMMMYY`).
- Trading hours reflected in timestamps: `09:15:59`–`15:30:59` (NSE market hours,
  IST), timestamps recorded at the close of each minute (`:59` seconds).

### 3.2 Underlying index data (monthly files)

Example: `2026_APR_NIFTY.txt`

```
NIFTY,20260401,09:15,22878.9,22902.25,22817.85,22843.45,0,0
NIFTY,20260401,09:16,22842.95,22851.3,22809,22824.1,0,0
```

Key properties:
- **One file per month**, contiguous 1-minute OHLC bars for the index itself.
- Volume/OI are always 0 (an index is not directly tradable).
- **~375 bars/trading day**, 09:15–15:30 IST, no gaps within a session.
- Date format `YYYYMMDD`, time `HH:MM` (no seconds), contrasted with the options
  file's `DD/MM/YYYY` + `HH:MM:SS`. Loader must normalize both to a single
  timestamp representation.

### 3.3 Price resolution policy

Because option prices only update on an actual trade, any "what is contract X's
price at time T" query must **forward-fill**: use the last traded price at or
before T, carried forward until the next trade. This must be a well-defined,
tested piece of logic, not an ad hoc lookup — it directly affects fill prices,
margin calculations, and P&L.

---

## 4. Data Layer

**Decision: DuckDB + partitioned Parquet.**

Rationale (full discussion in conversation history, summarized here):
- Embedded, no server process to manage.
- Columnar + vectorized execution suited exactly to "filter by ticker/date/time
  range and aggregate" — the dominant access pattern for backtesting.
- Predicate pushdown on partitioned Parquet means a query only reads the
  partitions it needs, not the whole dataset.
- Comfortably handles 100GB+ on a single machine via out-of-core execution; not
  RAM-bound.
- No concurrent-write requirements here (single user, batch-loaded historical
  data), so the concurrency limitations of an embedded engine don't matter.

Rejected alternatives and why:
- **SQLite:** row-oriented, not built for large time-range scans/aggregations —
  fine for small reference tables, wrong tool for the tick data itself.
- **PostgreSQL/TimescaleDB:** real server to run and maintain; more
  infrastructure than a single-user local research tool needs.
- **Plain Parquet + pandas, no query engine:** no predicate pushdown — every
  query would load full files into memory before filtering.

### 4.1 Partitioning scheme

Partition Parquet files by **year/month** at minimum (matches how the raw data
already arrives). Consider sub-partitioning by underlying if/when more indices or
stocks are added, so a query for one underlying doesn't scan others.

### 4.2 Proposed schema (subject to refinement during implementation)

**`option_ticks`**
| column        | type      | notes                                   |
|---------------|-----------|------------------------------------------|
| underlying    | string    | e.g. `NIFTY`                              |
| expiry        | date      | parsed from ticker                        |
| strike        | double    | parsed from ticker                        |
| option_type   | string    | `CE` / `PE`                               |
| ticker        | string    | original raw ticker, kept for traceability|
| ts            | timestamp | normalized date+time                      |
| open/high/low/close | double | as provided                        |
| volume        | bigint    |                                            |
| open_interest | bigint    |                                            |

**`underlying_ticks`**
| column | type | notes |
|---|---|---|
| symbol | string | e.g. `NIFTY` |
| ts | timestamp | normalized |
| open/high/low/close | double | |
| volume | bigint | always 0 for an index, kept for schema symmetry |
| open_interest | bigint | |

**`contract_specs`** (time-indexed reference data)
| column | type | notes |
|---|---|---|
| symbol | string | e.g. `NIFTY` |
| effective_from | date | |
| effective_to | date | nullable = still current |
| lot_size | int | |

---

## 5. Strategy Interface

A strategy is not a single position number (as it would be for equities) — a combo
has multiple legs opened and closed as a unit. The interface must express, at
minimum, for each leg:

- Contract identity (underlying, expiry, strike, type)
- Action (open / close)
- Direction (long / short)
- Quantity (explicit number of contracts — **not** a target weight; the user
  decides sizing inside their own strategy logic, the engine does not compute
  position size for them)

The engine is responsible for translating that into cash movement, margin impact,
and P&L — not for deciding sizing.

---

## 6. Execution, Costs, and Cash

- **Commission + slippage:** modeled as a flat percentage of traded notional
  (configurable), applied on every leg execution — matches how a retail Indian
  options broker charges.
- **Cash constraints are enforced.** A trade that would exceed available buying
  power must be blocked or reduced — this is a realistic account simulation, not
  an infinite-capital assumption.

---

## 7. Margin Model

Two-tier approach, applied per combo:

- **Defined-risk combos** (e.g. vertical spreads, iron condors): margin
  requirement = **maximum possible loss** on the combo (spread width × lot size
  minus net credit received, or the net debit paid for debit spreads).
- **Undefined-risk / naked legs** (e.g. a lone short call or put): margin
  requirement = a **percentage-of-notional approximation** of the standard
  Indian exchange (SPAN/Reg-T-style) margin formula. The exact published formula
  can be refined later; start with a reasonable simplified percentage and make it
  swappable (see SOLID/OCP note in `CLAUDE.md`) so a more precise model can be
  substituted without touching the rest of the engine.

---

## 8. Expiration Handling

At expiry, for every open leg:
- Compare the underlying's settlement price to the strike.
- **OTM → expires worthless** (option value = 0).
- **ITM → cash-settled** using intrinsic value: `max(0, spot - strike)` for calls,
  `max(0, strike - spot)` for puts, multiplied by lot size.
- No physical delivery, no early assignment (European exercise, per §2).

---

## 9. Technology Stack

- **Language:** Python. The performance-critical work (data scanning/filtering) is
  delegated to DuckDB (C++) and vectorized pandas/numpy operations, not pure
  Python loops — so Python's orchestration overhead is not the bottleneck. Chosen
  over C++/Rust because research iteration speed matters far more than shaving
  microseconds off a backtest run for an offline research tool.
- **Data layer:** DuckDB + partitioned Parquet (§4).
- **Computation:** pandas/numpy to start; consider **polars** if DataFrame
  operations (not DuckDB queries) become the bottleneck.
- **Escape hatch for hot loops:** if profiling reveals an unavoidable sequential
  per-tick loop (e.g. tracking open combo state tick-by-tick) that can't be
  vectorized, use **Numba** to JIT-compile just that function rather than
  rewriting the system in a different language.
- **Testing:** pytest, with unit tests per module and integration/regression tests
  for full backtest runs (see `CLAUDE.md` for the testing discipline required
  during implementation).

---

## 10. Explicitly Out of Scope (for now)

- Early exercise/assignment (European only, per §2).
- Underlying stock legs (covered calls, protective puts, etc.) — options legs
  only.
- Bid/ask spread or IV/greeks-based execution modeling — data available is
  OHLC-only; greeks-based logic, if needed, is the strategy author's
  responsibility, not the engine's.
- Multi-user/concurrent access, real-time ingestion.

---

## 11. Open Items For Implementation To Resolve

These were flagged during design discussion but intentionally deferred to
implementation time — they should be raised again with the user rather than
silently assumed:

1. Exact SPAN/margin percentage to use for naked legs (a defensible default should
   be chosen and clearly documented as an approximation).
2. Lot-size history table — only the current value (65) is confirmed; historical
   values/date ranges need to be sourced or provided.
3. Final Parquet partitioning granularity (year/month vs. year/month/underlying)
   once real multi-year data volume is known.
