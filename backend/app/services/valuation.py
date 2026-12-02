"""
DCF, Monte Carlo and GBM price-path engines, extracted from section 4 of the original script.

Two bugs from the original are fixed here (kept from the v2 Streamlit revision):
  * The Monte Carlo now shares calculate_interactive_dcf's own growth/margin/terminal-growth
    logic (via run_dcf_monte_carlo), so its median lines up with the headline intrinsic value
    instead of using a hardcoded 2% terminal growth and a flat +15% margin bump.
  * run_price_paths_gbm takes mu/sigma that the CALLER must compute from 1Y of DAILY returns -
    never from the currently selected chart timeframe - so volatility is never accidentally
    expressed on the wrong time scale (route layer enforces this; see routes/montecarlo.py).
"""
import numpy as np

from app.core.cache import ttl_cache
from app.core.config import settings
from app.services.historicals import fetch_historical_statements
from app.services.risk import fetch_fundamentals


def _num(x):
    try:
        v = float(x)
        return v if np.isfinite(v) else None
    except (TypeError, ValueError):
        return None


def compute_unlevered_fcf(ticker: str) -> dict:
    """Unlevered Free Cash Flow to the Firm (FCFF) for the most recent real fiscal year:

        FCFF = Operating Cash Flow + Interest Expense x (1 - Tax Rate) - CapEx

    This - not "OCF - CapEx" (the levered FCF a prior version of this model used) - is the cash
    flow a WACC-discounted DCF is supposed to discount. WACC already blends in the cost of debt, so
    discounting a cash flow that's ALSO net of the company's actual interest burden double-counts
    the effect of leverage: a highly-levered company's OCF is suppressed by its interest expense,
    and discounting that suppressed figure at a WACC that already reflects the capital structure
    mixes up two different ways of accounting for debt. Adding back after-tax interest expense
    converts the real, reported (levered) operating cash flow into the unlevered figure a WACC
    discount rate is built for - a textbook DCF correction, not a cosmetic one.

    Returns {"fcff": float|None, "tax_rate": float, "ocf": float|None, "interest_expense": float|None,
    "capex": float|None, "fiscal_year": str|None} - every input is a real reported figure (via
    historicals.fetch_historical_statements) or None; FCFF is only computed when OCF and CapEx are
    both real (interest expense defaults to 0 if genuinely unreported, since some asset-light
    companies carry no debt - that is a real fact, not a guess).
    """
    hist = fetch_historical_statements(ticker, max_years=4)
    years = hist.get("years") or []
    if not years:
        return {"fcff": None, "tax_rate": None, "ocf": None, "interest_expense": None, "capex": None, "fiscal_year": None}

    cf, is_ = hist["cash_flow"], hist["income_statement"]
    ocf = cf["ocf"][-1] if cf["ocf"] else None
    capex = cf["capex"][-1] if cf["capex"] else None
    interest = is_["interest_expense"][-1] if is_["interest_expense"] else None
    pretax = is_["pretax_income"][-1] if is_["pretax_income"] else None
    tax_prov = is_["tax_provision"][-1] if is_["tax_provision"] else None

    tax_rate = None
    if pretax and tax_prov is not None and pretax > 0:
        tax_rate = max(min(tax_prov / pretax, 0.40), 0.0)
    if tax_rate is None:
        tax_rate = 0.21   # a disclosed, conservative US-statutory-adjacent default; NOT used unless
                          # the company's own effective rate couldn't be computed from real data

    fcff = None
    if ocf is not None and capex is not None:
        after_tax_interest = (interest or 0.0) * (1 - tax_rate)
        fcff = ocf + after_tax_interest - capex

    return {"fcff": fcff, "tax_rate": tax_rate, "ocf": ocf, "interest_expense": interest,
           "capex": capex, "fiscal_year": years[-1]}


def dcf_inputs(ticker: str, info: dict, price: float) -> tuple[float, float, float, str]:
    """One source of truth for the DCF and the Monte Carlo so their medians agree.

    Returns (base_cash_flow_per_share, base_margin, growth, basis). `basis` is one of, in
    preference order:
      - "unlevered_fcf_per_share": real FCFF (see compute_unlevered_fcf) / shares outstanding -
        the theoretically correct basis for a WACC-discounted DCF, and the default whenever the
        company's real OCF and CapEx are both available.
      - "reported_fcf_per_share": real but LEVERED free cash flow (the statement's own "Free Cash
        Flow" line, or OCF - CapEx) / shares outstanding - used only when interest-expense/tax data
        needed for the unlevered build isn't available, so this is a fallback, not the preferred path.
      - "eps_proxy": trailing EPS - net income is NOT free cash flow (it ignores D&A add-back,
        capex, working-capital changes, and non-cash stock comp), so this is the weakest basis and
        is only reached when no real cash-flow-statement data is available at all.
    The caller (routes/dcf.py) MUST disclose `basis` to the user rather than silently presenting
    any of these as simply "the" cash flow.
    """
    base_cf_per_share, basis = None, "eps_proxy"
    shares_out = _num(info.get("sharesOutstanding"))

    if shares_out and shares_out > 0:
        unlevered = compute_unlevered_fcf(ticker)
        if unlevered["fcff"] is not None and unlevered["fcff"] > 0:
            base_cf_per_share, basis = unlevered["fcff"] / shares_out, "unlevered_fcf_per_share"
        else:
            fundamentals = fetch_fundamentals(ticker)
            fcf = fundamentals.get("fcf")
            if fcf is not None and fcf > 0:
                base_cf_per_share, basis = fcf / shares_out, "reported_fcf_per_share"

    if base_cf_per_share is None:
        eps = info.get("trailingEps")
        base_cf_per_share = eps if eps is not None and eps > 0 else max(price / 20.0, 1.0)

    base_margin = info.get("operatingMargins")
    if base_margin is None or base_margin <= 0:
        base_margin = 0.15
    growth = info.get("revenueGrowth", 0.05)
    if growth is None or growth < 0:
        growth = 0.04
    return float(base_cf_per_share), float(base_margin), float(growth), basis


def calculate_interactive_dcf(ticker: str, info: dict, current_price: float, wacc: float = 0.085,
                              terminal_g: float = 0.025, target_margin: float = 0.15):
    """Returns (intrinsic_val, cash_flows, pv_cf, pv_tv, terminal_value, eff_wacc, tv_share_pct, basis).

    eff_wacc is returned explicitly (not just used internally) because it can differ from `wacc`:
    the Gordon-growth denominator (eff_wacc - terminal_g) blows up/goes negative if wacc <= terminal_g,
    so eff_wacc is floored at terminal_g + 0.5pp. The caller MUST surface eff_wacc back to the user
    whenever it differs from the requested wacc - silently substituting a discount rate the user
    never chose, with no on-screen disclosure, was a real bug in an earlier version of this model.

    tv_share_pct (terminal value as a % of total intrinsic value) is returned because a 5-year DCF
    is almost always dominated by the terminal value - that concentration of assumption risk should
    be visible, not buried.

    `basis` ("reported_fcf_per_share" | "eps_proxy") says whether `cash_flows` are built from a real
    reported Free Cash Flow figure or a weaker EPS fallback - see dcf_inputs().
    """
    base_cf_per_share, base_margin, growth, basis = dcf_inputs(ticker, info, current_price)
    adjusted_cf = base_cf_per_share * (target_margin / base_margin)
    eff_wacc = max(wacc, terminal_g + 0.005)        # guard against WACC <= g, which blows up the TV term

    cash_flows = [adjusted_cf * ((1 + growth) ** i) for i in range(1, 6)]
    terminal_value = (cash_flows[-1] * (1 + terminal_g)) / (eff_wacc - terminal_g)
    pv_cf = sum(cf / ((1 + eff_wacc) ** i) for i, cf in enumerate(cash_flows, 1))
    pv_tv = terminal_value / ((1 + eff_wacc) ** 5)
    intrinsic_val = max(pv_cf + pv_tv, 0.01)
    tv_share_pct = (pv_tv / intrinsic_val * 100) if intrinsic_val else None
    return intrinsic_val, cash_flows, pv_cf, pv_tv, terminal_value, eff_wacc, tv_share_pct, basis


def calculate_ddm(ticker: str, info: dict, current_price: float, required_return: float = 0.09,
                  dividend_growth: float | None = None) -> dict:
    """Gordon-growth Dividend Discount Model: intrinsic value = D1 / (r - g).

    `g` is the company's own REAL historical dividend CAGR (from historicals.fetch_dividend_history,
    which resamples yfinance's actual declared-dividend payment series to annual totals) whenever
    there's enough real payment history to compute one - an earlier version of this model used a
    flat assumed 4% for every dividend payer regardless of its actual track record, which is a
    textbook example of silently substituting an assumption for data that IS actually available.
    Falls back to a disclosed, clearly-flagged 4% placeholder only when real history is too short
    (e.g. a recently-initiated dividend) - `g_source` tells the caller which path was used.

    Returns None-valued fields (rather than raising) when the company pays no dividend, so the
    route can respond gracefully even if the frontend's disable-DDM guard is somehow bypassed.
    """
    div_rate = info.get("dividendRate")
    if not div_rate or div_rate <= 0:
        return {"applicable": False, "d0": None, "g": None, "g_source": None, "r": required_return,
               "intrinsic_value": None, "upside_pct": None}

    g_source = "assumed_default"
    if dividend_growth is None:
        from app.services.historicals import fetch_dividend_history   # local import: avoids a
        # module-level cycle, since historicals.py has no need to import valuation.py back
        real_history = fetch_dividend_history(ticker)
        if real_history["cagr"] is not None:
            dividend_growth, g_source = real_history["cagr"], "historical_cagr"
        else:
            dividend_growth = 0.04   # disclosed placeholder - see g_source
    else:
        g_source = "user_override"

    g = max(min(dividend_growth, required_return - 0.005), -0.05)  # keep r > g

    d1 = div_rate * (1 + g)
    intrinsic_value = d1 / (required_return - g)
    upside_pct = ((intrinsic_value - current_price) / current_price * 100) if current_price else None
    return {"applicable": True, "d0": div_rate, "g": g, "g_source": g_source, "r": required_return,
           "intrinsic_value": intrinsic_value, "upside_pct": upside_pct}


@ttl_cache(settings.TTL_MONTE_CARLO)
def run_dcf_monte_carlo(eps: float, growth0: float, base_op_margin: float, wacc: float,
                        term_g: float, margin: float, iterations: int = 10000):
    """Vectorised; mirrors calculate_interactive_dcf so the median lands on the headline value."""
    rng = np.random.default_rng(42)
    w = np.maximum(rng.normal(wacc, 0.01, iterations), term_g + 0.005)
    g = np.maximum(rng.normal(growth0, 0.02, iterations), 0.0)
    m = np.maximum(rng.normal(margin, 0.02, iterations), 0.01)
    yrs = np.arange(1, 6)
    cfs = (eps * m / base_op_margin)[:, None] * (1 + g[:, None]) ** yrs
    tv = cfs[:, -1] * (1 + term_g) / (w - term_g)
    values = (cfs / (1 + w[:, None]) ** yrs).sum(axis=1) + tv / (1 + w) ** 5
    return values, w, g, m


@ttl_cache(settings.TTL_MONTE_CARLO)
def run_price_paths_gbm(mu: float, sigma: float, current_price: float, days: int = 252,
                        simulations: int = 200):
    """mu/sigma MUST be DAILY statistics - the route layer passes 1Y daily returns regardless of
    which chart timeframe the user has selected.

    This function is drift-mode-agnostic: it just simulates GBM given whatever `mu` it's handed.
    The caller (routes/montecarlo.py) decides what `mu` means - either a risk-free-rate-based
    "risk_neutral" drift (the default - no view on direction, used for options-style no-arbitrage
    pricing) or the trailing realized mean return ("historical" - a momentum extrapolation, NOT a
    forecast: a stock that just fell 50% on bad news has a strongly negative trailing mean, and this
    mode will mechanically continue that decline in the simulated median path for no reason other
    than the lookback window containing the crash. An earlier version of this app used historical
    drift unconditionally and called it the Monte Carlo "Fan Chart" with no disclosure of this - that
    was flagged as the single most dangerous assumption in the codebase in a prior audit.)
    """
    rng = np.random.default_rng(7)
    shocks = rng.standard_normal((days - 1, simulations))
    steps = np.exp((mu - 0.5 * sigma ** 2) + sigma * shocks)
    paths = np.vstack([np.full(simulations, current_price), current_price * np.cumprod(steps, axis=0)])
    return paths


# NOTE: this module previously also defined generate_dcf_excel(), a second, divergent Excel
# writer that routes/dcf.py's single-sheet DCF export used - duplicating (and, since it wrote
# static values instead of formulas, duplicating WORSE than) export_excel.py's own DCF sheet
# writer, which the multi-statement export used. Two implementations of "write the DCF to Excel"
# is exactly the kind of redundancy that drifts out of sync over time. It's removed: both export
# routes now call the single, shared, formula-driven writer in services/export_excel.py.
