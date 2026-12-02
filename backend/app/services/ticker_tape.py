"""Lightweight batched quotes for a scrolling ticker-tape bar (Task 7). Deliberately separate from
market_data.fetch_info: that function's TTL (300s) is tuned for a single-ticker dashboard view, while
this bar wants a short TTL (default 30s, see core/config.py) so it reads as "live" without hammering
yfinance on every render."""
import numpy as np
import yfinance as yf

from app.core.cache import ttl_cache
from app.core.config import settings

DEFAULT_WATCHLIST = ["^GSPC", "^IXIC", "^DJI", "^FTSE", "^N225", "CL=F", "GC=F"]

# yfinance's own `shortName` for index/futures tickers is inconsistent (verbose, sometimes missing),
# so common ones get a clean display name here; anything else falls back to shortName, then the
# raw symbol.
FRIENDLY_NAMES = {
    "^GSPC": "S&P 500", "^IXIC": "Nasdaq Composite", "^DJI": "Dow Jones Industrial Average",
    "^FTSE": "FTSE 100", "^N225": "Nikkei 225", "^GDAXI": "DAX", "^FCHI": "CAC 40",
    "^HSI": "Hang Seng", "CL=F": "Crude Oil (WTI)", "BZ=F": "Crude Oil (Brent)", "GC=F": "Gold",
    "SI=F": "Silver", "NG=F": "Natural Gas", "^TNX": "10-Year Treasury Yield",
}


def _num(x):
    try:
        v = float(x)
        return v if np.isfinite(v) else None
    except (TypeError, ValueError):
        return None


@ttl_cache(settings.TTL_TICKER_TAPE)
def fetch_ticker_tape_quotes(symbols: tuple[str, ...]) -> list[dict]:
    quotes = []
    for s in symbols:
        try:
            info = yf.Ticker(s).info or {}
        except Exception:
            info = None

        if not info or (info.get("currentPrice") is None and info.get("regularMarketPrice") is None):
            quotes.append({"symbol": s, "name": FRIENDLY_NAMES.get(s, s),
                           "price": None, "change": None, "changePct": None, "ok": False})
            continue

        price = _num(info.get("currentPrice")) or _num(info.get("regularMarketPrice"))
        prev = _num(info.get("previousClose")) or _num(info.get("regularMarketPreviousClose"))
        change = (price - prev) if price is not None and prev is not None else None
        change_pct = (change / prev * 100) if change is not None and prev else None

        quotes.append({
            "symbol": s, "name": FRIENDLY_NAMES.get(s, info.get("shortName") or s),
            "price": price, "change": change, "changePct": change_pct, "ok": True,
        })
    return quotes
