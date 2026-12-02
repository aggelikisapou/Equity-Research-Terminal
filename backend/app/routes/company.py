from fastapi import APIRouter, HTTPException

from app.models.schemas import CompanyOverview
from app.services.market_data import (
    annualized_volatility_pct, dividend_yield_pct, fetch_info, load_chart_frame,
)

router = APIRouter(prefix="/api/company", tags=["company"])


def _num(x):
    try:
        v = float(x)
        return v
    except (TypeError, ValueError):
        return None


@router.get("/{ticker}", response_model=CompanyOverview)
def get_company_overview(ticker: str):
    ticker = ticker.strip().upper()
    info = fetch_info(ticker)
    if not info:
        raise HTTPException(status_code=404, detail=f"Could not find data for '{ticker}'.")

    current_price = _num(info.get("currentPrice")) or _num(info.get("regularMarketPrice")) or 0.0

    hist_1y = load_chart_frame(ticker, "1Y")
    daily_returns = hist_1y["Close"].pct_change().dropna() if not hist_1y.empty else None

    return CompanyOverview(
        ticker=ticker,
        name=info.get("shortName") or info.get("longName") or ticker,
        currency=info.get("currency") or "USD",
        currentPrice=current_price,
        previousClose=_num(info.get("previousClose")) or current_price,
        week52Low=_num(info.get("fiftyTwoWeekLow")),
        week52High=_num(info.get("fiftyTwoWeekHigh")),
        marketCap=_num(info.get("marketCap")),
        trailingEps=_num(info.get("trailingEps")),
        dividendYieldPct=dividend_yield_pct(info, current_price),
        beta=_num(info.get("beta")),
        volatilityAnnPct=annualized_volatility_pct(daily_returns),
        sector=info.get("sector"),
        infoAsOf=int(fetch_info.cached_at(ticker) or 0) or None,
        chartAsOf=int(load_chart_frame.cached_at(ticker, "1Y") or 0) or None,
    )
