"""Market-context summaries used to ground AI run analysis in real price data."""

from datetime import datetime

from webui.ai.market_context import regime_context, trade_context
from webui.storequeries import StoreQueries


class TestTradeContext:
    def test_summarizes_window_around_a_trade(self, ui_env):
        store = StoreQueries(ui_env.store)
        line = trade_context(
            store, "NIFTY", datetime(2026, 4, 1, 9, 15), datetime(2026, 4, 1, 15, 31)
        )
        assert line == "NIFTY 2026-04-01 09:15→15:31: 22879→22885 (+0.03%), range 22809-22902"

    def test_no_data_returns_none(self, ui_env):
        store = StoreQueries(ui_env.store)
        line = trade_context(
            store, "NIFTY", datetime(2001, 1, 1, 9, 15), datetime(2001, 1, 1, 15, 31)
        )
        assert line is None


class TestRegimeContext:
    def test_summarizes_full_window(self, ui_env):
        store = StoreQueries(ui_env.store)
        line = regime_context(store, "NIFTY", "2026-04", "2026-04")
        assert line is not None
        assert "NIFTY 2026-04-01..2026-04-30" in line
        assert "2 session(s)" in line
        assert "2 up / 0 down day(s)" in line

    def test_no_data_returns_none(self, ui_env):
        store = StoreQueries(ui_env.store)
        assert regime_context(store, "NIFTY", "2001-01", "2001-01") is None
