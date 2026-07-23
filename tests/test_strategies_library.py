"""Strategy files under strategies/: contract conformance (all files) plus
behavioural coverage for the ones added alongside this test (SPEC/CLAUDE.md
testing discipline: nontrivial logic gets its own focused tests)."""

from datetime import date, datetime
from pathlib import Path
from typing import Optional

import pytest

from backtester.contracts.contract import OptionContract, OptionType
from backtester.strategy.base import MarketView, Strategy
from backtester.strategy.orders import Action
from webui.strategy_contract import MonthContext, load_strategy_module

STRATEGIES_DIR = Path(__file__).resolve().parents[1] / "strategies"
MONTH = MonthContext(year=2026, month=4, symbol="NIFTY", expiry=date(2026, 4, 30))


class FakeMarketView(MarketView):
    """Test double: fixed spot and option prices for a single bar."""

    def __init__(self, ts: datetime, spot: float, option_prices: Optional[dict] = None):
        self._ts = ts
        self._spot = spot
        self._option_prices = option_prices or {}

    @property
    def ts(self) -> datetime:
        return self._ts

    def spot(self, symbol: str) -> float:
        return self._spot

    def option_price(self, contract: OptionContract) -> Optional[float]:
        return self._option_prices.get(contract)


def call(strike: float, expiry=MONTH.expiry) -> OptionContract:
    return OptionContract("NIFTY", expiry, strike, OptionType.CALL)


def put(strike: float, expiry=MONTH.expiry) -> OptionContract:
    return OptionContract("NIFTY", expiry, strike, OptionType.PUT)


@pytest.mark.parametrize("path", sorted(STRATEGIES_DIR.glob("*.py")), ids=lambda p: p.name)
def test_every_strategy_file_satisfies_the_contract(path):
    module = load_strategy_module(path)
    assert isinstance(module.NAME, str) and module.NAME
    assert isinstance(module.DESCRIPTION, str) and module.DESCRIPTION
    defaults = {p["name"]: p["default"] for p in module.PARAMS}
    strategy = module.create(defaults, MONTH)
    assert isinstance(strategy, Strategy)


class TestMonthlyShortStrangle:
    @pytest.fixture
    def strategy(self) -> Strategy:
        module = load_strategy_module(STRATEGIES_DIR / "monthly_short_strangle.py")
        return module.create({"quantity": 1, "strike_step": 50, "otm_steps": 4}, MONTH)

    def test_waits_before_entry_time(self, strategy):
        early = FakeMarketView(datetime(2026, 4, 1, 9, 15), spot=24000.0)
        assert list(strategy.on_bar(early)) == []

    def test_waits_while_target_strikes_unpriced(self, strategy):
        unpriced = FakeMarketView(datetime(2026, 4, 1, 9, 20), spot=24000.0)
        assert list(strategy.on_bar(unpriced)) == []

    def test_enters_otm_strikes_once_priced(self, strategy):
        market = FakeMarketView(
            datetime(2026, 4, 1, 9, 20),
            spot=24000.0,
            option_prices={call(24200.0): 40.0, put(23800.0): 38.0},
        )
        orders = list(strategy.on_bar(market))
        assert len(orders) == 1
        combo = orders[0]
        assert combo.action is Action.OPEN
        strikes = {leg.contract.strike for leg in combo.legs}
        assert strikes == {24200.0, 23800.0}

        # already entered — a later bar with the same prices is a no-op
        assert list(strategy.on_bar(market)) == []

    def test_never_enters_on_or_after_expiry(self, strategy):
        on_expiry = FakeMarketView(
            datetime(2026, 4, 30, 9, 20),
            spot=24000.0,
            option_prices={call(24200.0): 40.0, put(23800.0): 38.0},
        )
        assert list(strategy.on_bar(on_expiry)) == []


class TestStraddleWithProfitTarget:
    @pytest.fixture
    def strategy(self) -> Strategy:
        module = load_strategy_module(STRATEGIES_DIR / "straddle_with_profit_target.py")
        return module.create(
            {"quantity": 1, "strike_step": 50, "profit_target_pct": 50, "stop_loss_pct": 200}, MONTH
        )

    def _entered(self, strategy):
        entry = FakeMarketView(
            datetime(2026, 4, 1, 9, 20),
            spot=24000.0,
            option_prices={call(24000.0): 120.0, put(24000.0): 110.0},  # entry premium = 230
        )
        orders = list(strategy.on_bar(entry))
        assert orders[0].action is Action.OPEN
        return strategy

    def test_enters_atm_straddle(self, strategy):
        strategy = self._entered(strategy)
        # re-entry blocked once a position is open
        again = FakeMarketView(datetime(2026, 4, 1, 9, 21), spot=24000.0)
        assert list(strategy.on_bar(again)) == []

    def test_holds_between_target_and_stop(self, strategy):
        strategy = self._entered(strategy)
        holding = FakeMarketView(
            datetime(2026, 4, 5, 12, 0), spot=24000.0, option_prices={call(24000.0): 100.0, put(24000.0): 100.0}
        )
        assert list(strategy.on_bar(holding)) == []

    def test_closes_at_profit_target(self, strategy):
        strategy = self._entered(strategy)
        # combined premium 95 <= 230 * 0.5 = 115 -> profit target hit
        decayed = FakeMarketView(
            datetime(2026, 4, 10, 12, 0), spot=24000.0, option_prices={call(24000.0): 50.0, put(24000.0): 45.0}
        )
        orders = list(strategy.on_bar(decayed))
        assert len(orders) == 1 and orders[0].action is Action.CLOSE

        # exited — stays flat for the rest of the month
        later = FakeMarketView(datetime(2026, 4, 20, 12, 0), spot=24000.0)
        assert list(strategy.on_bar(later)) == []

    def test_closes_at_stop_loss(self, strategy):
        strategy = self._entered(strategy)
        # combined premium 600 >= 230 * 2 = 460 -> stop loss hit
        blown_out = FakeMarketView(
            datetime(2026, 4, 10, 12, 0), spot=24000.0, option_prices={call(24000.0): 300.0, put(24000.0): 300.0}
        )
        orders = list(strategy.on_bar(blown_out))
        assert len(orders) == 1 and orders[0].action is Action.CLOSE


class TestSmaCrossoverDirectional:
    @pytest.fixture
    def strategy(self) -> Strategy:
        module = load_strategy_module(STRATEGIES_DIR / "sma_crossover_directional.py")
        return module.create({"quantity": 1, "strike_step": 50, "fast_period": 2, "slow_period": 5}, MONTH)

    def test_rejects_fast_period_not_shorter_than_slow(self):
        module = load_strategy_module(STRATEGIES_DIR / "sma_crossover_directional.py")
        with pytest.raises(ValueError):
            module.create({"quantity": 1, "strike_step": 50, "fast_period": 5, "slow_period": 5}, MONTH)

    def test_no_signal_before_window_is_full(self, strategy):
        # slow_period=5: the first 4 bars can't compute a slow average yet
        for i, spot in enumerate([100.0, 100.0, 100.0, 100.0]):
            bar = FakeMarketView(datetime(2026, 4, 1, 9, 20 + i), spot=spot)
            assert list(strategy.on_bar(bar)) == []

    def test_bullish_cross_buys_atm_call(self, strategy):
        for i, spot in enumerate([100.0, 100.0, 100.0, 100.0, 100.0]):
            strategy.on_bar(FakeMarketView(datetime(2026, 4, 1, 9, 20 + i), spot=spot))
        # fast(2)=(100+110)/2=105 vs slow(5)=102 -> crosses up
        bar = FakeMarketView(datetime(2026, 4, 1, 9, 25), spot=110.0, option_prices={call(100.0): 5.0})
        orders = list(strategy.on_bar(bar))
        assert len(orders) == 1
        assert orders[0].action is Action.OPEN
        assert orders[0].legs[0].contract.option_type is OptionType.CALL

    def test_bearish_cross_flips_call_to_put(self, strategy):
        for i, spot in enumerate([100.0, 100.0, 100.0, 100.0, 100.0]):
            strategy.on_bar(FakeMarketView(datetime(2026, 4, 1, 9, 20 + i), spot=spot))
        strategy.on_bar(FakeMarketView(datetime(2026, 4, 1, 9, 25), spot=110.0, option_prices={call(100.0): 5.0}))
        # fast(2)=(110+60)/2=85 vs slow(5)=94 -> crosses down
        bar = FakeMarketView(datetime(2026, 4, 1, 9, 26), spot=60.0, option_prices={put(50.0): 4.0})
        orders = list(strategy.on_bar(bar))
        assert len(orders) == 2
        assert orders[0].action is Action.CLOSE and orders[0].legs[0].contract.option_type is OptionType.CALL
        assert orders[1].action is Action.OPEN and orders[1].legs[0].contract.option_type is OptionType.PUT


class TestIntradayTimeBasedStraddle:
    @pytest.fixture
    def strategy(self) -> Strategy:
        module = load_strategy_module(STRATEGIES_DIR / "intraday_time_based_straddle.py")
        return module.create(
            {
                "quantity": 1,
                "strike_step": 50,
                "entry_hour": 9,
                "entry_minute": 20,
                "exit_hour": 15,
                "exit_minute": 15,
            },
            MONTH,
        )

    def test_enters_at_entry_time_and_exits_at_exit_time(self, strategy):
        priced = {call(24000.0): 100.0, put(24000.0): 95.0}
        before = FakeMarketView(datetime(2026, 4, 1, 9, 15), spot=24000.0, option_prices=priced)
        assert list(strategy.on_bar(before)) == []

        entry = FakeMarketView(datetime(2026, 4, 1, 9, 20), spot=24000.0, option_prices=priced)
        orders = list(strategy.on_bar(entry))
        assert len(orders) == 1 and orders[0].action is Action.OPEN

        midday = FakeMarketView(datetime(2026, 4, 1, 12, 0), spot=24000.0)
        assert list(strategy.on_bar(midday)) == []  # holding, not exit time yet

        exit_bar = FakeMarketView(datetime(2026, 4, 1, 15, 15), spot=24000.0)
        orders = list(strategy.on_bar(exit_bar))
        assert len(orders) == 1 and orders[0].action is Action.CLOSE

        # already flat for the rest of the day
        after = FakeMarketView(datetime(2026, 4, 1, 15, 20), spot=24000.0)
        assert list(strategy.on_bar(after)) == []

    def test_skips_a_day_with_no_fill_then_trades_the_next(self, strategy):
        # day 1: never priced before exit time -> no trade at all that day
        unpriced_entry = FakeMarketView(datetime(2026, 4, 1, 9, 20), spot=24000.0)
        assert list(strategy.on_bar(unpriced_entry)) == []
        past_exit = FakeMarketView(datetime(2026, 4, 1, 15, 15), spot=24000.0)
        assert list(strategy.on_bar(past_exit)) == []  # no position was ever opened

        # day 2: priced at entry time -> trades normally
        priced = {call(24050.0): 90.0, put(24050.0): 88.0}
        day2 = FakeMarketView(datetime(2026, 4, 2, 9, 20), spot=24050.0, option_prices=priced)
        orders = list(strategy.on_bar(day2))
        assert len(orders) == 1 and orders[0].action is Action.OPEN
