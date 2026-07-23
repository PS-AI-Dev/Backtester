"""Backtest orchestration: the engine loop tying everything together.

The engine steps through the underlying's 1-minute bars in the run window,
calls the strategy once per bar, executes its orders (rejections — unpriced
contracts, insufficient buying power, unmatched closes, missing reference
data — are recorded, never fatal), settles expiring legs after the last bar
of each expiry day, and records an equity curve (cash + open positions
marked at forward-filled prices) per bar.

Only option ticks inside the run window are loaded: a contract whose last
trade was before ``start`` cannot be priced or filled until it trades again.
"""

from dataclasses import dataclass
from datetime import datetime

import pandas as pd

from backtester.data.prices import ForwardFillPriceResolver, ForwardFillSeries, PriceSource
from backtester.data.repository import DataRepository
from backtester.engine.execution import ExecutionModel, UnpricedContractError
from backtester.engine.margin import MarginModel
from backtester.engine.portfolio import (
    InsufficientBuyingPowerError,
    NoMatchingPositionError,
    Portfolio,
)
from backtester.engine.settlement import ExpirationSettler
from backtester.reference.lot_size import LotSizeTable
from backtester.strategy.base import MarketView, Strategy
from backtester.strategy.orders import Action, ComboOrder, Direction


@dataclass(frozen=True)
class RejectedOrder:
    ts: datetime
    order: ComboOrder
    reason: str


@dataclass(frozen=True)
class BacktestResult:
    initial_cash: float
    portfolio: Portfolio
    equity_curve: pd.Series  # equity indexed by bar timestamp
    rejections: tuple[RejectedOrder, ...]

    @property
    def final_equity(self) -> float:
        return float(self.equity_curve.iloc[-1])


class _EngineMarketView(MarketView):
    """MarketView backed by the run window's loaded data."""

    def __init__(self, spots: dict[str, ForwardFillSeries], prices: PriceSource) -> None:
        self._spots = spots
        self._prices = prices
        self._ts: datetime | None = None

    def advance(self, ts: datetime) -> None:
        self._ts = ts

    @property
    def ts(self) -> datetime:
        return self._ts

    def spot(self, symbol: str) -> float:
        series = self._spots.get(symbol)
        if series is None:
            raise KeyError(f"no underlying data loaded for {symbol!r}")
        price = series.price_at(self._ts)
        if price is None:
            raise KeyError(f"no {symbol!r} bar at or before {self._ts}")
        return price

    def option_price(self, contract):
        try:
            return self._prices.price_at(contract, self._ts)
        except KeyError:  # never trades in the run window: simply unpriced
            return None


class BacktestEngine:
    def __init__(
        self,
        repository: DataRepository,
        margin_model: MarginModel,
        lot_sizes: LotSizeTable,
        cost_rate: float,
    ) -> None:
        self._repository = repository
        self._margin_model = margin_model
        self._lot_sizes = lot_sizes
        self._cost_rate = cost_rate

    def run(
        self,
        strategy: Strategy,
        symbol: str,
        start: datetime,
        end: datetime,
        initial_cash: float,
    ) -> BacktestResult:
        bars = self._repository.underlying_bars(symbol, start, end)
        if bars.empty:
            raise ValueError(f"no underlying bars for {symbol!r} between {start} and {end}")
        ticks = self._repository.option_ticks(symbol, start, end)
        resolver = ForwardFillPriceResolver.from_frame(ticks)
        view = _EngineMarketView(
            {symbol: ForwardFillSeries(list(zip(bars["ts"], bars["close"])))}, resolver
        )
        portfolio = Portfolio(initial_cash, self._margin_model)
        execution = ExecutionModel(resolver, self._lot_sizes, self._cost_rate)
        settler = ExpirationSettler(self._repository)

        timestamps = list(bars["ts"])
        last_bar_of_day = {ts.date(): ts for ts in timestamps}  # ascending, so max wins
        rejections: list[RejectedOrder] = []
        equity_values: list[float] = []
        for ts in timestamps:
            view.advance(ts)
            for order in strategy.on_bar(view):
                try:
                    fill = execution.fill(order, ts)
                    if order.action is Action.OPEN:
                        portfolio.open_combo(fill)
                    else:
                        portfolio.close_combo(fill)
                except (
                    UnpricedContractError,
                    InsufficientBuyingPowerError,
                    NoMatchingPositionError,
                    LookupError,  # unknown contract / missing lot size
                ) as exc:
                    rejections.append(RejectedOrder(ts, order, str(exc)))
            if ts == last_bar_of_day[ts.date()] and self._has_legs_expiring(portfolio, ts):
                settler.settle(portfolio, ts.date())
            equity_values.append(self._equity(portfolio, resolver, ts))
        return BacktestResult(
            initial_cash=initial_cash,
            portfolio=portfolio,
            equity_curve=pd.Series(equity_values, index=pd.DatetimeIndex(timestamps)),
            rejections=tuple(rejections),
        )

    @staticmethod
    def _has_legs_expiring(portfolio: Portfolio, ts: datetime) -> bool:
        # <= not ==: an approximated expiry can land on a non-trading day, in
        # which case the leg settles at the close of the next traded day.
        return any(
            leg.contract.expiry <= ts.date()
            for position in portfolio.open_positions
            for leg in position.legs
        )

    @staticmethod
    def _equity(portfolio: Portfolio, prices: PriceSource, ts: datetime) -> float:
        equity = portfolio.cash
        for position in portfolio.open_positions:
            for leg in position.legs:
                price = prices.price_at(leg.contract, ts)
                if price is None:  # cannot happen after a fill; guards residuals
                    price = leg.price
                sign = 1.0 if leg.direction is Direction.LONG else -1.0
                equity += sign * price * leg.lot_size * leg.quantity
        return equity
