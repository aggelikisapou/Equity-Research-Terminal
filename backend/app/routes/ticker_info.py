from fastapi import APIRouter, HTTPException

from app.models.schemas import TickerInfo
from app.services.market_data import dividend_yield_pct, fetch_info

router = APIRouter(prefix="/api/ticker-info", tags=["ticker-info"])


def _num(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


@router.get("/{ticker}", response_model=TickerInfo)
def get_ticker_info(ticker: str):
    ticker = ticker.strip().upper()
    info = fetch_info(ticker)
    if not info:
        raise HTTPException(status_code=404, detail=f"Could not find data for '{ticker}'.")

    current_price = _num(info.get("currentPrice")) or _num(info.get("regularMarketPrice")) or 0.0
    div_yield = dividend_yield_pct(info, current_price)

    return TickerInfo(
        ticker=ticker,
        name=info.get("shortName") or info.get("longName") or ticker,
        sector=info.get("sector"),
        currency=info.get("currency") or "USD",
        marketCap=_num(info.get("marketCap")),
        dividendYieldPct=div_yield,
        hasDividend=bool(div_yield and div_yield > 0),
    )
