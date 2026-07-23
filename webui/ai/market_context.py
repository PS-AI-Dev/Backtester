"""Real-market grounding for AI run analysis.

Condenses the underlying's actual price action into short text summaries —
around individual flagged trades, and over the run's full window — so the
report can explain *why* a trade won or lost against real data instead of
speculating from aggregate stats alone. Reads through the same
:class:`~webui.storequeries.StoreQueries` the chart/data-browser endpoints
use; this module only shapes the summary text.
"""

from calendar import monthrange
from datetime import date, datetime, timedelta

import pandas as pd

from webui.storequeries import StoreQueries

_TRADE_PAD = timedelta(minutes=45)
_TRADE_TF = "5m"


def trade_context(store: StoreQueries, symbol: str, opened_at: datetime, closed_at: datetime) -> str | None:
    """One line describing the underlying's move across a trade's life,
    padded so pre-entry/post-exit drift is visible."""
    window_start, window_end = opened_at - _TRADE_PAD, closed_at + _TRADE_PAD
    bars = store.bars(symbol, window_start.date(), window_end.date(), _TRADE_TF)
    in_window = [
        b for b in bars
        if window_start <= datetime.fromtimestamp(b["time"]) <= window_end
    ]
    if not in_window:
        return None
    open_, close = in_window[0]["open"], in_window[-1]["close"]
    high = max(b["high"] for b in in_window)
    low = min(b["low"] for b in in_window)
    move_pct = (close - open_) / open_ * 100 if open_ else 0.0
    return (
        f"{symbol} {opened_at:%Y-%m-%d %H:%M}→{closed_at:%H:%M}: "
        f"{open_:.0f}→{close:.0f} ({move_pct:+.2f}%), range {low:.0f}-{high:.0f}"
    )


def regime_context(store: StoreQueries, symbol: str, start_month: str, end_month: str) -> str | None:
    """Full-window regime summary: net trend, daily range, up/down-day split,
    return volatility — condensed so the model has real market backdrop
    without a bar dump."""
    start_y, start_m = (int(p) for p in start_month.split("-"))
    end_y, end_m = (int(p) for p in end_month.split("-"))
    start = date(start_y, start_m, 1)
    end = date(end_y, end_m, monthrange(end_y, end_m)[1])
    bars = store.bars(symbol, start, end, "1D")
    if not bars:
        return None
    df = pd.DataFrame(bars)
    df["ret_pct"] = (df["close"] - df["open"]) / df["open"] * 100
    df["range_pct"] = (df["high"] - df["low"]) / df["open"] * 100
    up_days = int((df["ret_pct"] > 0).sum())
    down_days = int((df["ret_pct"] < 0).sum())
    total_move_pct = (df["close"].iloc[-1] - df["open"].iloc[0]) / df["open"].iloc[0] * 100
    return (
        f"{symbol} {start}..{end}: {total_move_pct:+.2f}% net move over {len(df)} session(s), "
        f"{up_days} up / {down_days} down day(s), avg daily range {df['range_pct'].mean():.2f}%, "
        f"daily-return volatility {df['ret_pct'].std():.2f}%"
    )
