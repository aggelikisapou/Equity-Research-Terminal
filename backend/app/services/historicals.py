"""
Real historical 3-statement financial data (annual), sourced directly from yfinance's reported
Income Statement, Balance Sheet, and Cash Flow Statement - NEVER a synthetic/guessed fallback
value. This is the single source of historical truth that export_excel.py's 3-Statement Model,
DCF (unlevered FCF basis), and DDM (real dividend growth) all build on.

Field-name matching reuses risk.py's `_row()` (multi-candidate, normalized lookup), since
yfinance's exact standardized labels can drift slightly across versions/exchanges - the extra
candidate names per line item absorb that without ever guessing at a value.

Every year of every statement is anchored to a date that ACTUALLY has data in all three
statements (see `_common_fiscal_dates`), so a line item being missing data in isolation never
silently misaligns one statement's columns against another's.
"""
import numpy as np
import pandas as pd
import yfinance as yf

from app.core.cache import ttl_cache
from app.core.config import settings
from app.services.risk import _row


def _num(x):
    try:
        v = float(x)
        return v if np.isfinite(v) else None
    except (TypeError, ValueError):
        return None


def _common_fiscal_dates(income_revenue: pd.Series | None, bs_total_assets: pd.Series | None,
                         cf_ocf: pd.Series | None, max_years: int) -> list:
    """The fiscal period-end dates that have real data in Revenue, Total Assets, AND Operating
    Cash Flow - the most reliably-reported line in each of the three statements. Using this
    intersection (rather than assuming the three statements' columns line up positionally) is
    what prevents one statement having one fewer reported year from silently shifting every
    other line item's year labels out of alignment."""
    sets = [set(s.index) for s in (income_revenue, bs_total_assets, cf_ocf) if s is not None and not s.empty]
    if not sets:
        return []
    common = sorted(set.intersection(*sets))
    return common[-max_years:]   # oldest-to-newest, capped


def _values_at(series: pd.Series | None, dates: list) -> list[float | None]:
    """Real reported value at each date, or None (never a guess) if that line is missing for a
    date that otherwise has data in the anchor statements."""
    if series is None:
        return [None] * len(dates)
    return [_num(series.get(d)) for d in dates]


@ttl_cache(settings.TTL_FUNDAMENTALS)
def fetch_historical_statements(ticker: str, max_years: int = 4) -> dict:
    """Real annual historical financials for up to `max_years` fiscal periods, oldest-to-newest.
    Every numeric field is either a real reported figure or None - callers must handle None
    explicitly (e.g. skip a projection driver, disclose a gap) rather than ever substituting an
    invented number."""
    t = yf.Ticker(ticker)

    def get(attr):
        try:
            return getattr(t, attr)
        except Exception:
            return None

    a_is, a_bs, a_cf = get("income_stmt"), get("balance_sheet"), get("cashflow")

    revenue_row = _row(a_is, "Total Revenue")
    total_assets_row = _row(a_bs, "Total Assets")
    ocf_row = _row(a_cf, "Operating Cash Flow", "Cash Flow From Continuing Operating Activities")

    dates = _common_fiscal_dates(revenue_row, total_assets_row, ocf_row, max_years)
    labels = [d.strftime("%b %Y") if hasattr(d, "strftime") else str(d) for d in dates]
    if not dates:
        return {"years": [], "income_statement": {}, "balance_sheet": {}, "cash_flow": {}}

    income_statement = {
        "revenue": _values_at(revenue_row, dates),
        "cogs": _values_at(_row(a_is, "Cost Of Revenue", "Reconciled Cost Of Revenue"), dates),
        "opex": _values_at(_row(a_is, "Operating Expense", "Selling General And Administration"), dates),
        "ebit": _values_at(_row(a_is, "EBIT", "Operating Income"), dates),
        "interest_expense": _values_at(_row(a_is, "Interest Expense"), dates),
        "pretax_income": _values_at(_row(a_is, "Pretax Income"), dates),
        "tax_provision": _values_at(_row(a_is, "Tax Provision"), dates),
        "net_income": _values_at(_row(a_is, "Net Income"), dates),
    }

    balance_sheet = {
        "cash": _values_at(_row(a_bs, "Cash And Cash Equivalents"), dates),
        "current_assets": _values_at(_row(a_bs, "Current Assets"), dates),
        "total_assets": _values_at(total_assets_row, dates),
        "current_liabilities": _values_at(_row(a_bs, "Current Liabilities"), dates),
        "total_debt": _values_at(_row(a_bs, "Total Debt"), dates),
        "total_liabilities": _values_at(_row(a_bs, "Total Liabilities Net Minority Interest", "Total Liab"), dates),
        "equity": _values_at(_row(a_bs, "Stockholders Equity", "Common Stock Equity"), dates),
    }

    capex_raw = _values_at(_row(a_cf, "Capital Expenditure"), dates)
    dividends_raw = _values_at(_row(a_cf, "Cash Dividends Paid"), dates)
    cash_flow = {
        "ocf": _values_at(ocf_row, dates),
        # yfinance reports CapEx and dividends paid as NEGATIVE cash outflows. This module's own
        # convention - and every formula built on it in export_excel.py - is that both are POSITIVE
        # numbers, subtracted explicitly in a formula (e.g. `=OCF-CapEx`), matching how a real IB
        # model displays a cash-flow schedule. Silently mixing sign conventions between a reported
        # negative CapEx and a schedule that also subtracts it is a classic, easy way to double a
        # sign error - handled once, here, rather than left to every downstream formula to get right.
        "capex": [abs(v) if v is not None else None for v in capex_raw],
        "d_and_a": _values_at(_row(a_cf, "Depreciation And Amortization", "Depreciation Amortization Depletion"), dates),
        "dividends_paid": [abs(v) if v is not None else None for v in dividends_raw],
    }

    return {"years": labels, "income_statement": income_statement,
           "balance_sheet": balance_sheet, "cash_flow": cash_flow}


@ttl_cache(settings.TTL_FUNDAMENTALS)
def fetch_dividend_history(ticker: str) -> dict:
    """Real per-share dividend payment history (yfinance's own declared-dividend series), resampled
    to annual totals, used to derive an ACTUAL historical dividend growth rate for the DDM instead
    of an assumed constant. Returns cagr=None (not a guessed number) when there isn't enough real
    history to compute one."""
    t = yf.Ticker(ticker)
    try:
        divs = t.dividends
    except Exception:
        divs = None
    if divs is None or divs.empty:
        return {"years": [], "annual_dividends": [], "cagr": None}

    annual = divs.groupby(divs.index.year).sum()
    annual = annual[annual > 0]
    if len(annual) < 2:
        return {"years": [str(y) for y in annual.index], "annual_dividends": [float(v) for v in annual.values],
               "cagr": None}

    first, last = float(annual.iloc[0]), float(annual.iloc[-1])
    n_periods = len(annual) - 1
    cagr = (last / first) ** (1 / n_periods) - 1 if first > 0 and n_periods > 0 else None
    return {"years": [str(y) for y in annual.index], "annual_dividends": [float(v) for v in annual.values],
           "cagr": cagr}
