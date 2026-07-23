from datetime import date, datetime
from typing import Sequence

import pandas as pd
import pytest

from backtester.contracts.contract import OptionContract, OptionType
from backtester.engine.backtest import BacktestResult, RejectedOrder
from backtester.engine.execution import ComboFill, FilledLeg
from backtester.engine.margin import MarginModel
from backtester.engine.portfolio import Portfolio
from backtester.reporting.metrics import MetricsReporter
from backtester.strategy.orders import Action, ComboOrder, Direction, LegOrder

CALL = OptionContract("NIFTY", date(2026, 4, 7), 22500.0, OptionType.CALL)
T = datetime(2026, 4, 6, 10, 0)


class FlatMargin(MarginModel):
    def requirement(self, legs: Sequence[FilledLeg]) -> float:
        return 0.0


def curve(values: list[float]) -> pd.Series:
    index = pd.date_range("2026-04-06 10:00", periods=len(values), freq="min")
    return pd.Series(values, index=index)


def portfolio_with_trades(pnls: list[float]) -> Portfolio:
    portfolio = Portfolio(1_000_000.0, FlatMargin())
    leg = FilledLeg(CALL, Direction.LONG, 1, 100.0, 65)
    for pnl in pnls:
        portfolio.open_combo(ComboFill(T, Action.OPEN, (leg,), -5_000.0, 0.0))
        portfolio.close_combo(ComboFill(T, Action.CLOSE, (leg,), 5_000.0 + pnl, 0.0))
    return portfolio


def result(equity: list[float], pnls: list[float] = (), rejections: int = 0) -> BacktestResult:
    order = ComboOrder(Action.OPEN, [LegOrder(CALL, Direction.LONG, 1)])
    return BacktestResult(
        initial_cash=equity[0],
        portfolio=portfolio_with_trades(list(pnls)),
        equity_curve=curve(equity),
        rejections=tuple(RejectedOrder(T, order, "test") for _ in range(rejections)),
    )


class TestMetricsReporter:
    def test_pnl_and_return(self):
        report = MetricsReporter().compute(result([100_000.0, 110_000.0, 105_000.0]))
        assert report.final_equity == 105_000.0
        assert report.total_pnl == pytest.approx(5_000.0)
        assert report.total_return_pct == pytest.approx(0.05)

    def test_max_drawdown_from_running_peak(self):
        report = MetricsReporter().compute(
            result([100_000.0, 110_000.0, 99_000.0, 105_000.0])
        )
        assert report.max_drawdown == pytest.approx(11_000.0)
        assert report.max_drawdown_pct == pytest.approx(11_000.0 / 110_000.0)

    def test_monotonic_curve_has_zero_drawdown(self):
        report = MetricsReporter().compute(result([100_000.0, 101_000.0, 102_000.0]))
        assert report.max_drawdown == 0.0
        assert report.max_drawdown_pct == 0.0

    def test_trade_stats(self):
        report = MetricsReporter().compute(
            result([100_000.0, 103_000.0], pnls=[2_000.0, 1_000.0, -1_500.0])
        )
        assert report.trade_count == 3
        assert report.win_count == 2
        assert report.win_rate == pytest.approx(2 / 3)

    def test_no_trades_means_zero_win_rate(self):
        report = MetricsReporter().compute(result([100_000.0, 100_000.0]))
        assert report.trade_count == 0
        assert report.win_rate == 0.0

    def test_rejection_count(self):
        report = MetricsReporter().compute(result([100_000.0, 100_000.0], rejections=2))
        assert report.rejection_count == 2
