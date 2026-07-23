from datetime import date

import pytest

from backtester.contracts.contract import OptionContract, OptionType
from backtester.contracts.ticker_parser import TickerParseError, TickerParser


@pytest.fixture
def parser() -> TickerParser:
    return TickerParser()


class TestParseValidTickers:
    def test_nifty_put(self, parser):
        contract = parser.parse("NIFTY05MAY2622300PE.NFO")
        assert contract.underlying == "NIFTY"
        assert contract.expiry == date(2026, 5, 5)
        assert contract.strike == 22300.0
        assert contract.option_type is OptionType.PUT
        assert contract.ticker == "NIFTY05MAY2622300PE.NFO"

    def test_nifty_call(self, parser):
        contract = parser.parse("NIFTY07APR2622500CE.NFO")
        assert contract.underlying == "NIFTY"
        assert contract.expiry == date(2026, 4, 7)
        assert contract.strike == 22500.0
        assert contract.option_type is OptionType.CALL

    def test_symbol_ending_in_digits(self, parser):
        # Real files contain NIFTYNXT50 contracts; the trailing "50" must not
        # be swallowed into the expiry or strike.
        contract = parser.parse("NIFTYNXT5028APR2664000CE.NFO")
        assert contract.underlying == "NIFTYNXT50"
        assert contract.expiry == date(2026, 4, 28)
        assert contract.strike == 64000.0
        assert contract.option_type is OptionType.CALL

    def test_long_dated_expiry(self, parser):
        contract = parser.parse("NIFTY24DEC2926000CE.NFO")
        assert contract.expiry == date(2029, 12, 24)
        assert contract.strike == 26000.0

    def test_short_strike(self, parser):
        contract = parser.parse("NIFTY07APR26900PE.NFO")
        assert contract.strike == 900.0

    @pytest.mark.parametrize(
        ("mmm", "month"),
        [("JAN", 1), ("FEB", 2), ("MAR", 3), ("APR", 4), ("MAY", 5), ("JUN", 6),
         ("JUL", 7), ("AUG", 8), ("SEP", 9), ("OCT", 10), ("NOV", 11), ("DEC", 12)],
    )
    def test_all_months(self, parser, mmm, month):
        contract = parser.parse(f"NIFTY15{mmm}2622000CE.NFO")
        assert contract.expiry == date(2026, month, 15)


class TestMonthlyFormatWithTradeDate:
    """The 2010 – early-2019 archives use {SYMBOL}{YYMMM}{STRIKE}: no day,
    expiry = last Thursday of the month. The file's trade date disambiguates
    the two eras."""

    def test_monthly_ticker_resolves_to_last_thursday(self, parser):
        contract = parser.parse("NIFTY19DEC10000CE.NFO", trade_date=date(2019, 1, 1))
        assert contract.underlying == "NIFTY"
        assert contract.expiry == date(2019, 12, 26)  # last Thursday of Dec 2019
        assert contract.strike == 10000.0
        assert contract.option_type is OptionType.CALL

    def test_minifty_monthly(self, parser):
        contract = parser.parse("MINIFTY10OCT5600CE.NFO", trade_date=date(2010, 9, 1))
        assert contract.underlying == "MINIFTY"
        assert contract.expiry == date(2010, 10, 28)
        assert contract.strike == 5600.0

    def test_day_format_still_wins_when_monthly_reading_is_stale(self, parser):
        # NIFTY31DEC2010500PE on a 2019 trade date: monthly reading would be
        # year 31 (2031, too far); day reading 31-Dec-2020 @10500 is right.
        contract = parser.parse("NIFTY31DEC2010500PE.NFO", trade_date=date(2019, 7, 1))
        assert contract.expiry == date(2020, 12, 31)
        assert contract.strike == 10500.0

    def test_day_format_with_trade_date(self, parser):
        contract = parser.parse("NIFTY04FEB2113000PE.NFO", trade_date=date(2021, 1, 1))
        assert contract.expiry == date(2021, 2, 4)
        assert contract.strike == 13000.0

    def test_monthly_ticker_without_trade_date_is_rejected(self, parser):
        # Day-format reading would be 19-Dec-2010 with leading-zero strike
        # "000" — silently wrong; the strike rule rejects it, and without a
        # trade date the monthly reading is never attempted.
        with pytest.raises(TickerParseError):
            parser.parse("NIFTY19DEC10000CE.NFO")

    def test_expired_reading_rejected(self, parser):
        # Monthly reading is Dec 2019 — before a 2026 trade date, and the day
        # reading (2010) is even staler: nothing plausible remains.
        with pytest.raises(TickerParseError):
            parser.parse("NIFTY19DEC10000CE.NFO", trade_date=date(2026, 1, 1))

    def test_modern_tickers_unaffected_by_trade_date(self, parser):
        contract = parser.parse("NIFTY05MAY2622300PE.NFO", trade_date=date(2026, 4, 1))
        assert contract.expiry == date(2026, 5, 5)
        assert contract.strike == 22300.0

    def test_double_reading_resolved_in_modern_era(self, parser):
        # NIFTYNXT5028APR2664000CE also reads as a monthly Apr-2028 contract
        # with an absurd strike; post-switch trade dates never attempt the
        # monthly format (and the 2.6M strike is implausible anyway).
        contract = parser.parse("NIFTYNXT5028APR2664000CE.NFO", trade_date=date(2026, 4, 1))
        assert contract.underlying == "NIFTYNXT50"
        assert contract.expiry == date(2026, 4, 28)
        assert contract.strike == 64000.0

    def test_modern_leaps_not_misread_as_monthly(self, parser):
        # NIFTY24DEC2926000CE in a 2024 file is the 24-Dec-2029 LEAPS @26000,
        # not a Dec-2024 monthly @2926000 — the monthly format died with the
        # 2019 switch. This misparse corrupted 105k rows of 2024 data once.
        contract = parser.parse("NIFTY24DEC2926000CE.NFO", trade_date=date(2024, 1, 15))
        assert contract.expiry == date(2029, 12, 24)
        assert contract.strike == 26000.0


class TestPre2019WeeklyAndStaleTickers:
    """BANKNIFTY weeklies used the day format from mid-2016, coexisting with
    monthly tickers — the formats are not era-exclusive. Files also quote
    contracts that expired up to ~4 weeks earlier (stale rows)."""

    def test_pre2019_weekly_beats_far_monthly_reading(self, parser):
        # The bug that corrupted the store: the Dec-2021 monthly reading
        # (strike 1726000) used to win on pre-2019 trade dates. The real
        # contract is the 21-Dec-2017 weekly @26000.
        contract = parser.parse("BANKNIFTY21DEC1726000CE.NFO", trade_date=date(2017, 12, 18))
        assert contract.underlying == "BANKNIFTY"
        assert contract.expiry == date(2017, 12, 21)
        assert contract.strike == 26000.0

    def test_stale_weekly_beats_live_but_absurd_monthly_reading(self, parser):
        # BANKNIFTY20APR1719900PE traded 6 days after the 20-Apr-2017 weekly
        # expired: the Apr-2020 monthly reading is live but its strike
        # (1,719,900) is impossible — the stale weekly is the real contract.
        contract = parser.parse("BANKNIFTY20APR1719900PE.NFO", trade_date=date(2017, 4, 26))
        assert contract.expiry == date(2017, 4, 20)
        assert contract.strike == 19900.0

    def test_genuine_monthly_beats_far_day_reading(self, parser):
        # BANKNIFTY17FEB20500CE also reads as a 17-Feb-2020 contract @500;
        # the monthly Feb-2017 reading is nearer and must win.
        contract = parser.parse("BANKNIFTY17FEB20500CE.NFO", trade_date=date(2017, 2, 1))
        assert contract.expiry == date(2017, 2, 23)  # last Thursday Feb 2017
        assert contract.strike == 20500.0

    def test_live_monthly_beats_expired_day_reading(self, parser):
        # BANKNIFTY18JAN17400CE traded 2017-02-10: the day reading
        # (18-Jan-2017) is expired but within grace; the live Jan-2018
        # monthly reading must win regardless of being farther out.
        contract = parser.parse("BANKNIFTY18JAN17400CE.NFO", trade_date=date(2017, 2, 10))
        assert contract.expiry == date(2018, 1, 25)  # last Thursday Jan 2018
        assert contract.strike == 17400.0

    def test_stale_weekly_row_parses_within_grace(self, parser):
        # Real 2017 files quote weeklies a few days after they expired.
        contract = parser.parse("BANKNIFTY02FEB1720200CE.NFO", trade_date=date(2017, 2, 6))
        assert contract.expiry == date(2017, 2, 2)
        assert contract.strike == 20200.0

    def test_stale_monthly_row_parses_within_grace(self, parser):
        contract = parser.parse("NIFTY17JAN10150CE.NFO", trade_date=date(2017, 1, 31))
        assert contract.expiry == date(2017, 1, 26)  # last Thursday Jan 2017
        assert contract.strike == 10150.0

    def test_stale_other_index_symbol_parses(self, parser):
        contract = parser.parse("NIFTYCPSE17JAN2650CE.NFO", trade_date=date(2017, 1, 30))
        assert contract.underlying == "NIFTYCPSE"
        assert contract.expiry == date(2017, 1, 26)
        assert contract.strike == 2650.0

    def test_expiry_beyond_grace_still_rejected(self, parser):
        # 45 days past expiry is no longer a stale quote — reject it.
        with pytest.raises(TickerParseError):
            parser.parse("BANKNIFTY02FEB1720200CE.NFO", trade_date=date(2017, 4, 1))


class TestParseInvalidTickers:
    @pytest.mark.parametrize(
        "ticker",
        [
            "",
            "NIFTY05MAY2622300PE",         # missing .NFO suffix
            "NIFTY05MAY2622300XX.NFO",     # not CE/PE
            "NIFTY26APR26FUT.NFO",         # futures ticker
            "NIFTY05MAY26PE.NFO",          # missing strike
            "05MAY2622300PE.NFO",          # missing symbol
            "NIFTY05XXX2622300PE.NFO",     # invalid month token
            "NIFTY32MAY2622300PE.NFO",     # day out of range
            "NIFTY30FEB2622300PE.NFO",     # not a real calendar date
        ],
    )
    def test_raises_ticker_parse_error(self, parser, ticker):
        with pytest.raises(TickerParseError):
            parser.parse(ticker)


class TestContractIdentity:
    def test_equality_ignores_raw_ticker(self):
        a = OptionContract("NIFTY", date(2026, 5, 5), 22300.0, OptionType.PUT, "raw-a")
        b = OptionContract("NIFTY", date(2026, 5, 5), 22300.0, OptionType.PUT, "raw-b")
        assert a == b
        assert hash(a) == hash(b)

    def test_inequality_on_any_identity_field(self):
        base = OptionContract("NIFTY", date(2026, 5, 5), 22300.0, OptionType.PUT)
        assert base != OptionContract("NIFTYNXT50", date(2026, 5, 5), 22300.0, OptionType.PUT)
        assert base != OptionContract("NIFTY", date(2026, 5, 12), 22300.0, OptionType.PUT)
        assert base != OptionContract("NIFTY", date(2026, 5, 5), 22400.0, OptionType.PUT)
        assert base != OptionContract("NIFTY", date(2026, 5, 5), 22300.0, OptionType.CALL)
