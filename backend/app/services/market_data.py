"""
Price/volume data and technical indicators. This is a direct extraction of sections 3 and 6
of the original Streamlit script - the maths is unchanged, only the caching mechanism differs
(st.cache_data -> ttl_cache) and DataFrames are converted to JSON-ready records at the route layer,
not here, so this module stays reusable (e.g. from a batch job) without a FastAPI dependency.
"""
import numpy as np
import pandas as pd
import yfinance as yf

from app.core.cache import ttl_cache
from app.core.config import settings

# label -> (yfinance download period, interval, display window). The extra history beyond the
# window is a warm-up so SMA200/EMA/MACD are already valid on the first *visible* bar; load_chart_frame
# trims the warm-up off before returning.
TIMEFRAMES: dict[str, tuple[str, str, object]] = {
    "1D": ("5d", "5m", None),
    "1W": ("2mo", "30m", pd.Timedelta(days=7)),
    "1M": ("2y", "1d", pd.DateOffset(months=1)),
    "3M": ("2y", "1d", pd.DateOffset(months=3)),
    "6M": ("2y", "1d", pd.DateOffset(months=6)),
    "1Y": ("3y", "1d", pd.DateOffset(years=1)),
    "5Y": ("10y", "1wk", pd.DateOffset(years=5)),
    "Max": ("max", "1mo", None),
}
INTRADAY_TIMEFRAMES = {"1D", "1W"}


def _num(x):
    try:
        v = float(x)
        return v if np.isfinite(v) else None
    except (TypeError, ValueError):
        return None


@ttl_cache(settings.TTL_INFO)
def fetch_info(symbol: str) -> dict | None:
    try:
        info = yf.Ticker(symbol).info or {}
    except Exception:
        return None
    if info.get("currentPrice") is None and info.get("regularMarketPrice") is None:
        return None
    return info


@ttl_cache(settings.TTL_CLOSES)
def fetch_daily_closes(symbol: str, years: int = 3) -> pd.Series:
    df = yf.download(symbol, period=f"{years}y", interval="1d", auto_adjust=True, progress=False)
    if df is None or df.empty:
        return pd.Series(dtype=float)
    if isinstance(df.columns, pd.MultiIndex):
        df.columns = df.columns.get_level_values(0)
    return df["Close"].dropna()


def add_indicators(df: pd.DataFrame, intraday: bool) -> pd.DataFrame:
    d = df.copy()
    c, h, l, v = d["Close"], d["High"], d["Low"], d["Volume"]

    d["SMA20"] = c.rolling(20).mean()
    sd = c.rolling(20).std()
    d["BB_Up"], d["BB_Low"] = d["SMA20"] + 2 * sd, d["SMA20"] - 2 * sd
    d["SMA50"], d["SMA200"] = c.rolling(50).mean(), c.rolling(200).mean()
    d["EMA20"] = c.ewm(span=20, adjust=False).mean()

    macd = c.ewm(span=12, adjust=False).mean() - c.ewm(span=26, adjust=False).mean()
    d["MACD"], d["MACD_Sig"] = macd, macd.ewm(span=9, adjust=False).mean()
    d["MACD_Hist"] = d["MACD"] - d["MACD_Sig"]

    delta = c.diff()                                                          # Wilder RSI(14)
    gain = delta.clip(lower=0).ewm(alpha=1 / 14, adjust=False, min_periods=14).mean()
    loss = (-delta.clip(upper=0)).ewm(alpha=1 / 14, adjust=False, min_periods=14).mean()
    # loss == 0 is ambiguous: a pure uptrend (gain > 0) is correctly RSI=100, but a FLAT or halted
    # series (gain == 0 AND loss == 0) has no momentum at all and must read as neutral (50), not
    # maximally overbought. Fixed from an earlier version that returned 100 for both cases.
    rsi = 100 - 100 / (1 + gain / loss.replace(0, np.nan))
    rsi = rsi.where(loss != 0, 100.0)            # no losses, had gains -> 100
    rsi = rsi.where(~((gain == 0) & (loss == 0)), 50.0)   # no movement at all -> neutral
    d["RSI"] = rsi

    prev_close = c.shift()                                                    # Wilder ATR(14)
    tr = pd.concat([h - l, (h - prev_close).abs(), (l - prev_close).abs()], axis=1).max(axis=1)
    d["ATR"] = tr.ewm(alpha=1 / 14, adjust=False, min_periods=14).mean()

    typical_price = (h + l + c) / 3
    if intraday:                                                              # session VWAP
        day = d.index.date
        d["VWAP"] = (typical_price * v).groupby(day).cumsum() / v.groupby(day).cumsum().replace(0, np.nan)
    else:                                                                     # rolling 20-bar VWAP
        d["VWAP"] = (typical_price * v).rolling(20).sum() / v.rolling(20).sum().replace(0, np.nan)
    return d


@ttl_cache(settings.TTL_CLOSES)
def fetch_splits(symbol: str) -> pd.Series:
    """Split events (date -> ratio), e.g. 4.0 for a 4:1 split. Used to guard VWAP, which - unlike
    OHLC - is NOT split-adjusted by yfinance's auto_adjust=True (Volume stays in whatever share-count
    units were actually reported that day), so multiplying split-adjusted price by raw volume across
    a split boundary silently produces a unit-mismatched, wrong VWAP."""
    try:
        splits = yf.Ticker(symbol).splits
        return splits if isinstance(splits, pd.Series) else pd.Series(dtype=float)
    except Exception:
        return pd.Series(dtype=float)


def _has_split_in_range(symbol: str, start, end) -> bool:
    splits = fetch_splits(symbol)
    if splits.empty:
        return False
    idx = splits.index.tz_localize(None) if splits.index.tz is not None else splits.index
    start_n = pd.Timestamp(start).tz_localize(None) if pd.Timestamp(start).tz is not None else pd.Timestamp(start)
    end_n = pd.Timestamp(end).tz_localize(None) if pd.Timestamp(end).tz is not None else pd.Timestamp(end)
    return bool(((idx >= start_n) & (idx <= end_n)).any())


@ttl_cache(settings.TTL_CHART)
def load_chart_frame(symbol: str, timeframe: str) -> pd.DataFrame:
    """OHLCV + indicators, computed on warm-up history and trimmed to the display window."""
    period, interval, window = TIMEFRAMES.get(timeframe, TIMEFRAMES["1Y"])
    raw = yf.download(symbol, period=period, interval=interval, auto_adjust=True, progress=False)
    if raw is None or raw.empty:
        return pd.DataFrame()
    if isinstance(raw.columns, pd.MultiIndex):
        raw.columns = raw.columns.get_level_values(0)
    df = raw.dropna(subset=["Open", "High", "Low", "Close"])
    if df.empty:
        return df
    df = add_indicators(df, intraday=timeframe in INTRADAY_TIMEFRAMES)
    if timeframe == "1D":
        df = df[df.index.date == df.index[-1].date()]
    elif window is not None:
        df = df[df.index >= df.index[-1] - window]

    if not df.empty and _has_split_in_range(symbol, df.index.min(), df.index.max()):
        df = df.copy()
        df["VWAP"] = np.nan   # see fetch_splits() docstring: price and volume units disagree here
        df.attrs["vwap_suppressed_for_split"] = True
    return df


def annualized_volatility_pct(daily_returns: pd.Series) -> float | None:
    if daily_returns is None or len(daily_returns) < 20:
        return None
    return float(daily_returns.std() * np.sqrt(252) * 100)


def dividend_yield_pct(info: dict, current_price: float) -> float:
    """Derived from rate/price rather than yfinance's own yield field, which has changed units
    (fraction vs. percent) across versions and silently misreads low yields if trusted blindly."""
    div_rate = _num(info.get("dividendRate"))
    if div_rate and current_price:
        return round(div_rate / current_price * 100, 2)
    fallback = _num(info.get("trailingAnnualDividendYield"))
    return round(fallback * 100, 2) if fallback else 0.0
