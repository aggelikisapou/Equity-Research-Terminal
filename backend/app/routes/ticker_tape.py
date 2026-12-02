from fastapi import APIRouter, Query

from app.models.schemas import TickerTapeQuote
from app.services.ticker_tape import DEFAULT_WATCHLIST, fetch_ticker_tape_quotes

router = APIRouter(prefix="/api/ticker-tape", tags=["ticker-tape"])

MAX_SYMBOLS = 20   # sane cap so a pasted huge list can't turn one request into 200 yfinance calls


@router.get("", response_model=list[TickerTapeQuote])
def get_ticker_tape(symbols: str | None = Query(
        default=None, description="Comma-separated symbols, e.g. ^GSPC,^IXIC,GC=F. "
                                  "Defaults to major global indices/commodities if omitted.")):
    if symbols:
        symbol_list = [s.strip().upper() for s in symbols.split(",") if s.strip()]
        symbol_list = list(dict.fromkeys(symbol_list))[:MAX_SYMBOLS]   # de-dupe, preserve order
    else:
        symbol_list = DEFAULT_WATCHLIST

    quotes = fetch_ticker_tape_quotes(tuple(symbol_list))
    return [TickerTapeQuote(**q) for q in quotes]
