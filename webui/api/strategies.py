"""CRUD over strategy files. Files are saved even when invalid (work in
progress is allowed); validation results ride along in every response."""

from datetime import datetime
from pathlib import Path

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

from webui.strategy_contract import safe_strategy_path, strategy_meta

router = APIRouter(tags=["strategies"])


class StrategySource(BaseModel):
    source: str


def _dir(request: Request) -> Path:
    return request.app.state.settings.strategies_dir


def _path(request: Request, filename: str) -> Path:
    try:
        return safe_strategy_path(_dir(request), filename)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


def _entry(path: Path) -> dict:
    return {
        "filename": path.name,
        "modified": datetime.fromtimestamp(path.stat().st_mtime).isoformat(timespec="seconds"),
        **strategy_meta(path),
    }


@router.get("/strategies")
def list_strategies(request: Request) -> list[dict]:
    return [_entry(p) for p in sorted(_dir(request).glob("*.py"))]


@router.get("/strategies/{filename}")
def read_strategy(request: Request, filename: str) -> dict:
    path = _path(request, filename)
    if not path.exists():
        raise HTTPException(404, f"no strategy file {filename!r}")
    return {**_entry(path), "source": path.read_text(encoding="utf-8")}


@router.put("/strategies/{filename}")
def write_strategy(request: Request, filename: str, body: StrategySource) -> dict:
    path = _path(request, filename)
    path.write_text(body.source, encoding="utf-8")
    return _entry(path)


@router.delete("/strategies/{filename}")
def delete_strategy(request: Request, filename: str) -> dict:
    path = _path(request, filename)
    if not path.exists():
        raise HTTPException(404, f"no strategy file {filename!r}")
    path.unlink()
    return {"deleted": filename}
