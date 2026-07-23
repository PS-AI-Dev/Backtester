from datetime import date, datetime

import pandas as pd
import pytest

from backtester.contracts.contract import OptionContract, OptionType
from backtester.data.prices import ForwardFillPriceResolver, ForwardFillSeries, PriceSource


def ts(day: int, hour: int, minute: int) -> datetime:
    return datetime(2026, 4, day, hour, minute)


class TestForwardFillSeries:
    @pytest.fixture
    def series(self) -> ForwardFillSeries:
        return ForwardFillSeries(
            [(ts(1, 10, 56), 290.1), (ts(1, 11, 3), 490.0), (ts(1, 13, 40), 583.0)]
        )

    def test_exact_timestamp_hit(self, series):
        assert series.price_at(ts(1, 11, 3)) == 490.0

    def test_between_trades_uses_last_trade(self, series):
        assert series.price_at(ts(1, 12, 30)) == 490.0

    def test_before_first_trade_is_none(self, series):
        assert series.price_at(ts(1, 9, 15)) is None

    def test_after_last_trade_carries_forward(self, series):
        assert series.price_at(ts(1, 15, 30)) == 583.0

    def test_carries_across_day_boundary(self, series):
        # Unbounded forward-fill: an illiquid contract keeps yesterday's last
        # traded price until it trades again (SPEC §3.3).
        assert series.price_at(ts(2, 9, 20)) == 583.0

    def test_single_observation(self):
        series = ForwardFillSeries([(ts(1, 12, 17), 999.0)])
        assert series.price_at(ts(1, 12, 16)) is None
        assert series.price_at(ts(1, 12, 17)) == 999.0
        assert series.price_at(ts(1, 15, 30)) == 999.0

    def test_unsorted_input_is_sorted(self):
        series = ForwardFillSeries(
            [(ts(1, 13, 40), 583.0), (ts(1, 10, 56), 290.1), (ts(1, 11, 3), 490.0)]
        )
        assert series.price_at(ts(1, 11, 0)) == 290.1
        assert series.price_at(ts(1, 14, 0)) == 583.0

    def test_duplicate_timestamp_raises(self):
        with pytest.raises(ValueError):
            ForwardFillSeries([(ts(1, 10, 56), 290.1), (ts(1, 10, 56), 291.0)])

    def test_empty_series_has_no_price(self):
        assert ForwardFillSeries([]).price_at(ts(1, 12, 0)) is None


class TestForwardFillPriceResolver:
    @pytest.fixture
    def put_22300(self) -> OptionContract:
        return OptionContract("NIFTY", date(2026, 5, 5), 22300.0, OptionType.PUT)

    @pytest.fixture
    def call_22500(self) -> OptionContract:
        return OptionContract("NIFTY", date(2026, 4, 7), 22500.0, OptionType.CALL)

    @pytest.fixture
    def resolver(self, put_22300, call_22500) -> ForwardFillPriceResolver:
        return ForwardFillPriceResolver(
            {
                put_22300: [(ts(1, 10, 56), 290.1)],
                call_22500: [(ts(1, 9, 15), 181.2), (ts(1, 9, 18), 177.0)],
            }
        )

    def test_is_a_price_source(self, resolver):
        assert isinstance(resolver, PriceSource)

    def test_contracts_are_independent(self, resolver, put_22300, call_22500):
        assert resolver.price_at(put_22300, ts(1, 9, 16)) is None
        assert resolver.price_at(call_22500, ts(1, 9, 16)) == 181.2

    def test_forward_fills_per_contract(self, resolver, put_22300, call_22500):
        assert resolver.price_at(put_22300, ts(1, 15, 30)) == 290.1
        assert resolver.price_at(call_22500, ts(1, 15, 30)) == 177.0

    def test_unknown_contract_raises_key_error(self, resolver):
        stranger = OptionContract("NIFTY", date(2026, 6, 30), 23000.0, OptionType.CALL)
        with pytest.raises(KeyError):
            resolver.price_at(stranger, ts(1, 12, 0))


class TestFromFrame:
    def test_builds_one_series_per_contract(self):
        frame = pd.DataFrame(
            {
                "underlying": ["NIFTY", "NIFTY", "NIFTY"],
                "expiry": [pd.Timestamp(2026, 4, 7)] * 2 + [pd.Timestamp(2026, 5, 5)],
                "strike": [22500.0, 22500.0, 22300.0],
                "option_type": ["CE", "CE", "PE"],
                "ts": [ts(1, 9, 18), ts(1, 9, 15), ts(1, 10, 56)],  # deliberately unsorted
                "close": [177.0, 181.2, 290.1],
            }
        )
        resolver = ForwardFillPriceResolver.from_frame(frame)
        call = OptionContract("NIFTY", date(2026, 4, 7), 22500.0, OptionType.CALL)
        put = OptionContract("NIFTY", date(2026, 5, 5), 22300.0, OptionType.PUT)
        assert resolver.price_at(call, ts(1, 9, 16)) == 181.2
        assert resolver.price_at(call, ts(1, 12, 0)) == 177.0
        assert resolver.price_at(put, ts(1, 9, 16)) is None
        assert resolver.price_at(put, ts(1, 12, 0)) == 290.1

    def test_empty_frame_yields_resolver_with_no_contracts(self):
        frame = pd.DataFrame(
            columns=["underlying", "expiry", "strike", "option_type", "ts", "close"]
        )
        resolver = ForwardFillPriceResolver.from_frame(frame)
        contract = OptionContract("NIFTY", date(2026, 4, 7), 22500.0, OptionType.CALL)
        with pytest.raises(KeyError):
            resolver.price_at(contract, ts(1, 12, 0))
