"""AI endpoints, driven through a fake client — no network, no credentials."""

import json

import pytest

from webui.ai.client import AIClient

VALID_CODE = '''
NAME = "AI strategy"
DESCRIPTION = "generated"
PARAMS = [{"name": "quantity", "label": "Lots", "type": "int", "default": 1}]

def create(params, month):
    return None
'''


class FakeAIClient(AIClient):
    def __init__(self, reply: str) -> None:
        self.reply = reply
        self.calls: list[dict] = []

    def complete(self, system, prompt, json_schema=None):
        self.calls.append({"system": system, "prompt": prompt, "json_schema": json_schema})
        return self.reply


def wire(client, reply: str) -> FakeAIClient:
    fake = FakeAIClient(reply)
    client.app.state.ai_client = fake
    return fake


def generation_reply(filename="ai_strategy.py", code=VALID_CODE) -> str:
    return json.dumps({"filename": filename, "logic": ["sells stuff", "holds to expiry"], "code": code})


class TestGenerateStrategy:
    def test_valid_code_reports_valid_with_logic(self, client):
        fake = wire(client, generation_reply())
        out = client.post("/api/ai/strategies/generate", json={"description": "short straddle"}).json()
        assert out["valid"] is True
        assert out["filename"] == "ai_strategy.py"
        assert out["logic"] == ["sells stuff", "holds to expiry"]
        assert out["code"] == VALID_CODE
        # the model was shown the real strategy-facing API and constrained to the schema
        assert "MarketView" in fake.calls[0]["system"]
        assert "ComboOrder" in fake.calls[0]["system"]
        assert fake.calls[0]["json_schema"] is not None
        assert "short straddle" in fake.calls[0]["prompt"]

    def test_broken_code_reports_error(self, client):
        wire(client, generation_reply(code="NAME ="))
        out = client.post("/api/ai/strategies/generate", json={"description": "x"}).json()
        assert out["valid"] is False
        assert "SyntaxError" in out["error"]

    def test_missing_contract_attrs_reports_error(self, client):
        wire(client, generation_reply(code="NAME = 'x'"))
        out = client.post("/api/ai/strategies/generate", json={"description": "x"}).json()
        assert out["valid"] is False
        assert "must define" in out["error"]

    def test_unsafe_filename_reports_error(self, client):
        wire(client, generation_reply(filename="../evil.py"))
        out = client.post("/api/ai/strategies/generate", json={"description": "x"}).json()
        assert out["valid"] is False
        assert "invalid strategy filename" in out["error"]

    def test_blank_description_rejected(self, client):
        wire(client, generation_reply())
        assert client.post("/api/ai/strategies/generate", json={"description": "  "}).status_code == 400


@pytest.fixture
def finished_run(ui_env):
    run_dir = ui_env.runs_dir / "20260101-000000-test"
    run_dir.mkdir()
    (run_dir / "config.json").write_text(
        json.dumps({"strategy_file": "s.py", "symbol": "NIFTY", "start_month": "2026-01", "end_month": "2026-01"}),
        encoding="utf-8",
    )
    (run_dir / "results.json").write_text(json.dumps({"total_pnl": 1000.0}), encoding="utf-8")
    (run_dir / "monthly_summary.csv").write_text(
        "month,expiry,trades,rejections,month_pnl,end_equity\n"
        "2026-01,2026-01-29,1,0,1000.0,101000.0\n",
        encoding="utf-8",
    )
    (run_dir / "trades.csv").write_text(
        "month,legs,opened_at,closed_at,entry_cash_flow,exit_cash_flow,realized_pnl\n"
        "2026-01,legs,2026-01-05T09:20:00,2026-01-05T15:15:00,500.0,500.0,1000.0\n",
        encoding="utf-8",
    )
    return run_dir


class TestRunAnalysis:
    def test_analysis_generated_persisted_and_served(self, client, finished_run):
        fake = wire(client, "## Verdict\nPromising.")
        run_id = finished_run.name
        created = client.post(f"/api/runs/{run_id}/analysis").json()
        assert created == {"markdown": "## Verdict\nPromising."}
        assert (finished_run / "analysis.md").read_text(encoding="utf-8") == "## Verdict\nPromising."
        assert client.get(f"/api/runs/{run_id}/analysis").json() == created
        # the prompt carried the run's actual numbers
        assert "total_pnl" in fake.calls[0]["prompt"]
        assert "monthly_summary" not in fake.calls[0]["prompt"]  # content, not paths
        assert "101000.0" in fake.calls[0]["prompt"]

    def test_get_before_generation_404(self, client, finished_run):
        assert client.get(f"/api/runs/{finished_run.name}/analysis").status_code == 404

    def test_unfinished_run_409(self, client, finished_run):
        (finished_run / "results.json").unlink()
        wire(client, "irrelevant")
        assert client.post(f"/api/runs/{finished_run.name}/analysis").status_code == 409

    def test_unknown_run_404(self, client):
        wire(client, "irrelevant")
        assert client.post("/api/runs/nope/analysis").status_code == 404
        assert client.get("/api/runs/nope/analysis").status_code == 404
