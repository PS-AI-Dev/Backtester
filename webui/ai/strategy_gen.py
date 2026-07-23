"""Natural language -> runnable strategy file.

The prompt embeds the real strategy-facing sources (``MarketView``, orders,
contract identity, the runner's chunk contract) so the model codes against
the actual API, plus one worked example. The reply is schema-constrained to
``{filename, logic, code}``; the code is then validated through the same
``load_strategy_module`` the UI uses, so an invalid module is reported, never
silently saved.
"""

import inspect
import json
import tempfile
from pathlib import Path

import webui.strategy_contract as strategy_contract
from backtester.contracts import contract as contract_mod
from backtester.strategy import base as base_mod
from backtester.strategy import orders as orders_mod
from webui.ai.client import AIClient
from webui.strategy_contract import load_strategy_module, safe_strategy_path

RESPONSE_SCHEMA = {
    "type": "object",
    "properties": {
        "filename": {
            "type": "string",
            "description": "snake_case module filename ending in .py, e.g. weekly_iron_condor.py",
        },
        "logic": {
            "type": "array",
            "items": {"type": "string"},
            "description": "The strategy's behaviour as short plain-English bullet points "
            "(entry, legs, sizing, exit, edge cases) a non-programmer can verify.",
        },
        "code": {"type": "string", "description": "The complete Python module source."},
    },
    "required": ["filename", "logic", "code"],
    "additionalProperties": False,
}

_EXAMPLE = '''
"""Monthly short ATM straddle — worked example.

Logic:
- Sell 1 ATM call and 1 ATM put on the month's final expiry.
- Enter at the first priced opportunity at/after 09:20 on the month's first trading day.
- Hold to expiration; the engine settles the position.
"""

from datetime import time
from typing import Sequence

from backtester.contracts.contract import OptionContract, OptionType
from backtester.strategy.base import MarketView, Strategy
from backtester.strategy.orders import Action, ComboOrder, Direction, LegOrder

NAME = "Monthly short ATM straddle"
DESCRIPTION = "Sell 1 ATM call + put on the month's final expiry; hold to expiration."
PARAMS = [
    {"name": "quantity", "label": "Lots per leg", "type": "int", "default": 1},
    {"name": "strike_step", "label": "Strike interval", "type": "int", "default": 50},
]


class MonthlyShortStraddle(Strategy):
    def __init__(self, month, quantity: int, strike_step: int) -> None:
        self._month = month
        self._quantity = quantity
        self._step = strike_step
        self._entered = False

    def on_bar(self, market: MarketView) -> Sequence[ComboOrder]:
        ts = market.ts
        if (
            self._entered
            or (ts.year, ts.month) != (self._month.year, self._month.month)
            or ts.time() < time(9, 20)
            or ts.date() >= self._month.expiry
        ):
            return []
        atm = round(market.spot(self._month.symbol) / self._step) * self._step
        for offset in (0, self._step, -self._step, 2 * self._step, -2 * self._step):
            strike = float(atm + offset)
            call = OptionContract(self._month.symbol, self._month.expiry, strike, OptionType.CALL)
            put = OptionContract(self._month.symbol, self._month.expiry, strike, OptionType.PUT)
            if market.option_price(call) is not None and market.option_price(put) is not None:
                self._entered = True
                return [
                    ComboOrder(
                        Action.OPEN,
                        [
                            LegOrder(call, Direction.SHORT, self._quantity),
                            LegOrder(put, Direction.SHORT, self._quantity),
                        ],
                    )
                ]
        return []  # ATM neighbourhood not priced yet; retry next bar


def create(params: dict, month) -> Strategy:
    return MonthlyShortStraddle(
        month, quantity=int(params["quantity"]), strike_step=int(params["strike_step"])
    )
'''


def build_system_prompt() -> str:
    return "\n".join(
        [
            "You write strategy modules for a NIFTY index-options backtester.",
            "The user describes a strategy in plain English; you return a complete,",
            "runnable Python module that satisfies the contract below, plus the",
            "strategy's logic as plain-English bullet points the user will approve",
            "without reading the code — the bullets must state everything the code",
            "does, including defaults you chose and edge-case behaviour.",
            "",
            "## The contract a strategy file must satisfy",
            inspect.getdoc(strategy_contract) or "",
            "",
            "## MonthContext (what `create` receives)",
            inspect.getsource(strategy_contract.MonthContext),
            "",
            "## The strategy-facing API (code against exactly this)",
            "```python",
            inspect.getsource(base_mod),
            "```",
            "```python",
            inspect.getsource(orders_mod),
            "```",
            "```python",
            inspect.getsource(contract_mod),
            "```",
            "",
            "## Worked example (a validated strategy file)",
            "```python",
            _EXAMPLE,
            "```",
            "",
            "## Hard rules",
            "- Import only from the Python standard library and the `backtester` package.",
            "- No file, network, or database access; no randomness.",
            "- The module must be flat again by its month's end: either emit CLOSE",
            "  orders before expiry or hold to expiry (the engine settles at expiry).",
            "  A position surviving the chunk fails the run.",
            "- `on_bar` may be called with timestamps outside the strategy's month",
            "  (the window extends into the next month for settlement) — guard entries",
            "  to the month, as the example does.",
            "- `market.option_price(...)` returns None for contracts that have not",
            "  traded yet — never assume a price exists; retry on later bars.",
            "- Strikes are floats on a fixed step (NIFTY: 50); quantities are whole",
            "  positive lot counts.",
            "- Expose every tunable the user mentioned in PARAMS (types int|float|str)",
            "  with sensible defaults; do not invent unrelated options.",
            "- Put the logic bullet points in the module docstring under 'Logic:'.",
            "- filename must match ^[A-Za-z0-9_-]+\\.py$.",
            "- If the description asks for something this API cannot express (e.g.",
            "  intraday stop-loss on portfolio Greeks, multi-symbol hedges), implement",
            "  the closest faithful approximation and say so explicitly in the bullets.",
        ]
    )


def generate_strategy(client: AIClient, description: str) -> dict:
    """{filename, logic, code, valid, error?} — never raises on bad model output."""
    reply = client.complete(
        system=build_system_prompt(),
        prompt=f"Strategy description:\n\n{description}",
        json_schema=RESPONSE_SCHEMA,
    )
    payload = json.loads(reply)
    result = {
        "filename": payload["filename"],
        "logic": payload["logic"],
        "code": payload["code"],
        "valid": False,
    }
    try:
        with tempfile.TemporaryDirectory() as tmp:
            path = safe_strategy_path(Path(tmp), payload["filename"])
            path.write_text(payload["code"], encoding="utf-8")
            load_strategy_module(path)
        result["valid"] = True
    except Exception as exc:  # noqa: BLE001 — surfaced to the UI, not fatal
        result["error"] = f"{type(exc).__name__}: {exc}"
    return result
