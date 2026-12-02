"""Sector-based peer discovery and peer multiple lookups (section 3 / Panel B of the original)."""
import numpy as np
import yfinance as yf

from app.core.cache import ttl_cache
from app.core.config import settings

SECTOR_PEERS = {
    "Technology": ["MSFT", "AAPL", "GOOGL", "META", "NVDA", "ORCL"],
    "Consumer Cyclical": ["AMZN", "TSLA", "HD", "MCD", "NKE", "SBUX"],
    "Financial Services": ["JPM", "V", "MA", "BAC", "WFC", "GS"],
    "Healthcare": ["UNH", "JNJ", "LLY", "ABBV", "PFE", "MRK"],
    "Communication Services": ["GOOGL", "META", "NFLX", "DIS", "CMCSA", "TMUS"],
    "Industrials": ["CAT", "UNP", "BA", "HON", "GE", "UPS"],
    "Consumer Defensive": ["WMT", "PG", "KO", "PEP", "COST", "PM"],
    "Energy": ["XOM", "CVX", "COP", "SLB", "EOG", "OXY"],
}


def _num(x):
    try:
        v = float(x)
        return v if np.isfinite(v) else None
    except (TypeError, ValueError):
        return None


MARKET_CAP_BAND = (0.3, 3.0)   # a peer must be within 0.3x-3x the target's market cap to be a fair comp


def get_dynamic_peers(ticker_symbol: str, info: dict) -> list[str]:
    """NOTE: this is a static, hand-curated sector->mega-cap-peer list, not a dynamic screen. It is
    explicitly survivorship-biased (only today's large, surviving names appear) and has no awareness
    of the target's own size - a $2B name gets the same candidate list as a $3T one. Market-cap
    filtering happens downstream in filter_by_market_cap_band(); if NONE of the sector's hardcoded
    names survive that filter, the caller is told via `band_filtered_count` rather than silently
    comparing a micro-cap against mega-caps anyway."""
    sector = info.get("sector", "Technology")
    candidates = SECTOR_PEERS.get(sector, SECTOR_PEERS["Technology"])
    return [p for p in candidates if p != ticker_symbol][:6]


@ttl_cache(settings.TTL_PEERS)
def fetch_peer_metrics(symbols: tuple[str, ...]) -> list[dict]:
    rows = []
    for s in symbols:
        try:
            i = yf.Ticker(s).info or {}
        except Exception:
            continue
        rows.append({
            "ticker": s,
            "pe": _num(i.get("trailingPE")),
            "forward_pe": _num(i.get("forwardPE")),
            "pb": _num(i.get("priceToBook")),
            "operating_margin": _num(i.get("operatingMargins")),
            "roe": _num(i.get("returnOnEquity")),
            "market_cap": _num(i.get("marketCap")),
            "currency": i.get("currency") or i.get("financialCurrency"),
        })
    return rows


def filter_by_market_cap_band(target_market_cap: float | None, target_currency: str | None,
                              rows: list[dict], band: tuple[float, float] = MARKET_CAP_BAND) -> tuple[list[dict], int]:
    """Drops peers whose market cap falls outside [band[0]x, band[1]x] the target's, and peers
    reported in a different currency than the target (comparing a USD market cap to one reported
    in JPY/EUR/etc. with no FX conversion is meaningless). Returns (kept_rows, dropped_count) so the
    caller can disclose how many candidates were excluded rather than silently using them anyway.
    If the target's own market cap or currency is unknown, no filtering is applied (nothing to
    compare against) and dropped_count is 0.
    """
    if target_market_cap is None or target_market_cap <= 0:
        return rows, 0
    lo, hi = target_market_cap * band[0], target_market_cap * band[1]
    kept, dropped = [], 0
    for r in rows:
        mcap, cur = r.get("market_cap"), r.get("currency")
        currency_ok = (target_currency is None or cur is None or cur == target_currency)
        size_ok = (mcap is None) or (lo <= mcap <= hi)   # unknown market cap: don't drop on that basis alone
        if currency_ok and size_ok:
            kept.append(r)
        else:
            dropped += 1
    return kept, dropped


def relative_valuation_signal(target_pe: float | None, peer_pes: list[float]) -> tuple[float | None, str | None]:
    if not peer_pes or target_pe is None:
        return None, None
    median_pe = float(np.median(peer_pes))
    if target_pe < median_pe * 0.9:
        signal = "Undervalued"
    elif target_pe > median_pe * 1.1:
        signal = "Overvalued"
    else:
        signal = "Fairly Valued"
    return median_pe, signal
