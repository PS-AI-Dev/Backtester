from datetime import date, datetime

import pytest

from backtester.data.timestamps import TimestampNormalizer


@pytest.fixture
def normalizer() -> TimestampNormalizer:
    return TimestampNormalizer()


class TestOptionTimestamps:
    def test_minute_floored(self, normalizer):
        assert normalizer.parse_option("01/04/2026", "10:56:59") == datetime(2026, 4, 1, 10, 56)

    def test_session_open_and_close(self, normalizer):
        assert normalizer.parse_option("01/04/2026", "09:15:59") == datetime(2026, 4, 1, 9, 15)
        assert normalizer.parse_option("01/04/2026", "15:30:59") == datetime(2026, 4, 1, 15, 30)

    def test_day_month_order_is_dd_mm(self, normalizer):
        # 01/04/2026 is 1 April, not 4 January.
        assert normalizer.parse_option("01/04/2026", "12:00:00").month == 4

    def test_dashed_date_variant(self, normalizer):
        # The 2021–2022 archives use dashes: 01-01-2021.
        assert normalizer.parse_option("01-01-2021", "09:22:59") == datetime(2021, 1, 1, 9, 22)

    def test_single_digit_hour(self, normalizer):
        # Old archives drop the leading zero: 9:37:59.
        assert normalizer.parse_option("01/09/2010", "9:37:59") == datetime(2010, 9, 1, 9, 37)

    def test_parse_option_date(self, normalizer):
        assert normalizer.parse_option_date("01/04/2026") == date(2026, 4, 1)
        assert normalizer.parse_option_date("01-01-2021") == date(2021, 1, 1)

    @pytest.mark.parametrize(
        ("date_str", "time_str"),
        [
            ("20260401", "09:15"),      # underlying format fed to option parser
            ("2026/04/01", "09:15:59"),
            ("01/04/2026", "09:15"),    # missing seconds
        ],
    )
    def test_wrong_format_raises(self, normalizer, date_str, time_str):
        with pytest.raises(ValueError):
            normalizer.parse_option(date_str, time_str)


class TestUnderlyingTimestamps:
    def test_basic(self, normalizer):
        assert normalizer.parse_underlying("20260401", "09:15") == datetime(2026, 4, 1, 9, 15)

    def test_post_session_bar_is_accepted(self, normalizer):
        # Real files carry a 15:31 bar; the normalizer does not police sessions.
        assert normalizer.parse_underlying("20260402", "15:31") == datetime(2026, 4, 2, 15, 31)

    @pytest.mark.parametrize(
        ("date_str", "time_str"),
        [
            ("01/04/2026", "09:15"),    # option format fed to underlying parser
            ("20260401", "09:15:59"),   # unexpected seconds
            ("202604", "09:15"),        # day component missing
        ],
    )
    def test_wrong_format_raises(self, normalizer, date_str, time_str):
        with pytest.raises(ValueError):
            normalizer.parse_underlying(date_str, time_str)


class TestIsoTimestamps:
    def test_yearly_index_csv_format(self, normalizer):
        assert normalizer.parse_underlying_iso("2015-01-09 09:15:00") == datetime(2015, 1, 9, 9, 15)

    def test_wrong_format_raises(self, normalizer):
        with pytest.raises(ValueError):
            normalizer.parse_underlying_iso("09/01/2015 09:15")


class TestFeedAlignment:
    def test_same_market_minute_compares_equal(self, normalizer):
        # An option bar stamped :59 and the underlying bar labeling the same
        # minute must normalize to the identical timestamp.
        option_ts = normalizer.parse_option("01/04/2026", "09:15:59")
        underlying_ts = normalizer.parse_underlying("20260401", "09:15")
        assert option_ts == underlying_ts
