class TestCoverage:
    def test_counts_option_days_and_bar_days(self, client):
        rows = client.get("/api/data/coverage").json()
        april = next(r for r in rows if r["symbol"] == "NIFTY" and r["year"] == 2026)
        assert april["month"] == 4
        assert april["option_days"] == 1  # one fixture day file
        assert april["bar_days"] == 2  # underlying fixture spans two days


class TestMonthDays:
    def test_lists_trading_days_with_option_flag(self, client):
        days = client.get(
            "/api/data/days", params={"symbol": "NIFTY", "year": 2026, "month": 4}
        ).json()
        assert [d["date"] for d in days] == ["2026-04-01", "2026-04-02"]
        assert days[0]["has_options"] is True
        assert days[1]["has_options"] is False  # no fixture option file for Apr 2

    def test_empty_month(self, client):
        assert client.get(
            "/api/data/days", params={"symbol": "NIFTY", "year": 2001, "month": 1}
        ).json() == []


class TestBars:
    def test_daily_resample_across_days(self, client):
        rows = client.get(
            "/api/data/bars",
            params={"symbol": "NIFTY", "start": "2026-04-01", "end": "2026-04-02", "tf": "1D"},
        ).json()
        assert len(rows) == 2
        day1 = rows[0]
        assert day1["open"] == 22878.9  # 09:15 open survives the resample
        assert day1["high"] == 22902.25
        assert day1["low"] == 22809.0
        assert day1["close"] == 22885.3  # 15:31 close

    def test_intraday_buckets(self, client):
        rows = client.get(
            "/api/data/bars",
            params={"symbol": "NIFTY", "start": "2026-04-01", "end": "2026-04-01", "tf": "5m"},
        ).json()
        # fixture bars sit at 09:15/09:16 and 15:30/15:31 — two 5-minute buckets
        assert len(rows) == 2
        assert rows[0]["open"] == 22878.9
        assert rows[1]["close"] == 22885.3

    def test_unknown_timeframe_rejected(self, client):
        resp = client.get(
            "/api/data/bars",
            params={"symbol": "NIFTY", "start": "2026-04-01", "end": "2026-04-01", "tf": "2m"},
        )
        assert resp.status_code == 400

    def test_missing_range_is_empty(self, client):
        assert client.get(
            "/api/data/bars",
            params={"symbol": "NIFTY", "start": "2001-01-01", "end": "2001-01-31", "tf": "1D"},
        ).json() == []


class TestDayDetail:
    def test_bars_and_contract_list(self, client):
        payload = client.get(
            "/api/data/day", params={"symbol": "NIFTY", "on": "2026-04-01"}
        ).json()
        assert len(payload["bars"]) == 4  # four fixture bars that day
        assert payload["bars"][0]["open"] == 22878.9
        strikes = {c["strike"] for c in payload["contracts"]}
        assert 22500.0 in strikes
        # NIFTYNXT50 rows in the file are another underlying — filtered out.
        assert 64000.0 not in strikes

    def test_missing_day_is_empty_not_error(self, client):
        payload = client.get(
            "/api/data/day", params={"symbol": "NIFTY", "on": "2001-01-01"}
        ).json()
        assert payload == {"bars": [], "contracts": []}


class TestContractSeries:
    def test_minute_candles_for_one_contract(self, client):
        series = client.get(
            "/api/data/series",
            params={
                "symbol": "NIFTY", "on": "2026-04-01", "expiry": "2026-04-07",
                "strike": 22500.0, "option_type": "CE",
            },
        ).json()
        assert len(series) >= 1
        assert {"time", "open", "high", "low", "close", "volume"} <= set(series[0])
