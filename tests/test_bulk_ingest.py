from pathlib import Path

import pytest

from backtester.data.bulk_ingest import discover_index_files, discover_option_files


@pytest.fixture
def options_root(tmp_path) -> Path:
    """Mimics the real archive layout: era-dependent folder and file names."""
    root = tmp_path / "Python Sorted"
    files = [
        "sorted_data(2010)/index_options/NIFTY/GFDLNFO_01092010_index_options_NIFTY.csv",
        "sorted_data(2015-2016)/index_options/NIFTY/GFDLNFO_01012015_index_options_NIFTY.csv",
        "sorted_data(2021-2022)/index_options/NIFTY/01012021_index_options_NIFTY.csv",
        "sorted_data(2024)/index_options/NIFTY/GFDLNFO_BACKADJUSTED_02012024_index_options_NIFTY.csv",
        "sorted_data(2024)/index_options/BANKNIFTY/GFDLNFO_BACKADJUSTED_02012024_index_options_BANKNIFTY.csv",
        "sorted_data(2024)/index_options/FINNIFTY/GFDLNFO_BACKADJUSTED_02012024_index_options_FINNIFTY.csv",
        "2026/sorted_data(04 2026)/index_options/NIFTY/GFDLNFO_BACKADJUSTED_01042026_index_options_NIFTY.csv",
    ]
    for rel in files:
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.touch()
    return root


@pytest.fixture
def index_root(tmp_path) -> Path:
    root = tmp_path / "Index"
    files = [
        "2015-2018 NF BNF/NIFTY_50_minute_2015-01-01_2015-12-31.csv",
        "2015-2018 NF BNF/NIFTY_BANK_minute_2015-01-01_2015-12-31.csv",
        "2019 NF BNF/2019 APRIL NIFTY.txt",  # 2019 spells full month names
        "2019 NF BNF/2019 APRIL BNF.txt",
        "2020 NF BNF/2020 FEB BIFTY.txt",  # real typo for NIFTY
        "2020 NF BNF/2020 OCT NF.txt",  # abbreviated NIFTY
        "2020 NF BNF/2020 OCT BNF.txt",  # must NOT match the "NF" suffix
        "2024 NF BNF/NIFTYBANK-INDEX 1min 2024 MAY.csv",  # one-off format
        "2026 NF BNF/2026 APR NIFTY.txt",
        "New folder/NIFTY 50_minute_data_kaggle.csv",  # redundant: excluded
    ]
    for rel in files:
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.touch()
    return root


class TestOptionDiscovery:
    def test_filters_by_symbol_and_start_year(self, options_root):
        found = discover_option_files(options_root, ["NIFTY", "BANKNIFTY"], start_year=2015)
        names = [path.name for path, _ in found]
        assert "GFDLNFO_01092010_index_options_NIFTY.csv" not in names  # pre-2015
        assert not any("FINNIFTY" in n for n in names)  # not requested
        assert len(found) == 5

    def test_handles_all_filename_eras(self, options_root):
        found = discover_option_files(options_root, ["NIFTY"], start_year=2015)
        names = [path.name for path, _ in found]
        assert "GFDLNFO_01012015_index_options_NIFTY.csv" in names
        assert "01012021_index_options_NIFTY.csv" in names  # bare 2021 style
        assert "GFDLNFO_BACKADJUSTED_01042026_index_options_NIFTY.csv" in names

    def test_date_ordered_with_symbol_attached(self, options_root):
        found = discover_option_files(options_root, ["NIFTY", "BANKNIFTY"], start_year=2015)
        years = [int(path.name.split("_index_options")[0][-4:]) for path, _ in found]
        assert years == sorted(years)
        symbols = {symbol for _, symbol in found}
        assert symbols == {"NIFTY", "BANKNIFTY"}


class TestIndexDiscovery:
    def test_finds_all_formats_and_maps_symbols(self, index_root):
        found = discover_index_files(index_root, ["NIFTY", "BANKNIFTY"])
        by_name = {path.name: (kind, symbol) for path, kind, symbol in found}
        assert by_name["2019 APRIL BNF.txt"] == ("monthly_txt", "BANKNIFTY")
        assert by_name["NIFTY_BANK_minute_2015-01-01_2015-12-31.csv"] == ("yearly_csv", "BANKNIFTY")
        assert len(found) == 9  # 6 monthly TXTs + 2 yearly CSVs + 1 combined CSV

    def test_filename_variants_map_to_nifty(self, index_root):
        found = discover_index_files(index_root, ["NIFTY", "BANKNIFTY"])
        by_name = {path.name: symbol for path, _, symbol in found}
        assert by_name["2020 FEB BIFTY.txt"] == "NIFTY"
        assert by_name["2020 OCT NF.txt"] == "NIFTY"
        assert by_name["2020 OCT BNF.txt"] == "BANKNIFTY"  # not swallowed by "NF"

    def test_combined_csv_maps_niftybank_to_banknifty(self, index_root):
        found = discover_index_files(index_root, ["NIFTY", "BANKNIFTY"])
        by_name = {path.name: (kind, symbol) for path, kind, symbol in found}
        assert by_name["NIFTYBANK-INDEX 1min 2024 MAY.csv"] == ("combined_csv", "BANKNIFTY")

    def test_kaggle_export_excluded(self, index_root):
        found = discover_index_files(index_root, ["NIFTY", "BANKNIFTY"])
        assert not any("kaggle" in path.name.lower() for path, _, _ in found)

    def test_symbol_filter_applies_to_csvs_only(self, index_root):
        # Monthly TXTs are ALWAYS all returned: their symbol is only a hint
        # (filenames lie — see run()), so filtering happens after pairing.
        found = discover_index_files(index_root, ["NIFTY"])
        by_kind = {}
        for _, kind, symbol in found:
            by_kind.setdefault(kind, []).append(symbol)
        assert len(by_kind["monthly_txt"]) == 6  # all TXTs, both hint symbols
        assert by_kind["yearly_csv"] == ["NIFTY"]
        assert "combined_csv" not in by_kind  # NIFTYBANK csv filtered out


class TestRunAssignsMonthlyTxtSymbolsByPriceLevel:
    def test_swapped_filenames_corrected(self, tmp_path):
        # Real case (Jul-2021, Jan-2023): the NIFTY and BNF filenames are
        # swapped. The price level decides: BANKNIFTY trades far above NIFTY.
        from datetime import datetime

        from backtester.data.bulk_ingest import run
        from backtester.data.repository import DuckDBRepository

        index_root = tmp_path / "Index"
        index_root.mkdir()
        # "NIFTY.txt" holds BANKNIFTY-level prices and vice versa.
        (index_root / "2021 JULY NIFTY.txt").write_text(
            "BANKNIFTY,20210701,09:16,35060,35080,35050,35070,0,0\n"
            "BANKNIFTY,20210701,09:15,35000,35050,34990,35040,0,0\n"
        )
        (index_root / "2021 JULY BNF.txt").write_text(
            "NIFTY,20210701,09:16,15810,15815,15805,15812,0,0\n"
            "NIFTY,20210701,09:15,15800,15810,15795,15805,0,0\n"
        )
        options_root = tmp_path / "Options"
        options_root.mkdir()
        store = tmp_path / "Store"
        run(options_root, index_root, store, ["NIFTY", "BANKNIFTY"], start_year=2015)

        repo = DuckDBRepository(store)
        window = (datetime(2021, 7, 1, 9, 0), datetime(2021, 7, 1, 15, 31))
        nifty = repo.underlying_bars("NIFTY", *window)
        banknifty = repo.underlying_bars("BANKNIFTY", *window)
        assert nifty["close"].max() < 20000  # real NIFTY levels
        assert banknifty["close"].min() > 30000  # real BANKNIFTY levels
