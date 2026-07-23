"""Run lifecycle: launch (spawn the runner subprocess), poll, cancel, delete.

All state lives in the run directory's files; this module never holds a run
in memory, so the UI can restart mid-run without losing anything.
"""

import json
import re
import subprocess
import sys
from datetime import datetime
from pathlib import Path

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from webui.strategy_contract import safe_strategy_path

router = APIRouter(tags=["runs"])

_MONTH_RE = re.compile(r"^\d{4}-\d{2}$")
_RUN_ID_RE = re.compile(r"^[A-Za-z0-9_\-]+$")


class RunRequest(BaseModel):
    strategy_file: str
    strategy_params: dict = Field(default_factory=dict)
    symbol: str = "NIFTY"
    start_month: str
    end_month: str
    initial_cash: float = 500_000.0
    cost_rate: float = 0.001
    naked_margin_rate: float = 0.12
    parent_run_id: str | None = None  # links a follow-up run under its source report


def _runs_dir(request: Request) -> Path:
    return request.app.state.settings.runs_dir


def _run_dir(request: Request, run_id: str) -> Path:
    if not _RUN_ID_RE.match(run_id):
        raise HTTPException(400, f"invalid run id: {run_id!r}")
    path = _runs_dir(request) / run_id
    if not path.is_dir():
        raise HTTPException(404, f"no run {run_id!r}")
    return path


def _pid_alive(pid: int) -> bool:
    out = subprocess.run(
        ["tasklist", "/FI", f"PID eq {pid}", "/NH"], capture_output=True, text=True, check=False
    )
    return str(pid) in out.stdout


def _status(run_dir: Path) -> dict:
    progress_file = run_dir / "progress.json"
    if not progress_file.exists():
        return {"status": "starting"}
    progress = json.loads(progress_file.read_text(encoding="utf-8"))
    if progress.get("status") == "running" and not _pid_alive(int(progress.get("pid", -1))):
        progress["status"] = "cancelled"  # killed or died without a report
    return progress


def _entry(run_dir: Path) -> dict:
    config = json.loads((run_dir / "config.json").read_text(encoding="utf-8"))
    results_file = run_dir / "results.json"
    return {
        "id": run_dir.name,
        "config": {k: v for k, v in config.items() if k not in ("store", "strategies_dir")},
        "progress": _status(run_dir),
        "results": json.loads(results_file.read_text(encoding="utf-8"))
        if results_file.exists()
        else None,
    }


@router.post("/runs")
def launch(request: Request, body: RunRequest) -> dict:
    settings = request.app.state.settings
    if not (_MONTH_RE.match(body.start_month) and _MONTH_RE.match(body.end_month)):
        raise HTTPException(400, "start_month/end_month must be YYYY-MM")
    if body.end_month < body.start_month:
        raise HTTPException(400, "end_month precedes start_month")
    try:
        strategy_path = safe_strategy_path(settings.strategies_dir, body.strategy_file)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    if not strategy_path.exists():
        raise HTTPException(404, f"no strategy file {body.strategy_file!r}")

    run_id = f"{datetime.now():%Y%m%d-%H%M%S}-{strategy_path.stem}"
    run_dir = settings.runs_dir / run_id
    run_dir.mkdir(parents=True)
    config = {
        **body.model_dump(),
        "store": str(settings.store),
        "strategies_dir": str(settings.strategies_dir),
        "created": datetime.now().isoformat(timespec="seconds"),
    }
    (run_dir / "config.json").write_text(json.dumps(config), encoding="utf-8")
    with open(run_dir / "log.txt", "w", encoding="utf-8") as log:
        subprocess.Popen(
            [sys.executable, "-m", "webui.runner", str(run_dir)],
            stdout=log,
            stderr=subprocess.STDOUT,
            creationflags=subprocess.CREATE_NEW_PROCESS_GROUP,
        )
    return {"id": run_id}


@router.get("/runs")
def list_runs(request: Request) -> list[dict]:
    dirs = [d for d in _runs_dir(request).iterdir() if (d / "config.json").exists()]
    return [_entry(d) for d in sorted(dirs, reverse=True)]


@router.get("/runs/{run_id}")
def run_detail(request: Request, run_id: str) -> dict:
    return _entry(_run_dir(request, run_id))


@router.post("/runs/{run_id}/cancel")
def cancel(request: Request, run_id: str) -> dict:
    progress = _status(_run_dir(request, run_id))
    pid = int(progress.get("pid", -1))
    if progress.get("status") == "running" and _pid_alive(pid):
        subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"], capture_output=True, check=False)
        return {"cancelled": run_id}
    return {"cancelled": run_id, "note": "run was not active"}


@router.delete("/runs/{run_id}")
def delete(request: Request, run_id: str) -> dict:
    run_dir = _run_dir(request, run_id)
    if _status(run_dir).get("status") == "running":
        raise HTTPException(409, "run is active — cancel it first")
    import shutil

    shutil.rmtree(run_dir)
    return {"deleted": run_id}
