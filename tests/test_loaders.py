from pathlib import Path

import pandas as pd
import pytest

from backtester.data.loaders import (
    OPTION_TICK_COLUMNS,
    UNDERLYING_BAR_COLUMNS,
    IndexCombinedDatetimeCsvLoader,
    IndexYearlyCsvLoader,
    OptionTickLoader,
    UnderlyingBarLoader,
)

FIXTURES = Path(__file__).parent / "fixtures"


class TestOptionTickLoader:
    @pytest.fixture
    def ticks(self) -> pd.DataFrame:
        return OptionTickLoader().load(FIXTURES / "options_sample.csv")

    def test_schema(self, ticks):
        assert list(ticks.columns) == OPTION_TICK_COLUMNS
        assert len(ticks) == 8

    def test_contract_identity_columns(self, ticks):
        row = ticks[ticks["ticker"] == "NIFTYNXT5028APR2664000CE.NFO"].iloc[0]
        assert row["underlying"] == "NIFTYNXT50"
        assert row["expiry"] == pd.Timestamp(2026, 4, 28)
        assert row["strike"] == 64000.0
        assert row["option_type"] == "CE"

    def test_timestamps_minute_floored(self, ticks):
        row = ticks[ticks["ticker"] == "NIFTY05MAY2622300PE.NFO"].iloc[0]
        assert row["ts"] == pd.Timestamp(2026, 4, 1, 10, 56)

    def test_sorted_by_ts(self, ticks):
        assert ticks["ts"].is_monotonic_increasing
        assert ticks.iloc[0]["ticker"] == "NIFTY07APR2622500CE.NFO"  # 09:15 bar

    def test_all_underlyings_kept(self, ticks):
        # Parse everything, filter at query time — the agreed handling of the
        # NIFTYNXT50 rows found in the real "NIFTY" files.
        assert set(ticks["underlying"]) == {"NIFTY", "NIFTYNXT50"}

    def test_ohlc_volume_oi_roundtrip(self, ticks):
        row = ticks[
            (ticks["ticker"] == "NIFTY05MAY2622700PE.NFO")
            & (ticks["ts"] == pd.Timestamp(2026, 4, 1, 13, 40))
        ].iloc[0]
        assert row["open"] == 490.0
        assert row["high"] == 583.0
        assert row["low"] == 490.0
        assert row["close"] == 583.0
        assert row["volume"] == 65
        assert row["open_interest"] == 130


class TestOptionTickLoaderOldFormats:
    def test_monthly_era_file(self):
        """2019-era file: YYMMM tickers, single-digit hours, MINIFTY rows."""
        ticks = OptionTickLoader().load(FIXTURES / "options_sample_monthly.csv")
        assert len(ticks) == 4
        dec = ticks[ticks["ticker"] == "NIFTY19DEC10000CE.NFO"].iloc[0]
        assert dec["expiry"] == pd.Timestamp(2019, 12, 26)  # last Thursday
        assert dec["strike"] == 10000.0
        early = ticks[ticks["ts"] == pd.Timestamp(2019, 1, 1, 9, 37)]
        assert len(early) == 1  # 9:37:59 single-digit hour parsed
        assert set(ticks["underlying"]) == {"NIFTY", "MINIFTY"}

    def test_dashed_date_era_file(self, tmp_path):
        """2021–2022 files use DD-MM-YYYY in the Date column."""
        path = tmp_path / "01012021_index_options_NIFTY.csv"
        path.write_text(
            "Ticker,Date,Time,Open,High,Low,Close,Volume,Open Interest\n"
            "NIFTY04FEB2113000PE.NFO,01-01-2021,09:22:59,141.0,141.0,141.0,141.0,75,0\n"
        )
        ticks = OptionTickLoader().load(path)
        assert ticks.iloc[0]["ts"] == pd.Timestamp(2021, 1, 1, 9, 22)
        assert ticks.iloc[0]["expiry"] == pd.Timestamp(2021, 2, 4)

    # Header cells found corrupted in the real 2015–2017 archives; column
    # order is fixed, so the loader names the first three positionally.
    @pytest.mark.parametrize(
        "header",
        [
            "Ticker,Date, Time,Open,High,Low,Close,Volume,Open Interest",
            "Ticker,Ticker,Time,Open,High,Low,Close,Volume,Open Interest",
            "Ticker,Date,a,Open,High,Low,Close,Volume,Open Interest",
        ],
    )
    def test_corrupted_header_variants(self, tmp_path, header):
        path = tmp_path / "GFDLNFO_04012016_index_options_NIFTY.csv"
        path.write_text(
            f"{header}\n"
            "NIFTY16DEC10000CE.NFO,04/01/2016,11:31:59,49.0,49.0,46.05,46.05,150,47825\n"
        )
        ticks = OptionTickLoader().load(path)
        assert ticks.iloc[0]["ts"] == pd.Timestamp(2016, 1, 4, 11, 31)
        assert ticks.iloc[0]["expiry"] == pd.Timestamp(2016, 12, 29)
        assert ticks.iloc[0]["open_interest"] == 47825

    def test_duplicate_contract_minute_keeps_highest_volume_row(self, tmp_path):
        # Real case (13-Sep-2021): a stray post-close print lands on the same
        # minute as the real 15:30 bar; the higher-volume row must win.
        path = tmp_path / "13092021_index_options_NIFTY.csv"
        path.write_text(
            "Ticker,Date,Time,Open,High,Low,Close,Volume,Open Interest\n"
            "NIFTY16SEP2117450CE.NFO,13-09-2021,15:30:59,59.35,59.35,45.6,47.4,177950,669700\n"
            "NIFTY16SEP2117450CE.NFO,13-09-2021,15:30:59,38.0,38.0,38.0,38.0,50,1344050\n"
        )
        ticks = OptionTickLoader().load(path)
        assert len(ticks) == 1
        assert ticks.iloc[0]["close"] == 47.4
        assert ticks.iloc[0]["volume"] == 177950

    def test_whitespace_in_date_and_time_values(self, tmp_path):
        # Real 2015 files carry values like ' 23/12/2015'.
        path = tmp_path / "GFDLNFO_23122015_index_options_NIFTY.csv"
        path.write_text(
            "Ticker,Date,Time,Open,High,Low,Close,Volume,Open Interest\n"
            "NIFTY16DEC10000CE.NFO, 23/12/2015,11:31:59 ,49.0,49.0,46.05,46.05,150,47825\n"
        )
        ticks = OptionTickLoader().load(path)
        assert ticks.iloc[0]["ts"] == pd.Timestamp(2015, 12, 23, 11, 31)


class TestIndexYearlyCsvLoader:
    @pytest.fixture
    def bars(self) -> pd.DataFrame:
        return IndexYearlyCsvLoader().load(FIXTURES / "index_yearly_sample.csv")

    def test_schema_and_symbol_normalization(self, bars):
        assert list(bars.columns) == UNDERLYING_BAR_COLUMNS
        assert set(bars["symbol"]) == {"NIFTY", "BANKNIFTY"}  # not "NIFTY 50"
        assert (bars["open_interest"] == 0).all()

    def test_iso_timestamps_normalized(self, bars):
        nifty = bars[bars["symbol"] == "NIFTY"]
        assert nifty.iloc[0]["ts"] == pd.Timestamp(2015, 1, 9, 9, 15)
        assert nifty.iloc[0]["close"] == 8292.1


class TestUnderlyingBarLoader:
    @pytest.fixture
    def bars(self) -> pd.DataFrame:
        return UnderlyingBarLoader().load(FIXTURES / "underlying_sample.txt")

    def test_schema(self, bars):
        assert list(bars.columns) == UNDERLYING_BAR_COLUMNS
        assert len(bars) == 8
        assert set(bars["symbol"]) == {"NIFTY"}

    def test_sorted_ascending_despite_reverse_chronological_file(self, bars):
        assert bars["ts"].is_monotonic_increasing
        assert bars.iloc[0]["ts"] == pd.Timestamp(2026, 4, 1, 9, 15)
        assert bars.iloc[-1]["ts"] == pd.Timestamp(2026, 4, 2, 15, 31)

    def test_post_session_bar_kept(self, bars):
        row = bars[bars["ts"] == pd.Timestamp(2026, 4, 2, 15, 31)].iloc[0]
        assert row["close"] == 22936.1

    def test_values_roundtrip(self, bars):
        row = bars[bars["ts"] == pd.Timestamp(2026, 4, 1, 9, 15)].iloc[0]
        assert row["open"] == 22878.9
        assert row["close"] == 22843.45
        assert row["volume"] == 0

    def test_verbatim_repeated_bar_dropped(self, tmp_path):
        # Real case (Oct-2022): a bar repeated verbatim in the raw file.
        path = tmp_path / "2022 OCT BNF.txt"
        line = "BANKNIFTY,20221021,14:02,40770.0,40780.0,40765.0,40779.5,0,0\n"
        path.write_text(line + line)
        bars = UnderlyingBarLoader().load(path)
        assert len(bars) == 1


class TestIndexCombinedDatetimeCsvLoader:
    def test_one_off_may_2024_format(self, tmp_path):
        # "NIFTYBANK-INDEX 1min 2024 MAY.csv": headerless, combined
        # DD/MM/YYYY HH:MM datetime, no open-interest column.
        path = tmp_path / "NIFTYBANK-INDEX 1min 2024 MAY.csv"
        path.write_text(
            "BANKNIFTY,02/05/2024 09:15,49262,49483.9,49221.45,49450.35,0\n"
            "BANKNIFTY,02/05/2024 09:16,49455.2,49521.3,49455.2,49491.25,0\n"
        )
        bars = IndexCombinedDatetimeCsvLoader().load(path)
        assert list(bars.columns) == UNDERLYING_BAR_COLUMNS
        assert len(bars) == 2
        assert bars.iloc[0]["ts"] == pd.Timestamp(2024, 5, 2, 9, 15)
        assert bars.iloc[0]["close"] == 49450.35
        assert (bars["open_interest"] == 0).all()


class TestIndexYearlyCsvLoaderDuplicates:
    def test_sub_minute_duplicate_keeps_latest_print(self, tmp_path):
        # Real case (2015 CSV): 11:54:01 and 11:54:10 both floor to 11:54
        # with slightly different opens — the minute's latest print wins.
        path = tmp_path / "NIFTY_50_minute_2015.csv"
        path.write_text(
            "symbol,date,open,high,low,close,volume\n"
            "NIFTY 50,2015-06-29 11:54:01,8217.6,8217.8,8216.65,8217.15,0\n"
            "NIFTY 50,2015-06-29 11:54:10,8217.55,8217.8,8216.65,8217.15,0\n"
        )
        bars = IndexYearlyCsvLoader().load(path)
        assert len(bars) == 1
        assert bars.iloc[0]["open"] == 8217.55
