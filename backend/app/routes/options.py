from fastapi import APIRouter, HTTPException

from app.models.schemas import OptionsSentiment
from app.services.market_data import fetch_info
from app.services.options_sentiment import fetch_options_sentiment

router = APIRouter(prefix="/api/options-sentiment", tags=["options"])


def _num(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


@router.get("/{ticker}", response_model=OptionsSentiment)
def get_options_sentiment(ticker: str):
    ticker = ticker.strip().upper()
    info = fetch_info(ticker)
    if not info:
        raise HTTPException(status_code=404, detail=f"Could not find data for '{ticker}'.")

    spot = _num(info.get("currentPrice")) or _num(info.get("regularMarketPrice")) or 0.0
    result = fetch_options_sentiment(ticker, spot)

    return OptionsSentiment(
        ticker=ticker,
        expiration=result["expiration"],
        daysToExpiration=result["days_to_expiration"],
        impliedMovePct=result["implied_move_pct"],
        atmIv=result["atm_iv"],
        putCallVolumeRatio=result["put_call_volume_ratio"],
        putCallOiRatio=result["put_call_oi_ratio"],
        maxPainStrike=result["max_pain_strike"],
        ivRankPct=result["iv_rank_pct"],
        isMockData=result["is_mock"],
    )
