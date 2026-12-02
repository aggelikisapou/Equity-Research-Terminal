import numpy as np
from fastapi import APIRouter, HTTPException, Query

from app.core.config import settings
from app.models.schemas import HistogramBin, MonteCarloResult
from app.services.market_data import fetch_daily_closes, fetch_info
from app.services.valuation import dcf_inputs, run_dcf_monte_carlo, run_price_paths_gbm

router = APIRouter(prefix="/api/montecarlo", tags=["montecarlo"])
DRIFT_MODES = ("risk_neutral", "historical")


def _num(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


@router.get("/{ticker}", response_model=MonteCarloResult)
def get_monte_carlo(ticker: str,
                    wacc_pct: float = Query(8.5, ge=4.0, le=16.0),
                    term_g_pct: float = Query(2.5, ge=0.5, le=5.0),
                    margin_pct: float = Query(15.0, ge=1.0, le=60.0),
                    include_paths: bool = Query(True, description="Also run the GBM price-path simulation"),
                    drift_mode: str = Query("risk_neutral", description="risk_neutral (default, no directional "
                                            "view) or historical (trailing-mean momentum extrapolation - NOT a "
                                            "forecast; see run_price_paths_gbm docstring)")):
    if drift_mode not in DRIFT_MODES:
        raise HTTPException(status_code=400, detail=f"drift_mode must be one of {DRIFT_MODES}.")
    ticker = ticker.strip().upper()
    info = fetch_info(ticker)
    if not info:
        raise HTTPException(status_code=404, detail=f"Could not find data for '{ticker}'.")

    current_price = _num(info.get("currentPrice")) or _num(info.get("regularMarketPrice")) or 0.0
    base_cf_per_share, base_margin, growth, _ = dcf_inputs(ticker, info, current_price)

    values, w_dist, g_dist, m_dist = run_dcf_monte_carlo(
        base_cf_per_share, growth, base_margin, wacc_pct / 100, term_g_pct / 100, margin_pct / 100)
    p10, p50, p90 = (float(x) for x in np.percentile(values, [10, 50, 90]))

    sensitivities = {
        "WACC": float(np.corrcoef(w_dist, values)[0, 1]),
        "Revenue Growth": float(np.corrcoef(g_dist, values)[0, 1]),
        "Operating Margin": float(np.corrcoef(m_dist, values)[0, 1]),
    }

    counts, edges = np.histogram(values, bins=40)
    midpoints = (edges[:-1] + edges[1:]) / 2
    value_histogram = [HistogramBin(x=float(x), count=int(c)) for x, c in zip(midpoints, counts)]

    path_percentiles, sample_paths, drift_annual_pct = None, None, None
    if include_paths and current_price > 0:
        # IMPORTANT: always 1Y DAILY returns here, regardless of which chart timeframe the user is
        # viewing - this is the fix for the original script's GBM-volatility-scale bug.
        closes_1y = fetch_daily_closes(ticker, years=1)
        daily_returns = closes_1y.pct_change().dropna()
        if len(daily_returns) >= 20:
            sigma = float(daily_returns.std())
            if drift_mode == "historical":
                mu = float(daily_returns.mean())
            else:
                mu = settings.RISK_FREE_RATE_ANNUAL / 252   # risk-neutral: no directional view baked in
            drift_annual_pct = round(mu * 252 * 100, 2)

            paths = run_price_paths_gbm(mu, sigma, current_price)
            pcts = np.percentile(paths, [5, 25, 50, 75, 95], axis=1)
            path_percentiles = {f"p{p}": pcts[i].tolist() for i, p in enumerate([5, 25, 50, 75, 95])}
            sample_paths = paths[:, :60].T.tolist()

    return MonteCarloResult(p10=p10, p50=p50, p90=p90, sensitivities=sensitivities,
                            valueHistogram=value_histogram,
                            pathPercentiles=path_percentiles, samplePaths=sample_paths,
                            driftMode=drift_mode, driftAnnualPct=drift_annual_pct)
