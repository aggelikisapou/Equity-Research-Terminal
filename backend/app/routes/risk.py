from fastapi import APIRouter, HTTPException, Query

from app.models.schemas import RiskQuality
from app.services.market_data import fetch_daily_closes, fetch_info
from app.services.risk import fetch_fundamentals, risk_metrics

router = APIRouter(prefix="/api/risk", tags=["risk"])


@router.get("/{ticker}", response_model=RiskQuality)
def get_risk_quality(ticker: str, wacc_pct: float = Query(8.5, ge=4.0, le=16.0)):
    ticker = ticker.strip().upper()
    if not fetch_info(ticker):
        raise HTTPException(status_code=404, detail=f"Could not find data for '{ticker}'.")

    f = fetch_fundamentals(ticker)
    rk = risk_metrics(fetch_daily_closes(ticker))

    roic = f["roic"]
    wacc = wacc_pct / 100
    spread_pp = (roic - wacc) * 100 if roic is not None else None

    return RiskQuality(
        currency=f.get("currency", "USD"),
        fcf=f["fcf"],
        fcfYieldPct=round(f["fcf_yield"] * 100, 2) if f["fcf_yield"] is not None else None,
        evToFcf=round(f["ev_fcf"], 2) if f["ev_fcf"] else None,
        roicPct=round(roic * 100, 2) if roic is not None else None,
        roicSpreadPp=round(spread_pp, 2) if spread_pp is not None else None,
        netDebt=f["net_debt"],
        netDebtToEbitda=round(f["nd_ebitda"], 2) if f["nd_ebitda"] is not None else None,
        interestCoverage=round(f["interest_cov"], 2) if f["interest_cov"] is not None else None,
        accrualRatioPct=round(f["accrual"] * 100, 2) if f["accrual"] is not None else None,
        varHist95Pct=round(rk["var_hist"] * 100, 3) if rk else None,
        cvar95Pct=round(rk["cvar"] * 100, 3) if rk else None,
        varParam95Pct=round(rk["var_param"] * 100, 3) if rk else None,
        maxDrawdownPct=round(rk["max_dd"] * 100, 2) if rk else None,
        drawdownPeak=rk["peak"].strftime("%Y-%m-%d") if rk else None,
        drawdownTrough=rk["trough"].strftime("%Y-%m-%d") if rk else None,
        drawdownRecovered=rk.get("recovered") if rk else None,
        dataQualityNotes=f.get("quality_notes", []),
    )
