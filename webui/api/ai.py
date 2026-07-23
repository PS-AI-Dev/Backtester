"""AI endpoints: natural-language strategy generation and run analysis.

The real Anthropic client is created lazily on first use and cached on
``app.state.ai_client``; tests preset that attribute with a fake, so the
suite never needs the SDK's credentials.
"""

from pathlib import Path

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

from webui.ai.client import AIClient, AnthropicAIClient
from webui.ai.run_analysis import ANALYSIS_FILE, analyze_run
from webui.ai.strategy_gen import generate_strategy
from webui.storequeries import StoreQueries

router = APIRouter(tags=["ai"])


class StrategyDescription(BaseModel):
    description: str


def _client(request: Request) -> AIClient:
    client = getattr(request.app.state, "ai_client", None)
    if client is None:
        try:
            client = AnthropicAIClient()
        except Exception as exc:  # missing package or credentials
            raise HTTPException(503, f"AI is not configured: {exc}") from exc
        request.app.state.ai_client = client
    return client


def _run_dir(request: Request, run_id: str) -> Path:
    run_dir = request.app.state.settings.runs_dir / run_id
    if run_dir.parent != request.app.state.settings.runs_dir or not run_dir.is_dir():
        raise HTTPException(404, f"no run {run_id!r}")
    return run_dir


def _complete(fn, *args):
    """Runs an AI call; failures (missing key, network, rate limit) become a
    clean 502 instead of a traceback — the SDK only resolves credentials at
    request time, so construction succeeding proves nothing."""
    try:
        return fn(*args)
    except Exception as exc:  # noqa: BLE001 — every failure mode surfaces to the UI
        raise HTTPException(502, f"AI request failed: {exc}") from exc


@router.post("/ai/strategies/generate")
def generate(request: Request, body: StrategyDescription) -> dict:
    if not body.description.strip():
        raise HTTPException(400, "describe the strategy first")
    return _complete(generate_strategy, _client(request), body.description)


@router.post("/runs/{run_id}/analysis")
def create_analysis(request: Request, run_id: str) -> dict:
    run_dir = _run_dir(request, run_id)
    if not (run_dir / "results.json").exists():
        raise HTTPException(409, "run has no results yet — analyze it once it finishes")
    store = StoreQueries(request.app.state.settings.store)
    return {"markdown": _complete(analyze_run, _client(request), run_dir, store)}


@router.get("/runs/{run_id}/analysis")
def read_analysis(request: Request, run_id: str) -> dict:
    path = _run_dir(request, run_id) / ANALYSIS_FILE
    if not path.exists():
        raise HTTPException(404, "no analysis for this run yet")
    return {"markdown": path.read_text(encoding="utf-8")}
