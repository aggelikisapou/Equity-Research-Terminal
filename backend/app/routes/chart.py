import numpy as np
from fastapi import APIRouter, HTTPException, Query

from app.models.schemas import ChartPoint, ChartResponse
from app.services.market_data import INTRADAY_TIMEFRAMES, TIMEFRAMES, fetch_info, load_chart_frame

router = APIRouter(prefix="/api/chart", tags=["chart"])


def _opt(v) -> float | None:
    """NaN/None-safe float conversion - rolling-window indicators are NaN before they warm up,
    and JSON has no NaN literal, so these become `null` instead of crashing the response."""
    if v is None:
        return None
    f = float(v)
    return f if np.isfinite(f) else None


@router.get("/{ticker}", response_model=ChartResponse)
def get_chart(ticker: str, timeframe: str = Query("1Y", pattern="^(1D|1W|1M|3M|6M|1Y|5Y|Max)$")):
    ticker = ticker.strip().upper()
    if timeframe not in TIMEFRAMES:
        raise HTTPException(status_code=400, detail=f"Unknown timeframe '{timeframe}'.")

    info = fetch_info(ticker)
    if not info:
        raise HTTPException(status_code=404, detail=f"Could not find data for '{ticker}'.")

    df = load_chart_frame(ticker, timeframe)
    is_intraday = timeframe in INTRADAY_TIMEFRAMES
    if df.empty:
        return ChartResponse(ticker=ticker, timeframe=timeframe, periodChange=0, periodChangePct=0,
                             points=[], isIntraday=is_intraday,
                             infoAsOf=int(fetch_info.cached_at(ticker) or 0) or None)

    current_price = _opt(info.get("currentPrice")) or _opt(info.get("regularMarketPrice")) or float(df["Close"].iloc[-1])
    ref_price = float(df["Close"].iloc[0]) if timeframe != "1D" else (_opt(info.get("previousClose")) or current_price)
    period_change = current_price - ref_price
    period_change_pct = (period_change / ref_price * 100) if ref_price else 0.0

    # Intraday bars (5m/30m) are tz-aware (exchange-local) and get converted to a true UTC instant.
    # Daily/weekly/monthly bars come back tz-naive from yfinance - they're a TRADING-DAY LABEL, not
    # a real moment in time - so localizing them to UTC is a labeling convention, not a real instant.
    # `isIntraday` on the response discloses which case the caller is getting.
    idx_utc = df.index.tz_convert("UTC") if df.index.tz is not None else df.index.tz_localize("UTC")
    points = [
        ChartPoint(
            time=int(ts.timestamp()),
            open=float(row.Open), high=float(row.High), low=float(row.Low), close=float(row.Close),
            volume=float(row.Volume),
            sma20=_opt(row.SMA20), sma50=_opt(row.SMA50), sma200=_opt(row.SMA200), ema20=_opt(row.EMA20),
            bbUpper=_opt(row.BB_Up), bbLower=_opt(row.BB_Low),
            rsi=_opt(row.RSI), macd=_opt(row.MACD), macdSignal=_opt(row.MACD_Sig), macdHist=_opt(row.MACD_Hist),
            atr=_opt(row.ATR), vwap=_opt(row.VWAP),
        )
        for ts, row in zip(idx_utc, df.itertuples(index=False))
    ]
    return ChartResponse(
        ticker=ticker, timeframe=timeframe, periodChange=period_change, periodChangePct=period_change_pct,
        points=points, isIntraday=is_intraday,
        vwapSuppressedForSplit=bool(df.attrs.get("vwap_suppressed_for_split", False)),
        infoAsOf=int(fetch_info.cached_at(ticker) or 0) or None,
        chartAsOf=int(load_chart_frame.cached_at(ticker, timeframe) or 0) or None,
    )
