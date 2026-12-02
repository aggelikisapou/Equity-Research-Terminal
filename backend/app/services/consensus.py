"""
Module 3: forward consensus EPS/revenue, analyst price targets, earnings surprise history, and
estimate-revision momentum. yfinance exposes this data through several different (and
version-dependent) attributes, so every field is fetched defensively and falls back to a
deterministic mock series - seeded by ticker - whenever the real data is missing or too sparse
to be useful, per the brief.
"""
import hashlib

import numpy as np
import pandas as pd
import yfinance as yf

from app.core.cache import ttl_cache
from app.core.config import settings


def _num(x):
    try:
        v = float(x)
        return v if np.isfinite(v) else None
    except (TypeError, ValueError):
        return None


def _seed_rng(ticker: str) -> np.random.Generator:
    seed = int(hashlib.sha256(ticker.encode()).hexdigest(), 16) % (2 ** 31)
    return np.random.default_rng(seed)


def _mock_price_target(current_price: float, rng: np.random.Generator) -> dict:
    mean = current_price * float(rng.uniform(1.03, 1.18))
    spread = current_price * float(rng.uniform(0.08, 0.20))
    return {"low": round(mean - spread, 2), "mean": round(mean, 2),
           "median": round(mean * float(rng.uniform(0.98, 1.02)), 2),
           "high": round(mean + spread, 2), "numAnalysts": int(rng.integers(8, 32))}


def _mock_revisions(rng: np.random.Generator) -> dict:
    up30, down30 = int(rng.integers(0, 10)), int(rng.integers(0, 10))
    up90, down90 = up30 + int(rng.integers(0, 8)), down30 + int(rng.integers(0, 8))
    net30 = (up30 - down30) / max(up30 + down30, 1)
    net90 = (up90 - down90) / max(up90 + down90, 1)
    return {"upRevisions30d": up30, "downRevisions30d": down30, "upRevisions90d": up90,
           "downRevisions90d": down90, "netMomentum30d": round(net30, 2), "netMomentum90d": round(net90, 2)}


def _mock_surprises(rng: np.random.Generator, eps_base: float) -> list[dict]:
    periods = ["Q1", "Q2", "Q3", "Q4"]
    out = []
    for i in range(4):
        estimate = round(eps_base * float(rng.uniform(0.85, 1.05)), 2)
        actual = round(estimate * float(rng.uniform(0.9, 1.15)), 2)
        surprise = ((actual - estimate) / abs(estimate) * 100) if estimate else None
        out.append({"period": f"{periods[i]} (est.)", "actualEps": actual, "estimateEps": estimate,
                   "surprisePct": round(surprise, 1) if surprise is not None else None})
    return out


@ttl_cache(settings.TTL_NEWS)
def fetch_consensus(ticker: str, current_price: float, trailing_eps: float | None) -> dict:
    rng = _seed_rng(ticker)
    eps_base = trailing_eps if trailing_eps and trailing_eps > 0 else max(current_price / 20, 1.0)
    forward_eps, forward_revenue = None, None
    price_target: dict = {}
    surprises: list[dict] = []

    try:
        t = yf.Ticker(ticker)
        info = t.info or {}
        forward_eps = _num(info.get("forwardEps"))
        forward_revenue = _num(info.get("revenueEstimate")) or _num(info.get("totalRevenue"))

        low, high = _num(info.get("targetLowPrice")), _num(info.get("targetHighPrice"))
        mean, median = _num(info.get("targetMeanPrice")), _num(info.get("targetMedianPrice"))
        n_analysts = info.get("numberOfAnalystOpinions")
        if mean or median:
            price_target = {"low": low, "mean": mean, "median": median, "high": high,
                           "numAnalysts": int(n_analysts) if n_analysts else None}

        earnings_dates = getattr(t, "earnings_dates", None)
        if isinstance(earnings_dates, pd.DataFrame) and not earnings_dates.empty:
            reported = earnings_dates.dropna(subset=["Reported EPS"]).head(4)
            for idx, row in reported.iterrows():
                est, act = _num(row.get("EPS Estimate")), _num(row.get("Reported EPS"))
                surprise = ((act - est) / abs(est) * 100) if est and act is not None else None
                surprises.append({"period": idx.strftime("%b %Y") if hasattr(idx, "strftime") else str(idx),
                                  "actualEps": act, "estimateEps": est,
                                  "surprisePct": round(surprise, 1) if surprise is not None else None})
    except Exception:
        pass  # fall through to mock fill-in below

    if not price_target:
        price_target = _mock_price_target(current_price, rng)
    if not surprises:
        surprises = _mock_surprises(rng, eps_base)
    if forward_eps is None:
        forward_eps = round(eps_base * float(rng.uniform(1.03, 1.12)), 2)

    # Real estimate-revision counts need a paid data feed (Refinitiv/FactSet-style "# of up/down
    # revisions"); yfinance doesn't expose this, so revision momentum is always the seeded mock -
    # which means is_mock is always True for at least this one field.
    revision_momentum = _mock_revisions(rng)

    return {
        "forward_eps": forward_eps, "forward_revenue": forward_revenue,
        "price_target": price_target, "revision_momentum": revision_momentum,
        "surprises": surprises[:4], "is_mock": True,
    }
