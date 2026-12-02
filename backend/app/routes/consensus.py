from fastapi import APIRouter, HTTPException

from app.models.schemas import ConsensusData, EarningsSurprise, PriceTargetRange, RevisionMomentum
from app.services.consensus import fetch_consensus
from app.services.market_data import fetch_info

router = APIRouter(prefix="/api/consensus", tags=["consensus"])


def _num(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


@router.get("/{ticker}", response_model=ConsensusData)
def get_consensus(ticker: str):
    ticker = ticker.strip().upper()
    info = fetch_info(ticker)
    if not info:
        raise HTTPException(status_code=404, detail=f"Could not find data for '{ticker}'.")

    current_price = _num(info.get("currentPrice")) or _num(info.get("regularMarketPrice")) or 0.0
    result = fetch_consensus(ticker, current_price, _num(info.get("trailingEps")))

    return ConsensusData(
        ticker=ticker,
        forwardEps=result["forward_eps"],
        forwardRevenue=result["forward_revenue"],
        priceTarget=PriceTargetRange(**result["price_target"]),
        revisionMomentum=RevisionMomentum(**result["revision_momentum"]),
        earningsSurprises=[EarningsSurprise(**s) for s in result["surprises"]],
        isMockData=result["is_mock"],
    )
