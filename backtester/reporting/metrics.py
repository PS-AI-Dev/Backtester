"""Performance metrics over a backtest result."""

from dataclasses import dataclass

from backtester.engine.backtest import BacktestResult


@dataclass(frozen=True)
class MetricsReport:
    initial_cash: float
    final_equity: float
    total_pnl: float
    total_return_pct: float  # e.g. 0.05 = +5%
    max_drawdown: float  # peak-to-trough equity drop, currency
    max_drawdown_pct: float  # drop relative to the peak it fell from
    trade_count: int
    win_count: int
    win_rate: float  # 0.0 when there are no closed trades
    rejection_count: int


class MetricsReporter:
    def compute(self, result: BacktestResult) -> MetricsReport:
        equity = result.equity_curve
        final_equity = float(equity.iloc[-1])
        peak = equity.cummax()
        drawdown = peak - equity
        trades = result.portfolio.closed_trades
        win_count = sum(1 for trade in trades if trade.realized_pnl > 0)
        return MetricsReport(
            initial_cash=result.initial_cash,
            final_equity=final_equity,
            total_pnl=final_equity - result.initial_cash,
            total_return_pct=(final_equity - result.initial_cash) / result.initial_cash,
            max_drawdown=float(drawdown.max()),
            max_drawdown_pct=float((drawdown / peak).max()),
            trade_count=len(trades),
            win_count=win_count,
            win_rate=win_count / len(trades) if trades else 0.0,
            rejection_count=len(result.rejections),
        )
