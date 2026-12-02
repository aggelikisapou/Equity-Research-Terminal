from fastapi import APIRouter, HTTPException, Query

from app.models.schemas import PeerComparison, PeerRow
from app.services.market_data import fetch_info
from app.services.peers import fetch_peer_metrics, filter_by_market_cap_band, get_dynamic_peers, relative_valuation_signal

router = APIRouter(prefix="/api/peers", tags=["peers"])


def _num(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


def _to_row(d: dict) -> PeerRow:
    return PeerRow(ticker=d["ticker"], pe=d.get("pe"), forwardPe=d.get("forward_pe"), pb=d.get("pb"),
                  operatingMarginPct=round(d["operating_margin"] * 100, 1) if d.get("operating_margin") is not None else None,
                  roePct=round(d["roe"] * 100, 1) if d.get("roe") is not None else None,
                  marketCap=d.get("market_cap"))


@router.get("/{ticker}", response_model=PeerComparison)
def get_peers(ticker: str, custom: str = Query("", description="Comma-separated custom peer tickers, max 6")):
    ticker = ticker.strip().upper()
    info = fetch_info(ticker)
    if not info:
        raise HTTPException(status_code=404, detail=f"Could not find data for '{ticker}'.")

    custom_list = [p.strip().upper() for p in custom.replace(";", ",").split(",") if p.strip()]
    custom_list = [p for p in dict.fromkeys(custom_list) if p != ticker][:6]
    peer_symbols = custom_list if custom_list else get_dynamic_peers(ticker, info)

    target_market_cap, target_currency = _num(info.get("marketCap")), info.get("currency")
    target = _to_row({"ticker": ticker, "pe": _num(info.get("trailingPE")), "forward_pe": _num(info.get("forwardPE")),
                      "pb": _num(info.get("priceToBook")), "operating_margin": _num(info.get("operatingMargins")),
                      "roe": _num(info.get("returnOnEquity")), "market_cap": target_market_cap})

    peer_rows_raw = fetch_peer_metrics(tuple(peer_symbols))
    # Drop peers outside a 0.3x-3x market-cap band of the target, or reported in a different
    # currency - comparing a micro-cap against mega-cap "peers", or dollar figures against yen/euro
    # figures, with no size or FX adjustment produces a meaningless valuation signal. If filtering
    # would leave nothing, fall back to the unfiltered set but disclose that via `marketCapFiltered`
    # rather than silently showing nothing.
    filtered_rows, dropped_count = filter_by_market_cap_band(target_market_cap, target_currency, peer_rows_raw)
    peer_rows_raw_used = filtered_rows if filtered_rows else peer_rows_raw
    peer_rows = [_to_row(r) for r in peer_rows_raw_used]

    peer_pes = [r.pe for r in peer_rows if r.pe is not None]
    median_pe, signal = relative_valuation_signal(target.pe, peer_pes)

    return PeerComparison(
        target=target, peers=peer_rows, medianPeerPe=median_pe, signal=signal,
        peersExcludedForSizeOrCurrency=dropped_count,
        allPeersExcluded=bool(peer_rows_raw and not filtered_rows),
    )
