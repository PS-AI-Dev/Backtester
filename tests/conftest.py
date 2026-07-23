"""Shared fixtures for the web UI tests: a tiny store + a wired TestClient."""

from pathlib import Path

import pytest

FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture
def ui_env(tmp_path):
    """A Settings pointing at temp dirs, with the fixture data ingested."""
    from backtester.data.ingest import ParquetIngestor
    from backtester.data.loaders import OptionTickLoader, UnderlyingBarLoader
    from webui.settings import Settings

    store = tmp_path / "store"
    ingestor = ParquetIngestor(store)
    ingestor.ingest_option_ticks(
        OptionTickLoader().load(FIXTURES / "options_sample.csv"), label="NIFTY"
    )
    ingestor.ingest_underlying_bars(UnderlyingBarLoader().load(FIXTURES / "underlying_sample.txt"))
    for sub in ("options_root", "index_root", "strategies", "runs", "uploads"):
        (tmp_path / sub).mkdir()
    return Settings(
        store=store,
        options_root=tmp_path / "options_root",
        index_root=tmp_path / "index_root",
        strategies_dir=tmp_path / "strategies",
        runs_dir=tmp_path / "runs",
        uploads_dir=tmp_path / "uploads",
        frontend_dist=tmp_path / "no-dist",
    )


@pytest.fixture
def client(ui_env):
    from fastapi.testclient import TestClient

    from webui.app import create_app

    return TestClient(create_app(ui_env))
