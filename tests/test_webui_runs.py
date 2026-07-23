import time

# Intraday strategy against the April-2026 fixture data: long one 22500 CE at
# 10:00 on 1-Apr, close at 14:00 — flat at month end, so the chunk contract
# holds and the run finishes without needing expiry-day data.
INTRADAY_SOURCE = '''
from datetime import datetime
from backtester.contracts.contract import OptionContract, OptionType
from backtester.strategy.base import Strategy
from backtester.strategy.orders import Action, ComboOrder, Direction, LegOrder

NAME = "Intraday test"
DESCRIPTION = "buy 10:00 sell 14:00 on 2026-04-01"
PARAMS = []

CALL = OptionContract("NIFTY", datetime(2026, 4, 7).date(), 22500.0, OptionType.CALL)


class Intraday(Strategy):
    def on_bar(self, market):
        if market.ts == datetime(2026, 4, 1, 9, 16):
            return [ComboOrder(Action.OPEN, [LegOrder(CALL, Direction.LONG, 1)])]
        if market.ts == datetime(2026, 4, 1, 15, 30):
            return [ComboOrder(Action.CLOSE, [LegOrder(CALL, Direction.LONG, 1)])]
        return []


def create(params, month):
    return Intraday()
'''


def _wait_done(client, run_id: str, timeout: float = 90.0) -> dict:
    deadline = time.time() + timeout
    while time.time() < deadline:
        progress = client.get(f"/api/runs/{run_id}").json()["progress"]
        if progress.get("status") in ("done", "failed"):
            return progress
        time.sleep(0.5)
    raise AssertionError(f"run {run_id} did not finish: {progress}")


class TestRunLifecycle:
    def test_full_run_and_results(self, client):
        client.put("/api/strategies/intraday.py", json={"source": INTRADAY_SOURCE})
        run_id = client.post(
            "/api/runs",
            json={
                "strategy_file": "intraday.py",
                "strategy_params": {},
                "symbol": "NIFTY",
                "start_month": "2026-04",
                "end_month": "2026-04",
                "initial_cash": 200000.0,
            },
        ).json()["id"]

        progress = _wait_done(client, run_id)
        assert progress["status"] == "done", progress
        assert progress["months_done"] == 1

        detail = client.get(f"/api/runs/{run_id}").json()
        assert detail["results"]["months"] == 1
        assert detail["config"]["strategy_file"] == "intraday.py"

        results = client.get(f"/api/runs/{run_id}/results").json()
        assert len(results["monthly"]) == 1
        assert results["monthly"][0]["trades"] == 1
        assert len(results["trades"]) == 1
        assert results["daily"][0][0] == "2026-04-01"
        assert results["stats"]["months_traded"] == 1

    def test_run_listed_and_deletable(self, client):
        client.put("/api/strategies/intraday.py", json={"source": INTRADAY_SOURCE})
        run_id = client.post(
            "/api/runs",
            json={
                "strategy_file": "intraday.py",
                "start_month": "2026-04",
                "end_month": "2026-04",
            },
        ).json()["id"]
        _wait_done(client, run_id)
        assert any(r["id"] == run_id for r in client.get("/api/runs").json())
        assert client.delete(f"/api/runs/{run_id}").json() == {"deleted": run_id}
        assert client.get(f"/api/runs/{run_id}").status_code == 404

    def test_bad_requests_rejected(self, client):
        assert client.post(
            "/api/runs",
            json={"strategy_file": "missing.py", "start_month": "2026-04", "end_month": "2026-04"},
        ).status_code == 404
        client.put("/api/strategies/intraday.py", json={"source": INTRADAY_SOURCE})
        assert client.post(
            "/api/runs",
            json={"strategy_file": "intraday.py", "start_month": "2026-05", "end_month": "2026-04"},
        ).status_code == 400
        assert client.post(
            "/api/runs",
            json={"strategy_file": "intraday.py", "start_month": "APR-26", "end_month": "2026-04"},
        ).status_code == 400

    def test_failed_run_reports_error(self, client):
        # No option data for 2001 in the store: the runner must fail loudly.
        client.put("/api/strategies/intraday.py", json={"source": INTRADAY_SOURCE})
        run_id = client.post(
            "/api/runs",
            json={"strategy_file": "intraday.py", "start_month": "2001-01", "end_month": "2001-01"},
        ).json()["id"]
        progress = _wait_done(client, run_id)
        assert progress["status"] == "failed"
        assert "no option data" in progress["error"]


class TestParentLink:
    def test_parent_run_id_round_trips_through_config(self, client):
        client.put("/api/strategies/intraday.py", json={"source": INTRADAY_SOURCE})
        run_id = client.post(
            "/api/runs",
            json={
                "strategy_file": "intraday.py",
                "start_month": "2026-04",
                "end_month": "2026-04",
                "parent_run_id": "20260101-000000-original",
            },
        ).json()["id"]
        detail = client.get(f"/api/runs/{run_id}").json()
        assert detail["config"]["parent_run_id"] == "20260101-000000-original"
        _wait_done(client, run_id)  # let the subprocess finish before teardown
