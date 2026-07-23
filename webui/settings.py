"""Filesystem locations the UI operates on.

Everything is injected (tests point at temp dirs); ``from_env`` supplies the
real machine's defaults, overridable via environment variables.
"""

import os
from dataclasses import dataclass
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[1]

_DEFAULTS = {
    "BT_STORE": r"C:\Users\PYTra\Desktop\Projects\Trading_Master\ParquetStore",
    "BT_OPTIONS_ROOT": r"C:\Users\PYTra\Desktop\HP Data\Data\Python Sorted",
    "BT_INDEX_ROOT": r"C:\Users\PYTra\Desktop\Data\Index",
    "BT_STRATEGIES_DIR": str(_ROOT / "strategies"),
    "BT_RUNS_DIR": str(_ROOT / "runs"),
    "BT_UPLOADS_DIR": str(_ROOT / "uploads"),
}


@dataclass(frozen=True)
class Settings:
    store: Path
    options_root: Path
    index_root: Path
    strategies_dir: Path
    runs_dir: Path
    uploads_dir: Path
    frontend_dist: Path = _ROOT / "webui" / "frontend" / "dist"

    @classmethod
    def from_env(cls) -> "Settings":
        get = lambda key: Path(os.environ.get(key, _DEFAULTS[key]))  # noqa: E731
        return cls(
            store=get("BT_STORE"),
            options_root=get("BT_OPTIONS_ROOT"),
            index_root=get("BT_INDEX_ROOT"),
            strategies_dir=get("BT_STRATEGIES_DIR"),
            runs_dir=get("BT_RUNS_DIR"),
            uploads_dir=get("BT_UPLOADS_DIR"),
        )
