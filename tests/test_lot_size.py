from datetime import date

import pytest

from backtester.reference.lot_size import LotSizeEntry, LotSizeTable


class TestLookup:
    @pytest.fixture
    def table(self) -> LotSizeTable:
        return LotSizeTable(
            [
                LotSizeEntry("NIFTY", date(2024, 1, 1), date(2025, 3, 31), 50),
                LotSizeEntry("NIFTY", date(2025, 4, 1), None, 65),
                LotSizeEntry("BANKNIFTY", date(2024, 1, 1), None, 30),
            ]
        )

    def test_within_closed_range(self, table):
        assert table.lot_size("NIFTY", date(2024, 6, 15)) == 50

    def test_range_bounds_are_inclusive(self, table):
        assert table.lot_size("NIFTY", date(2024, 1, 1)) == 50
        assert table.lot_size("NIFTY", date(2025, 3, 31)) == 50
        assert table.lot_size("NIFTY", date(2025, 4, 1)) == 65

    def test_open_ended_range_is_still_current(self, table):
        assert table.lot_size("NIFTY", date(2099, 1, 1)) == 65

    def test_symbols_are_independent(self, table):
        assert table.lot_size("BANKNIFTY", date(2026, 4, 1)) == 30

    def test_unknown_symbol_raises_key_error(self, table):
        with pytest.raises(KeyError):
            table.lot_size("FINNIFTY", date(2026, 4, 1))

    def test_date_before_all_ranges_raises_lookup_error(self, table):
        with pytest.raises(LookupError):
            table.lot_size("NIFTY", date(2023, 12, 31))

    def test_gap_between_ranges_raises_lookup_error(self):
        table = LotSizeTable(
            [
                LotSizeEntry("NIFTY", date(2024, 1, 1), date(2024, 6, 30), 50),
                LotSizeEntry("NIFTY", date(2025, 1, 1), None, 65),
            ]
        )
        with pytest.raises(LookupError):
            table.lot_size("NIFTY", date(2024, 9, 1))


class TestValidation:
    def test_overlapping_ranges_rejected(self):
        with pytest.raises(ValueError):
            LotSizeTable(
                [
                    LotSizeEntry("NIFTY", date(2024, 1, 1), date(2025, 4, 1), 50),
                    LotSizeEntry("NIFTY", date(2025, 4, 1), None, 65),
                ]
            )

    def test_open_ended_range_must_be_last(self):
        with pytest.raises(ValueError):
            LotSizeTable(
                [
                    LotSizeEntry("NIFTY", date(2024, 1, 1), None, 50),
                    LotSizeEntry("NIFTY", date(2025, 4, 1), None, 65),
                ]
            )

    def test_inverted_range_rejected(self):
        with pytest.raises(ValueError):
            LotSizeTable([LotSizeEntry("NIFTY", date(2025, 4, 1), date(2024, 1, 1), 65)])

    def test_nonpositive_lot_size_rejected(self):
        with pytest.raises(ValueError):
            LotSizeTable([LotSizeEntry("NIFTY", date(2024, 1, 1), None, 0)])


class TestCurrentDefaults:
    def test_nifty_is_65_for_any_date(self):
        # SPEC §11.2 placeholder: only the current value is confirmed, so it
        # applies to all dates until historical ranges are sourced.
        table = LotSizeTable.with_current_defaults()
        assert table.lot_size("NIFTY", date(2026, 4, 1)) == 65
        assert table.lot_size("NIFTY", date(2010, 1, 1)) == 65

    def test_banknifty_is_30_for_any_date(self):
        # Derived from the volume GCD of the April-2026 archive; same
        # all-dates placeholder caveat as NIFTY.
        table = LotSizeTable.with_current_defaults()
        assert table.lot_size("BANKNIFTY", date(2026, 4, 1)) == 30
        assert table.lot_size("BANKNIFTY", date(2015, 1, 9)) == 30
