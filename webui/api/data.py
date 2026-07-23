"""Data-browser endpoints: coverage grid, day drill-down, contract series."""

from datetime import date

from fastapi import APIRouter, HTTPException, Request

from webui.storequeries import TF_MINUTES, StoreQueries

router = APIRouter(tags=["data"])


def _queries(request: Request) -> StoreQueries:
    return StoreQueries(request.app.state.settings.store)


@router.get("/data/coverage")
def coverage(request: Request) -> list[dict]:
    return _queries(request).coverage()


@router.get("/data/days")
def month_days(request: Request, symbol: str, year: int, month: int) -> list[dict]:
    return _queries(request).month_days(symbol, year, month)


@router.get("/data/bars")
def bars(request: Request, symbol: str, start: date, end: date, tf: str = "1m") -> list[dict]:
    if tf not in TF_MINUTES:
        raise HTTPException(400, f"tf must be one of {sorted(TF_MINUTES)}")
    return _queries(request).bars(symbol, start, end, tf)


@router.get("/data/day")
def day(request: Request, symbol: str, on: date) -> dict:
    return _queries(request).day(symbol, on)


@router.get("/data/series")
def series(
    request: Request, symbol: str, on: date, expiry: date, strike: float, option_type: str
) -> list[dict]:
    return _queries(request).contract_series(symbol, on, expiry, strike, option_type)
