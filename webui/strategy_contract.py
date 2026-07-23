"""The contract a strategy file must satisfy to be runnable from the UI.

A strategy file is a plain Python module in the strategies directory that
defines:

- ``NAME``: display name (str)
- ``DESCRIPTION``: one/two sentences (str)
- ``PARAMS``: list of ``{"name", "label", "type" ("int"|"float"|"str"), "default"}``
  — rendered as the run form and passed to ``create``
- ``create(params: dict, month: MonthContext) -> Strategy``

The runner executes a backtest as monthly chunks (the engine loads a
window's ticks into memory); ``create`` is called once per month with that
month's context, and the strategy must be FLAT again by its month's end —
the runner fails the run if a position survives a chunk.
"""

import importlib.util
import re
import sys
from dataclasses import dataclass
from datetime import date
from pathlib import Path

_FILENAME_RE = re.compile(r"^[A-Za-z0-9_\-]+\.py$")
_REQUIRED = ("NAME", "DESCRIPTION", "PARAMS", "create")


@dataclass(frozen=True)
class MonthContext:
    """What the runner knows about the chunk it is asking a strategy for."""

    year: int
    month: int
    symbol: str
    expiry: date  # the month's final listed expiry (the monthly contract)


def safe_strategy_path(strategies_dir: Path, filename: str) -> Path:
    """Rejects names that escape the strategies directory."""
    if not _FILENAME_RE.match(filename):
        raise ValueError(f"invalid strategy filename: {filename!r}")
    return strategies_dir / filename


def load_strategy_module(path: Path):
    """Imports a strategy file; raises on syntax/contract errors."""
    spec = importlib.util.spec_from_file_location(f"_strategy_{path.stem}", path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    try:
        spec.loader.exec_module(module)
    finally:
        sys.modules.pop(spec.name, None)
    missing = [attr for attr in _REQUIRED if not hasattr(module, attr)]
    if missing:
        raise ValueError(f"strategy file must define {', '.join(missing)}")
    return module


def strategy_meta(path: Path) -> dict:
    """{name, description, params} or {error} — never raises."""
    try:
        module = load_strategy_module(path)
        return {
            "name": module.NAME,
            "description": module.DESCRIPTION,
            "params": module.PARAMS,
        }
    except Exception as exc:  # noqa: BLE001 — surfaced to the UI, not fatal
        return {"error": f"{type(exc).__name__}: {exc}"}
