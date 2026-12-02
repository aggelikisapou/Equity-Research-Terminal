"""Capital-efficiency, leverage, earnings-quality and tail-risk metrics (section 5 of the original)."""
from statistics import NormalDist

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


def _row(df: pd.DataFrame | None, *names: str) -> pd.Series | None:
    """First matching row of a yfinance statement as a numeric Series, newest period first."""
    if df is None or getattr(df, "empty", True):
        return None
    lookup = {str(i).replace(" ", "").lower(): i for i in df.index}
    for name in names:
        key = name.replace(" ", "").lower()
        if key in lookup:
            s = pd.to_numeric(df.loc[lookup[key]], errors="coerce").dropna()
            if not s.empty:
                return s.sort_index(ascending=False)
    return None


def _is_contiguous_quarterly(index: pd.DatetimeIndex, max_gap_days: int = 100) -> bool:
    """`_row()` drops NaN rows before this ever sees the index, so if a quarter went missing
    (common for recent IPOs, foreign filers, or a restated/omitted period), "the first 4 remaining
    dates" can silently span 5+ calendar quarters. A real trailing-twelve-month figure requires 4
    CONSECUTIVE quarters, not just 4 non-null ones - this checks that no gap between them exceeds
    one quarter's worth of slack."""
    if len(index) < 2:
        return True
    gaps = index.sort_values(ascending=False).to_series().diff(-1).dropna().abs()
    return bool((gaps.dt.days <= max_gap_days).all())


def _ttm(quarterly: pd.Series | None, annual: pd.Series | None, label: str) -> tuple[float | None, str | None]:
    """Trailing-12-month sum from quarterly data; falls back to the latest annual figure.
    If the 4 most recent non-null quarters are NOT actually contiguous (a gap quarter was dropped
    by _row()'s dropna()), summing them would silently misrepresent TTM, so this falls back to the
    latest annual figure instead - and to None only if neither is usable. Returns (value, note),
    where `note` is non-None whenever the contiguous-quarterly path wasn't used, so the caller can
    surface a data-quality disclosure instead of a number that looks fine but isn't really TTM."""
    if quarterly is not None and len(quarterly) >= 4:
        window = quarterly.iloc[:4]
        if _is_contiguous_quarterly(window.index):
            return float(window.sum()), None
        note = f"{label}: quarterly data has a gap - used latest annual figure instead of TTM"
        if annual is not None and len(annual) >= 1:
            return float(annual.iloc[0]), note
        return None, f"{label}: quarterly data has a gap and no annual figure is available"
    if annual is not None and len(annual) >= 1:
        return float(annual.iloc[0]), None
    return None, None


@ttl_cache(settings.TTL_FUNDAMENTALS)
def fetch_fundamentals(symbol: str) -> dict:
    """FCF yield, EV/FCF, ROIC, net debt/EBITDA, interest coverage, Sloan accrual ratio.
    Every value may be None - statement coverage varies a lot by ticker and exchange."""
    t = yf.Ticker(symbol)

    def get(attr):
        try:
            return getattr(t, attr)
        except Exception:
            return None

    try:
        info = t.info or {}
    except Exception:
        info = {}

    q_cf, a_cf = get("quarterly_cashflow"), get("cashflow")
    q_is, a_is = get("quarterly_income_stmt"), get("income_stmt")
    a_bs = get("balance_sheet")

    mcap, ev = _num(info.get("marketCap")), _num(info.get("enterpriseValue"))
    quality_notes: list[str] = []

    # --- Cash generation ------------------------------------------------------------------
    fcf, fcf_note = _ttm(_row(q_cf, "Free Cash Flow"), _row(a_cf, "Free Cash Flow"), "FCF")
    if fcf_note:
        quality_notes.append(fcf_note)
    if fcf is None:
        fcf = _num(info.get("freeCashflow"))
    fcf_yield = fcf / mcap if fcf is not None and mcap else None
    ev_fcf = ev / fcf if fcf and fcf > 0 and ev else None

    # --- Capital efficiency: ROIC = NOPAT / average invested capital ----------------------
    ebit, ebit_note = _ttm(_row(q_is, "EBIT", "Operating Income"), _row(a_is, "EBIT", "Operating Income"), "EBIT")
    if ebit_note:
        quality_notes.append(ebit_note)
    tax_row = _row(a_is, "Tax Rate For Calcs")
    tax_rate = float(np.clip(tax_row.iloc[0], 0.0, 0.35)) if tax_row is not None else 0.21
    ic = _row(a_bs, "Invested Capital")
    if ic is None:
        debt_s = _row(a_bs, "Total Debt")
        eq_s = _row(a_bs, "Stockholders Equity", "Common Stock Equity")
        cash_s = _row(a_bs, "Cash And Cash Equivalents")
        if debt_s is not None and eq_s is not None:
            ic = (debt_s + eq_s - (cash_s if cash_s is not None else 0)).dropna()
    avg_ic = float(ic.iloc[:2].mean()) if ic is not None and len(ic) else None
    roic = ebit * (1 - tax_rate) / avg_ic if ebit is not None and avg_ic and avg_ic > 0 else None

    # --- Leverage ---------------------------------------------------------------------------
    debt, cash, ebitda = _num(info.get("totalDebt")), _num(info.get("totalCash")), _num(info.get("ebitda"))
    net_debt = debt - cash if debt is not None and cash is not None else None
    nd_ebitda = net_debt / ebitda if net_debt is not None and ebitda and ebitda > 0 else None
    interest, interest_note = _ttm(_row(q_is, "Interest Expense"), _row(a_is, "Interest Expense"), "Interest Expense")
    if interest_note:
        quality_notes.append(interest_note)
    interest_cov = ebit / abs(interest) if ebit is not None and interest else None

    # --- Earnings quality: Sloan accrual ratio -----------------------------------------------
    ni = _row(a_is, "Net Income")
    cfo = _row(a_cf, "Operating Cash Flow", "Cash Flow From Continuing Operating Activities")
    ta = _row(a_bs, "Total Assets")
    accrual = None
    if ni is not None and cfo is not None and ta is not None:
        avg_ta = float(ta.iloc[:2].mean())
        accrual = (float(ni.iloc[0]) - float(cfo.iloc[0])) / avg_ta if avg_ta else None

    return {
        "currency": info.get("financialCurrency") or info.get("currency") or "USD",
        "fcf": fcf, "fcf_yield": fcf_yield, "ev_fcf": ev_fcf,
        "roic": roic, "net_debt": net_debt, "nd_ebitda": nd_ebitda,
        "interest_cov": interest_cov, "accrual": accrual,
        "quality_notes": quality_notes,
    }


def risk_metrics(close: pd.Series, conf: float = 0.95) -> dict:
    """Historical + parametric 1-day VaR, CVaR (expected shortfall) and max drawdown."""
    r = close.pct_change().dropna()
    if len(r) < 60:
        return {}
    q = np.percentile(r, (1 - conf) * 100)
    tail = r[r <= q]
    z = NormalDist().inv_cdf(1 - conf)
    wealth = (1 + r).cumprod()
    dd = wealth / wealth.cummax() - 1
    trough = dd.idxmin()
    peak = wealth.loc[:trough].idxmax()
    return {
        "var_hist": -q,
        "cvar": -tail.mean(),
        "var_param": -(r.mean() + z * r.std()),
        "max_dd": float(dd.min()),
        "peak": peak, "trough": trough,
        "recovered": bool((wealth.loc[trough:] >= wealth.loc[peak]).any()),
    }
