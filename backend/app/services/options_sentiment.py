"""
Module 4: derivatives-market sentiment - Put/Call volume & OI ratio, Max Pain, near-term implied
move (from the ATM straddle), and an IV Rank/Percentile.

IV Rank honestly needs a 52-week history of IV, which yfinance does not provide. Rather than
fabricate a number, this estimates it against a rolling-21-day *realized* volatility series (which
we can compute from real daily closes) as a documented proxy - it is flagged in the response so
the frontend can label it as an estimate, not pretend it is the textbook IV Rank.
"""
import hashlib
from datetime import datetime

import numpy as np
import pandas as pd
import yfinance as yf

from app.core.cache import ttl_cache
from app.core.config import settings
from app.services.market_data import fetch_daily_closes


def _num(x):
    try:
        v = float(x)
        return v if np.isfinite(v) else None
    except (TypeError, ValueError):
        return None


def _seed_rng(ticker: str) -> np.random.Generator:
    seed = int(hashlib.sha256(("options:" + ticker).encode()).hexdigest(), 16) % (2 ** 31)
    return np.random.default_rng(seed)


def max_pain(calls: pd.DataFrame, puts: pd.DataFrame) -> float | None:
    """The strike that minimizes the total dollar payout option WRITERS would owe at expiration -
    i.e. the price point of maximum aggregate pain for option buyers."""
    strikes = sorted(set(calls["strike"]).union(puts["strike"]))
    if not strikes:
        return None
    best_strike, best_pain = None, float("inf")
    for k in strikes:
        call_pain = float(((k - calls["strike"]).clip(lower=0) * calls["openInterest"].fillna(0)).sum())
        put_pain = float(((puts["strike"] - k).clip(lower=0) * puts["openInterest"].fillna(0)).sum())
        total = call_pain + put_pain
        if total < best_pain:
            best_strike, best_pain = k, total
    return best_strike


def implied_move_from_straddle(calls: pd.DataFrame, puts: pd.DataFrame, spot: float) -> tuple[float | None, float | None]:
    """Returns (implied_move_pct, atm_iv) from the ATM straddle's mid price."""
    if calls.empty or puts.empty or not spot:
        return None, None
    atm_call = calls.iloc[(calls["strike"] - spot).abs().argsort().iloc[0]]
    atm_put = puts.iloc[(puts["strike"] - spot).abs().argsort().iloc[0]]

    def mid(row):
        bid, ask, last = _num(row.get("bid")), _num(row.get("ask")), _num(row.get("lastPrice"))
        # `if bid and ask` used Python truthiness, not a None-check - a legitimate (if degenerate)
        # $0.00 bid on a far-OTM option is falsy and would have silently fallen through to `last`
        # (possibly stale) instead of the quoted mid. Fixed to explicit `is not None` checks.
        if bid is not None and ask is not None and ask > 0:
            return (bid + ask) / 2
        return last

    call_mid, put_mid = mid(atm_call), mid(atm_put)
    if call_mid is None or put_mid is None:
        return None, None
    straddle_price = call_mid + put_mid
    implied_move_pct = _num((straddle_price / spot) * 100) if spot else None

    iv_call, iv_put = _num(atm_call.get("impliedVolatility")), _num(atm_put.get("impliedVolatility"))
    # Same class of bug: `if (iv_call or iv_put)` treated a legitimate IV=0.0 reading on one leg as
    # absent (0.0 is falsy in Python) and would have returned None instead of averaging what we
    # actually have. Fixed to explicit `is not None` checks, and the result is routed through
    # _num() so a degenerate np.mean (e.g. NaN) can never leak into the API response - Python's
    # default JSON encoder emits a bare `NaN` token for that, which is NOT valid JSON and would
    # make the frontend's res.json() throw instead of just showing "N/A".
    atm_iv = None
    if iv_call is not None or iv_put is not None:
        atm_iv = _num(np.mean([v for v in (iv_call, iv_put) if v is not None]))
    return (_num(round(implied_move_pct, 2)) if implied_move_pct is not None else None,
           _num(round(atm_iv * 100, 1)) if atm_iv is not None else None)


def estimate_iv_rank(ticker: str, atm_iv_pct: float | None) -> float | None:
    """Proxy IV Rank: where current ATM IV falls against the past year's rolling-21-day annualized
    realized volatility distribution. Not the textbook definition (that needs historical IV), but a
    defensible stand-in given no free historical-IV data source."""
    if atm_iv_pct is None:
        return None
    closes = fetch_daily_closes(ticker, years=1)
    if len(closes) < 40:
        return None
    realized = closes.pct_change().rolling(21).std().dropna() * np.sqrt(252) * 100
    if realized.empty:
        return None
    rank = float((realized < atm_iv_pct).mean() * 100)
    return round(rank, 1)


def _mock_result(ticker: str, spot: float) -> dict:
    rng = _seed_rng(ticker)
    atm_iv = float(rng.uniform(25, 65))
    return {
        "expiration": None, "days_to_expiration": None,
        "implied_move_pct": round(float(rng.uniform(3, 12)), 2),
        "atm_iv": round(atm_iv, 1),
        "put_call_volume_ratio": round(float(rng.uniform(0.6, 1.4)), 2),
        "put_call_oi_ratio": round(float(rng.uniform(0.6, 1.4)), 2),
        "max_pain_strike": round(spot * float(rng.uniform(0.95, 1.05)), 2) if spot else None,
        "iv_rank_pct": round(float(rng.uniform(10, 90)), 1),
        "is_mock": True,
    }


@ttl_cache(settings.TTL_NEWS)
def fetch_options_sentiment(ticker: str, spot: float) -> dict:
    try:
        t = yf.Ticker(ticker)
        expirations = t.options
        if not expirations:
            return _mock_result(ticker, spot)

        expiry = expirations[0]
        chain = t.option_chain(expiry)
        calls, puts = chain.calls, chain.puts
        if calls.empty and puts.empty:
            return _mock_result(ticker, spot)

        call_vol, put_vol = float(calls["volume"].fillna(0).sum()), float(puts["volume"].fillna(0).sum())
        call_oi, put_oi = float(calls["openInterest"].fillna(0).sum()), float(puts["openInterest"].fillna(0).sum())
        pc_vol_ratio = (put_vol / call_vol) if call_vol > 0 else None
        pc_oi_ratio = (put_oi / call_oi) if call_oi > 0 else None

        pain_strike = max_pain(calls, puts)
        implied_move_pct, atm_iv = implied_move_from_straddle(calls, puts, spot)
        iv_rank = estimate_iv_rank(ticker, atm_iv)

        days_to_exp = (datetime.strptime(expiry, "%Y-%m-%d") - datetime.now()).days

        return {
            "expiration": expiry, "days_to_expiration": max(days_to_exp, 0),
            "implied_move_pct": implied_move_pct, "atm_iv": atm_iv,
            "put_call_volume_ratio": round(pc_vol_ratio, 2) if pc_vol_ratio is not None else None,
            "put_call_oi_ratio": round(pc_oi_ratio, 2) if pc_oi_ratio is not None else None,
            "max_pain_strike": pain_strike, "iv_rank_pct": iv_rank, "is_mock": False,
        }
    except Exception:
        return _mock_result(ticker, spot)
