"""Expiration settlement (SPEC §8).

European, cash-settled: at expiry every open leg either expires worthless
(OTM, including exactly at the strike) or settles at intrinsic value × lot ×
quantity — long legs receive intrinsic, short legs pay it. No early exercise,
no physical delivery.

Settlement price: NSE settles index derivatives on a last-half-hour average
of the underlying, approximated here as the unweighted mean of the 1-minute
closes from 15:01 to 15:30 on expiry day. If no bars fall in that window the
day's last close at or before 15:30 is used. The post-session 15:31 print is
deliberately excluded.
"""

from datetime import date, datetime, time, timedelta

from backtester.contracts.contract import OptionType
from backtester.data.repository import DataRepository
from backtester.engine.execution import FilledLeg
from backtester.engine.portfolio import ClosedTrade, ComboPosition, Portfolio
from backtester.strategy.orders import Direction

_WINDOW_START = time(15, 1)
_SESSION_CLOSE = time(15, 30)


class SettlementDataError(Exception):
    """No usable underlying data to derive a settlement price."""


class ExpirationSettler:
    def __init__(self, repository: DataRepository) -> None:
        self._repository = repository

    def settlement_price(self, symbol: str, expiry: date) -> float:
        # The week-long lookback covers monthly-format contracts whose
        # last-Thursday approximated expiry lands on a market holiday: the
        # nearest earlier trading day with data settles instead.
        bars = self._repository.underlying_bars(
            symbol,
            datetime.combine(expiry - timedelta(days=7), time.min),
            datetime.combine(expiry, time.max),
        )
        if bars.empty:
            raise SettlementDataError(
                f"no underlying bars for {symbol!r} in the week ending {expiry}"
            )
        last_day = bars["ts"].dt.date.max()
        bars = bars[bars["ts"].dt.date == last_day]
        times = bars["ts"].dt.time
        window = bars[(times >= _WINDOW_START) & (times <= _SESSION_CLOSE)]
        if not window.empty:
            return float(window["close"].mean())
        session = bars[times <= _SESSION_CLOSE]
        if session.empty:
            raise SettlementDataError(
                f"no in-session underlying bars for {symbol!r} on {expiry}"
            )
        return float(session.iloc[-1]["close"])

    def settle(self, portfolio: Portfolio, on: date) -> list["ClosedTrade | ComboPosition"]:
        """Settles every open position with legs expiring on or before ``on``
        (overdue legs arise when an approximated expiry lands on a
        non-trading day); returns the resulting closed trades and residual
        positions. Each leg settles at its own expiry's settlement price."""
        settled_at = datetime.combine(on, _SESSION_CLOSE)
        prices: dict[tuple[str, date], float] = {}
        outcomes: list[ClosedTrade | ComboPosition] = []
        for position in portfolio.open_positions:
            expiring = [leg for leg in position.legs if leg.contract.expiry <= on]
            if not expiring:
                continue
            cash_flow = 0.0
            for leg in expiring:
                key = (leg.contract.underlying, leg.contract.expiry)
                if key not in prices:
                    prices[key] = self.settlement_price(*key)
                cash_flow += self._leg_settlement(leg, prices[key])
            residual = tuple(leg for leg in position.legs if leg.contract.expiry > on)
            outcomes.append(portfolio.settle_combo(position, cash_flow, settled_at, residual))
        return outcomes

    @staticmethod
    def _leg_settlement(leg: FilledLeg, settlement_price: float) -> float:
        if leg.contract.option_type is OptionType.CALL:
            intrinsic = max(0.0, settlement_price - leg.contract.strike)
        else:
            intrinsic = max(0.0, leg.contract.strike - settlement_price)
        sign = 1.0 if leg.direction is Direction.LONG else -1.0
        return sign * intrinsic * leg.lot_size * leg.quantity
