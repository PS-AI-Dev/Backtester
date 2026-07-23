from datetime import date, datetime
from pathlib import Path

import pytest

from backtester.contracts.contract import OptionContract, OptionType
from backtester.data.ingest import ParquetIngestor
from backtester.data.loaders import (
    OPTION_TICK_COLUMNS,
    UNDERLYING_BAR_COLUMNS,
    OptionTickLoader,
    UnderlyingBarLoader,
)
from backtester.data.prices import ForwardFillPriceResolver
from backtester.data.repository import DuckDBRepository

FIXTURES = Path(__file__).parent / "fixtures"

APR1_OPEN = datetime(2026, 4, 1, 9, 0)
APR1_CLOSE = datetime(2026, 4, 1, 15, 31)
APR2_CLOSE = datetime(2026, 4, 2, 15, 31)


@pytest.fixture
def data_root(tmp_path) -> Path:
    root = tmp_path / "data"
    ingestor = ParquetIngestor(root)
    ingestor.ingest_option_ticks(OptionTickLoader().load(FIXTURES / "options_sample.csv"))
    ingestor.ingest_underlying_bars(UnderlyingBarLoader().load(FIXTURES / "underlying_sample.txt"))
    return root


@pytest.fixture
def repo(data_root) -> DuckDBRepository:
    return DuckDBRepository(data_root)


class TestIngestion:
    def test_hive_partition_layout(self, data_root):
        assert (data_root / "option_ticks" / "year=2026" / "month=04" / "20260401.parquet").exists()
        assert (
            data_root / "underlying_bars" / "year=2026" / "month=04" / "NIFTY_202604.parquet"
        ).exists()

    def test_labels_keep_same_day_sources_separate(self, tmp_path):
        # NIFTY and BANKNIFTY daily archives cover the same dates; their
        # store files must not overwrite each other within a partition.
        root = tmp_path / "labeled"
        ingestor = ParquetIngestor(root)
        ticks = OptionTickLoader().load(FIXTURES / "options_sample.csv")
        ingestor.ingest_option_ticks(ticks, label="NIFTY")
        ingestor.ingest_option_ticks(ticks, label="BANKNIFTY")
        partition = root / "option_ticks" / "year=2026" / "month=04"
        assert (partition / "20260401_NIFTY.parquet").exists()
        assert (partition / "20260401_BANKNIFTY.parquet").exists()

    def test_reingest_is_idempotent(self, data_root, repo):
        before = len(repo.option_ticks("NIFTY", APR1_OPEN, APR1_CLOSE))
        ParquetIngestor(data_root).ingest_option_ticks(
            OptionTickLoader().load(FIXTURES / "options_sample.csv")
        )
        assert len(repo.option_ticks("NIFTY", APR1_OPEN, APR1_CLOSE)) == before

    def test_reingest_removes_stale_duckdb_tmp_file(self, data_root, repo):
        # A killed run leaves DuckDB's 'tmp_'-prefixed staging file behind;
        # it matches *.parquet globs and would break every later query.
        partition = data_root / "option_ticks" / "year=2026" / "month=04"
        stale = partition / "tmp_20260401.parquet"
        stale.write_bytes(b"truncated garbage")
        ParquetIngestor(data_root).ingest_option_ticks(
            OptionTickLoader().load(FIXTURES / "options_sample.csv")
        )
        assert not stale.exists()
        assert len(repo.option_ticks("NIFTY", APR1_OPEN, APR1_CLOSE)) > 0


class TestOptionTickQueries:
    def test_filters_by_underlying(self, repo):
        nifty = repo.option_ticks("NIFTY", APR1_OPEN, APR1_CLOSE)
        assert len(nifty) == 7
        assert set(nifty["underlying"]) == {"NIFTY"}
        nxt50 = repo.option_ticks("NIFTYNXT50", APR1_OPEN, APR1_CLOSE)
        assert len(nxt50) == 1
        assert nxt50.iloc[0]["strike"] == 64000.0

    def test_filters_by_time_range(self, repo):
        morning = repo.option_ticks("NIFTY", APR1_OPEN, datetime(2026, 4, 1, 12, 0))
        assert len(morning) == 4
        assert morning["ts"].max() == datetime(2026, 4, 1, 11, 3)

    def test_ordered_by_ts(self, repo):
        ticks = repo.option_ticks("NIFTY", APR1_OPEN, APR1_CLOSE)
        assert ticks["ts"].is_monotonic_increasing

    def test_unknown_underlying_returns_empty_frame(self, repo):
        result = repo.option_ticks("BANKNIFTY", APR1_OPEN, APR1_CLOSE)
        assert list(result.columns) == OPTION_TICK_COLUMNS
        assert result.empty

    def test_empty_store_returns_empty_frame(self, tmp_path):
        repo = DuckDBRepository(tmp_path / "nothing-ingested")
        result = repo.option_ticks("NIFTY", APR1_OPEN, APR1_CLOSE)
        assert list(result.columns) == OPTION_TICK_COLUMNS
        assert result.empty


class TestUnderlyingBarQueries:
    def test_single_day_range(self, repo):
        bars = repo.underlying_bars("NIFTY", APR1_OPEN, APR1_CLOSE)
        assert len(bars) == 4
        assert bars["ts"].is_monotonic_increasing

    def test_range_across_days(self, repo):
        bars = repo.underlying_bars("NIFTY", APR1_OPEN, APR2_CLOSE)
        assert len(bars) == 8

    def test_post_session_bar_retrievable(self, repo):
        bars = repo.underlying_bars("NIFTY", datetime(2026, 4, 2, 15, 31), APR2_CLOSE)
        assert len(bars) == 1
        assert bars.iloc[0]["close"] == 22936.1

    def test_empty_store_returns_empty_frame(self, tmp_path):
        repo = DuckDBRepository(tmp_path / "nothing-ingested")
        result = repo.underlying_bars("NIFTY", APR1_OPEN, APR1_CLOSE)
        assert list(result.columns) == UNDERLYING_BAR_COLUMNS
        assert result.empty


class TestEndToEndPriceResolution:
    def test_forward_fill_from_stored_ticks(self, repo):
        """Full data-layer path: fixtures → Parquet → DuckDB → resolver."""
        ticks = repo.option_ticks("NIFTY", APR1_OPEN, APR1_CLOSE)
        resolver = ForwardFillPriceResolver.from_frame(ticks)
        contract = OptionContract("NIFTY", date(2026, 4, 7), 22500.0, OptionType.CALL)
        assert resolver.price_at(contract, datetime(2026, 4, 1, 9, 14)) is None
        assert resolver.price_at(contract, datetime(2026, 4, 1, 12, 0)) == 177.0
        assert resolver.price_at(contract, datetime(2026, 4, 1, 15, 30)) == 150.5
