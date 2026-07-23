"""Exercises the whole slice against the synthetic fixture files.

The fixtures mirror the two real feed formats (SPEC §3.1/§3.2), including the
quirks found in the real samples: a NIFTYNXT50 ticker, a long-dated expiry,
reverse-chronological underlying rows, and the post-session 15:31 bar.
"""

import csv
from datetime import date, datetime
from pathlib import Path

import pytest

from backtester.contracts.contract import OptionType
from backtester.contracts.ticker_parser import TickerParser
from backtester.data.prices import ForwardFillPriceResolver
from backtester.data.timestamps import TimestampNormalizer

FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture
def option_rows() -> list[dict]:
    with open(FIXTURES / "options_sample.csv", newline="") as f:
        return list(csv.DictReader(f))


@pytest.fixture
def underlying_rows() -> list[list[str]]:
    with open(FIXTURES / "underlying_sample.txt", newline="") as f:
        return list(csv.reader(f))


def test_every_fixture_ticker_and_timestamp_parses(option_rows):
    parser = TickerParser()
    normalizer = TimestampNormalizer()
    contracts = [parser.parse(row["Ticker"]) for row in option_rows]
    timestamps = [normalizer.parse_option(row["Date"], row["Time"]) for row in option_rows]
    assert len(contracts) == 8
    assert {c.underlying for c in contracts} == {"NIFTY", "NIFTYNXT50"}
    assert max(c.expiry for c in contracts) == date(2029, 12, 24)
    assert all(t.date() == date(2026, 4, 1) for t in timestamps)


def test_every_underlying_row_parses_including_1531_bar(underlying_rows):
    normalizer = TimestampNormalizer()
    timestamps = [normalizer.parse_underlying(row[1], row[2]) for row in underlying_rows]
    assert len(timestamps) == 8
    assert datetime(2026, 4, 2, 15, 31) in timestamps
    # Raw file is reverse-chronological; parsing preserves values regardless.
    assert sorted(timestamps)[0] == datetime(2026, 4, 1, 9, 15)


def test_forward_fill_from_fixture_rows(option_rows):
    parser = TickerParser()
    normalizer = TimestampNormalizer()
    observations: dict = {}
    for row in option_rows:
        contract = parser.parse(row["Ticker"])
        ts = normalizer.parse_option(row["Date"], row["Time"])
        observations.setdefault(contract, []).append((ts, float(row["Close"])))
    resolver = ForwardFillPriceResolver(observations)

    ce_22500 = parser.parse("NIFTY07APR2622500CE.NFO")
    assert ce_22500.option_type is OptionType.CALL
    # Before first trade -> unknown; between trades -> last close carried forward.
    assert resolver.price_at(ce_22500, datetime(2026, 4, 1, 9, 14)) is None
    assert resolver.price_at(ce_22500, datetime(2026, 4, 1, 9, 17)) == 181.2
    assert resolver.price_at(ce_22500, datetime(2026, 4, 1, 12, 0)) == 177.0
    assert resolver.price_at(ce_22500, datetime(2026, 4, 1, 15, 30)) == 150.5
