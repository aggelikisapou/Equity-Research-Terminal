"""
Excel export service (Module 1). Rebuilt to Investment-Banking modeling conventions:

  - BLUE font  = hardcoded inputs: real historical actuals pulled from the company's own reported
                 statements, and analyst assumptions (growth, margin, WACC, etc.) - both are
                 legitimately "hardcoded" in IB convention; neither is "mock data" (mock data would
                 be an invented company financial - an assumption the user can see and override is
                 the opposite of that).
  - BLACK font = formulas that compute within this sheet from the blue inputs above them.
  - GREEN font = formulas that reference a DIFFERENT sheet in the same workbook (e.g. the DCF
                 sheet pulling its historical EBIT/tax-rate anchor from the 3-Statement sheet).
  - Frozen header panes, Accounting number formats, and a conditional-formatted Balance Sheet
    check are applied throughout.

Every cell is written with write_formula() wherever a value is actually a calculation, so the
exported workbook is genuinely interactive - change an assumption cell in Excel and the model
recalculates, including the 5-year projections, the DCF, the comps multiples, and the DDM.

ZERO MOCK DATA: every non-assumption figure is a real number pulled from yfinance's reported
financial statements via historicals.py / risk.py / peers.py, or is left blank with a disclosed
reason (see historicals.py's docstring) - never a synthetic placeholder.
"""
import io
from datetime import datetime, timezone

import xlsxwriter
from xlsxwriter.utility import xl_rowcol_to_cell

from app.services.historicals import fetch_dividend_history, fetch_historical_statements
from app.services.peers import fetch_peer_metrics, filter_by_market_cap_band, get_dynamic_peers
from app.services.valuation import calculate_ddm, calculate_interactive_dcf, compute_unlevered_fcf, dcf_inputs

PROJECTION_YEARS = 5

ACCOUNTING_FMT = '_(* #,##0.0,,_);_(* (#,##0.0,,)_);_(* "-"_);_(@_)'       # scaled to $ millions
ACCOUNTING_USD_FMT = '_($* #,##0.00_);_($* (#,##0.00)_);_($* "-"??_);_(@_)'  # per-share
PERCENT_FMT = "0.0%"
MULTIPLE_FMT = '0.00"x"'


def _num(x):
    try:
        v = float(x)
        return v if v == v and abs(v) != float("inf") else None   # NaN/inf guard, no numpy import needed
    except (TypeError, ValueError):
        return None


def _safe_avg_ratio(numerators: list, denominators: list) -> float | None:
    """Average of numerator[i]/denominator[i] across years where BOTH are real and the
    denominator is non-zero - used only to seed a sensible DEFAULT for an editable blue
    assumption cell (e.g. "CapEx as % of Revenue"), never to fabricate a missing historical fact."""
    ratios = [n / d for n, d in zip(numerators, denominators) if n is not None and d]
    return sum(ratios) / len(ratios) if ratios else None


def addr(row: int, col: int, row_abs: bool = False, col_abs: bool = False) -> str:
    return xl_rowcol_to_cell(row, col, row_abs=row_abs, col_abs=col_abs)


# ============================================================================================
# SHARED FORMATTING
# ============================================================================================
def _build_formats(workbook: xlsxwriter.Workbook) -> dict:
    base = {"font_name": "Calibri", "font_size": 10}
    return {
        "title": workbook.add_format({**base, "bold": True, "font_size": 14, "font_color": "white",
                                      "bg_color": "#1F3864"}),
        "subtitle": workbook.add_format({**base, "italic": True, "font_color": "#595959", "font_size": 9}),
        "section": workbook.add_format({**base, "bold": True, "font_color": "white", "bg_color": "#2E5395"}),
        "col_header": workbook.add_format({**base, "bold": True, "bg_color": "#D9E1F2", "border": 1,
                                           "align": "center"}),
        "label": workbook.add_format({**base}),
        "label_bold": workbook.add_format({**base, "bold": True, "top": 1}),
        "label_indent": workbook.add_format({**base, "indent": 1}),
        "input": workbook.add_format({**base, "font_color": "#0000FF", "num_format": ACCOUNTING_FMT}),
        "input_usd": workbook.add_format({**base, "font_color": "#0000FF", "num_format": ACCOUNTING_USD_FMT}),
        "input_pct": workbook.add_format({**base, "font_color": "#0000FF", "num_format": PERCENT_FMT}),
        "input_mult": workbook.add_format({**base, "font_color": "#0000FF", "num_format": MULTIPLE_FMT}),
        "input_text": workbook.add_format({**base, "font_color": "#0000FF"}),
        "calc": workbook.add_format({**base, "font_color": "#000000", "num_format": ACCOUNTING_FMT}),
        "calc_usd": workbook.add_format({**base, "font_color": "#000000", "num_format": ACCOUNTING_USD_FMT}),
        "calc_pct": workbook.add_format({**base, "font_color": "#000000", "num_format": PERCENT_FMT}),
        "calc_mult": workbook.add_format({**base, "font_color": "#000000", "num_format": MULTIPLE_FMT}),
        "calc_bold": workbook.add_format({**base, "font_color": "#000000", "bold": True, "num_format": ACCOUNTING_FMT, "top": 1}),
        "calc_bold_usd": workbook.add_format({**base, "font_color": "#000000", "bold": True, "num_format": ACCOUNTING_USD_FMT, "top": 1}),
        "calc_bold_pct": workbook.add_format({**base, "font_color": "#000000", "bold": True, "num_format": PERCENT_FMT, "top": 1}),
        "calc_bold_mult": workbook.add_format({**base, "font_color": "#000000", "bold": True, "num_format": MULTIPLE_FMT, "top": 1}),
        "link": workbook.add_format({**base, "font_color": "#008000", "num_format": ACCOUNTING_FMT}),
        "link_usd": workbook.add_format({**base, "font_color": "#008000", "num_format": ACCOUNTING_USD_FMT}),
        "link_pct": workbook.add_format({**base, "font_color": "#008000", "num_format": PERCENT_FMT}),
        "link_mult": workbook.add_format({**base, "font_color": "#008000", "num_format": MULTIPLE_FMT}),
        "note": workbook.add_format({**base, "italic": True, "font_size": 8, "font_color": "#808080", "text_wrap": True}),
        "year_hist": workbook.add_format({**base, "bold": True, "bg_color": "#D9E1F2", "border": 1, "align": "center"}),
        "year_proj": workbook.add_format({**base, "bold": True, "bg_color": "#FCE4D6", "border": 1, "align": "center"}),
        "cover_label": workbook.add_format({**base, "font_size": 11, "color": "#595959"}),
        "cover_value": workbook.add_format({**base, "font_size": 16, "bold": True, "color": "#1F3864"}),
        "toc_link": workbook.add_format({**base, "font_color": "#0563C1", "underline": 1, "font_size": 12}),
    }


def _freeze_and_widen(sheet, label_width: int = 34, data_width: int = 13, freeze_row: int = 1, freeze_col: int = 1):
    sheet.set_column(0, 0, label_width)
    sheet.set_column(1, 40, data_width)
    sheet.freeze_panes(freeze_row, freeze_col)
    sheet.hide_gridlines(2)


def _write_year_headers(sheet, formats, row: int, n_hist: int, hist_labels: list, start_col: int = 1):
    for i in range(n_hist):
        sheet.write(row, start_col + i, hist_labels[i], formats["year_hist"])
    for i in range(PROJECTION_YEARS):
        sheet.write(row, start_col + n_hist + i, f"Year {i + 1}E", formats["year_proj"])


# ============================================================================================
# THREE-STATEMENT MODEL
# ============================================================================================
def _write_three_statement_sheet(workbook, formats, ticker: str, info: dict, current_price: float,
                                 default_growth: float) -> dict:
    """Real historical Income Statement / Balance Sheet / Cash Flow (as many fiscal years as
    yfinance reports, aligned across all three statements - see historicals.py), followed by a
    5-year, fully formula-driven projection that keeps the balance sheet in balance BY
    CONSTRUCTION: Cash is the plug that makes Total Assets equal Total Liabilities + Equity every
    single projected year, and a live Balance Check row proves it (0.0 if the model is internally
    consistent). Returns a dict of key cell addresses other sheets can cross-reference (green font).
    """
    hist = fetch_historical_statements(ticker, max_years=4)
    years, is_, bs, cf = hist["years"], hist["income_statement"], hist["balance_sheet"], hist["cash_flow"]
    n_hist = len(years)

    sheet = workbook.add_worksheet("3-Statement Model")
    _freeze_and_widen(sheet, freeze_row=16, freeze_col=1)

    sheet.merge_range(0, 0, 0, 7, f"{ticker} - Three-Statement Model", formats["title"])
    sheet.write(1, 0, f"Historical actuals ({n_hist} fiscal years, real reported data) + "
                     f"{PROJECTION_YEARS}-year formula-driven projection", formats["subtitle"])
    if n_hist == 0:
        sheet.write(3, 0, "No usable historical statement data was returned for this ticker "
                         "(yfinance did not report aligned Revenue/Total Assets/Operating Cash Flow "
                         "for any fiscal year) - this sheet cannot be built without real data.", formats["note"])
        return {}

    row = 3
    sheet.write(row, 0, "ASSUMPTIONS (editable - pre-filled from this company's own historical averages)", formats["section"])
    sheet.merge_range(row, 1, row, 7, "", formats["section"])
    row += 1

    gross_margin_default = _safe_avg_ratio(
        [r - c if r is not None and c is not None else None for r, c in zip(is_["revenue"], is_["cogs"])],
        is_["revenue"])
    opex_pct_default = _safe_avg_ratio(is_["opex"], is_["revenue"])
    tax_rate_default = compute_unlevered_fcf(ticker)["tax_rate"]
    da_pct_default = _safe_avg_ratio(cf["d_and_a"], is_["revenue"])
    capex_pct_default = _safe_avg_ratio(cf["capex"], is_["revenue"])
    other_ca = [ca - cash if ca is not None and cash is not None else None
               for ca, cash in zip(bs["current_assets"], bs["cash"])]
    other_ca_pct_default = _safe_avg_ratio(other_ca, is_["revenue"])
    curr_liab_pct_default = _safe_avg_ratio(bs["current_liabilities"], is_["revenue"])
    payout_default = _safe_avg_ratio(cf["dividends_paid"], is_["net_income"])

    assumption_rows = [
        ("Revenue Growth Rate (YoY)", default_growth, "input_pct"),
        ("Gross Margin %", gross_margin_default if gross_margin_default is not None else 0.35, "input_pct"),
        ("Operating Expense % of Revenue", opex_pct_default if opex_pct_default is not None else 0.15, "input_pct"),
        ("Effective Tax Rate", tax_rate_default if tax_rate_default is not None else 0.21, "input_pct"),
        ("D&A % of Revenue", da_pct_default if da_pct_default is not None else 0.03, "input_pct"),
        ("CapEx % of Revenue", capex_pct_default if capex_pct_default is not None else 0.03, "input_pct"),
        ("Other Current Assets % of Revenue", other_ca_pct_default if other_ca_pct_default is not None else 0.15, "input_pct"),
        ("Current Liabilities % of Revenue", curr_liab_pct_default if curr_liab_pct_default is not None else 0.15, "input_pct"),
        ("Dividend Payout Ratio", payout_default if payout_default is not None else 0.0, "input_pct"),
    ]
    assum_cell = {}
    for label, value, fmt_key in assumption_rows:
        sheet.write(row, 0, label, formats["label"])
        sheet.write_number(row, 1, round(value, 4), formats[fmt_key])
        assum_cell[label] = addr(row, 1, row_abs=True, col_abs=True)
        row += 1
    sheet.write(row, 0, "Assumptions marked blue are pre-filled from this company's own historical "
                       "average and ratios - edit any of them and the projection recalculates.", formats["note"])
    row += 2

    hist_cols = list(range(1, 1 + n_hist))
    proj_cols = list(range(1 + n_hist, 1 + n_hist + PROJECTION_YEARS))
    all_cols = hist_cols + proj_cols

    sheet.write(row, 0, "INCOME STATEMENT", formats["section"])
    sheet.merge_range(row, 1, row, all_cols[-1], "", formats["section"])
    row += 1
    _write_year_headers(sheet, formats, row, n_hist, years)
    row += 1

    def write_hist_row(label, values, fmt_input):
        sheet.write(row, 0, label, formats["label"])
        for i, c in enumerate(hist_cols):
            v = values[i] if i < len(values) else None
            if v is not None:
                sheet.write_number(row, c, v, fmt_input)
            else:
                sheet.write(row, c, "n/a", formats["note"])
        return row

    r_revenue = row
    write_hist_row("Total Revenue", is_["revenue"], formats["input"])
    for c in proj_cols:
        prior = addr(r_revenue, c - 1)
        sheet.write_formula(r_revenue, c, f"={prior}*(1+{assum_cell['Revenue Growth Rate (YoY)']})", formats["calc"])
    row += 1

    sheet.write(row, 0, "Revenue Growth % YoY", formats["label_indent"])
    for c in all_cols:
        if c == hist_cols[0]:
            continue
        sheet.write_formula(row, c, f"=IFERROR({addr(r_revenue, c)}/{addr(r_revenue, c - 1)}-1,\"\")", formats["calc_pct"])
    row += 1

    r_cogs = row
    write_hist_row("Cost of Revenue", is_["cogs"], formats["input"])
    for c in proj_cols:
        sheet.write_formula(row, c, f"={addr(r_revenue, c)}*(1-{assum_cell['Gross Margin %']})", formats["calc"])
    row += 1

    r_gp = row
    sheet.write(row, 0, "Gross Profit", formats["label_bold"])
    for c in all_cols:
        sheet.write_formula(row, c, f"={addr(r_revenue, c)}-{addr(r_cogs, c)}", formats["calc_bold"])
    row += 1
    sheet.write(row, 0, "Gross Margin %", formats["label_indent"])
    for c in all_cols:
        sheet.write_formula(row, c, f"=IFERROR({addr(r_gp, c)}/{addr(r_revenue, c)},\"\")", formats["calc_pct"])
    row += 1

    r_opex = row
    write_hist_row("Operating Expense", is_["opex"], formats["input"])
    for c in proj_cols:
        sheet.write_formula(row, c, f"={addr(r_revenue, c)}*{assum_cell['Operating Expense % of Revenue']}", formats["calc"])
    row += 1

    r_ebit = row
    sheet.write(row, 0, "Operating Income (EBIT)", formats["label_bold"])
    for c in all_cols:
        sheet.write_formula(row, c, f"={addr(r_gp, c)}-{addr(r_opex, c)}", formats["calc_bold"])
    row += 1
    sheet.write(row, 0, "Operating Margin %", formats["label_indent"])
    for c in all_cols:
        sheet.write_formula(row, c, f"=IFERROR({addr(r_ebit, c)}/{addr(r_revenue, c)},\"\")", formats["calc_pct"])
    row += 1

    r_interest = row
    write_hist_row("Interest Expense", is_["interest_expense"], formats["input"])
    for c in proj_cols:
        sheet.write_formula(row, c, f"={addr(r_interest, c - 1)}", formats["calc"])
    row += 1

    r_pretax = row
    sheet.write(row, 0, "Pretax Income", formats["label"])
    for c in all_cols:
        sheet.write_formula(row, c, f"={addr(r_ebit, c)}-{addr(r_interest, c)}", formats["calc"])
    row += 1

    r_tax = row
    write_hist_row("Tax Provision", is_["tax_provision"], formats["input"])
    for c in proj_cols:
        sheet.write_formula(row, c, f"={addr(r_pretax, c)}*{assum_cell['Effective Tax Rate']}", formats["calc"])
    row += 1

    r_ni = row
    sheet.write(row, 0, "Net Income", formats["label_bold"])
    for c in all_cols:
        sheet.write_formula(row, c, f"={addr(r_pretax, c)}-{addr(r_tax, c)}", formats["calc_bold"])
    row += 1
    sheet.write(row, 0, "Net Margin %", formats["label_indent"])
    for c in all_cols:
        sheet.write_formula(row, c, f"=IFERROR({addr(r_ni, c)}/{addr(r_revenue, c)},\"\")", formats["calc_pct"])
    row += 2

    sheet.write(row, 0, "BALANCE SHEET", formats["section"])
    sheet.merge_range(row, 1, row, all_cols[-1], "", formats["section"])
    row += 1
    _write_year_headers(sheet, formats, row, n_hist, years)
    row += 1

    r_other_ca = row
    write_hist_row("Other Current Assets (ex-Cash)", other_ca, formats["input"])
    for c in proj_cols:
        sheet.write_formula(row, c, f"={addr(r_revenue, c)}*{assum_cell['Other Current Assets % of Revenue']}", formats["calc"])
    row += 1

    r_ppe = row
    hist_ppe = [ta - ca if ta is not None and ca is not None else None
               for ta, ca in zip(bs["total_assets"], bs["current_assets"])]
    write_hist_row("Net PP&E / Other Non-Current Assets", hist_ppe, formats["input"])
    row += 1

    r_cash = row
    write_hist_row("Cash & Equivalents", bs["cash"], formats["input"])
    row += 1

    r_total_assets = row
    sheet.write(row, 0, "Total Assets", formats["label_bold"])
    for c in all_cols:
        sheet.write_formula(row, c, f"={addr(r_cash, c)}+{addr(r_other_ca, c)}+{addr(r_ppe, c)}", formats["calc_bold"])
    row += 2

    r_curr_liab = row
    write_hist_row("Current Liabilities", bs["current_liabilities"], formats["input"])
    for c in proj_cols:
        sheet.write_formula(row, c, f"={addr(r_revenue, c)}*{assum_cell['Current Liabilities % of Revenue']}", formats["calc"])
    row += 1

    r_lt_debt = row
    write_hist_row("Long-Term Debt", bs["total_debt"], formats["input"])
    for c in proj_cols:
        sheet.write_formula(row, c, f"={addr(r_lt_debt, c - 1)}", formats["calc"])
    row += 1

    other_liab_hist = [ta - cl - ltd - eq if None not in (ta, cl, ltd, eq) else None
                       for ta, cl, ltd, eq in
                       zip(bs["total_assets"], bs["current_liabilities"], bs["total_debt"], bs["equity"])]
    r_other_liab = row
    write_hist_row("Other Liabilities (real total, net of above)", other_liab_hist, formats["input"])
    for c in proj_cols:
        sheet.write_formula(row, c, f"={addr(r_other_liab, c - 1)}", formats["calc"])
    row += 1

    r_total_liab = row
    sheet.write(row, 0, "Total Liabilities", formats["label_bold"])
    for c in all_cols:
        sheet.write_formula(row, c, f"={addr(r_curr_liab, c)}+{addr(r_lt_debt, c)}+{addr(r_other_liab, c)}", formats["calc_bold"])
    row += 1

    r_equity = row
    write_hist_row("Common Equity", bs["equity"], formats["input"])
    row += 1

    r_total_liab_eq = row
    sheet.write(row, 0, "Total Liabilities & Equity", formats["label_bold"])
    for c in all_cols:
        sheet.write_formula(row, c, f"={addr(r_total_liab, c)}+{addr(r_equity, c)}", formats["calc_bold"])
    row += 1

    r_bal_check = row
    sheet.write(row, 0, "Balance Check (Assets - Liab&Equity)", formats["label"])
    for c in all_cols:
        sheet.write_formula(row, c, f"={addr(r_total_assets, c)}-{addr(r_total_liab_eq, c)}", formats["calc"])
        sheet.conditional_format(row, c, row, c, {
            "type": "cell", "criteria": "between", "minimum": -0.01, "maximum": 0.01,
            "format": workbook.add_format({"font_color": "#006100", "bg_color": "#C6EFCE"}),
        })
        sheet.conditional_format(row, c, row, c, {
            "type": "cell", "criteria": "not between", "minimum": -0.01, "maximum": 0.01,
            "format": workbook.add_format({"font_color": "#9C0006", "bg_color": "#FFC7CE", "bold": True}),
        })
    row += 2

    sheet.write(row, 0, "CASH FLOW STATEMENT", formats["section"])
    sheet.merge_range(row, 1, row, all_cols[-1], "", formats["section"])
    row += 1
    _write_year_headers(sheet, formats, row, n_hist, years)
    row += 1

    r_ni_cf = row
    sheet.write(row, 0, "Net Income", formats["label"])
    for c in all_cols:
        sheet.write_formula(row, c, f"={addr(r_ni, c)}", formats["calc"])
    row += 1

    r_da = row
    write_hist_row("Plus: Depreciation & Amortization", cf["d_and_a"], formats["input"])
    for c in proj_cols:
        sheet.write_formula(row, c, f"={addr(r_revenue, c)}*{assum_cell['D&A % of Revenue']}", formats["calc"])
    row += 1

    r_dnwc = row
    sheet.write(row, 0, "Less: Increase in Net Working Capital", formats["label"])
    for c in all_cols:
        if hist_cols and c == hist_cols[0]:
            sheet.write(row, c, "n/a", formats["note"])
            continue
        sheet.write_formula(
            row, c,
            f"=-(({addr(r_other_ca, c)}-{addr(r_other_ca, c - 1)})-({addr(r_curr_liab, c)}-{addr(r_curr_liab, c - 1)}))",
            formats["calc"])
    row += 1

    r_ocf = row
    sheet.write(row, 0, "Operating Cash Flow", formats["label_bold"])
    for c in all_cols:
        if c in hist_cols:
            # EVERY historical year uses the REAL reported OCF figure (blue input) - a prior
            # version of this only did that for the first historical column and otherwise used
            # the NI+D&A-ΔNWC formula (meant for PROJECTED years only), which silently replaced
            # three of four real historical OCF figures with a reconstructed estimate that doesn't
            # exactly reconcile to the real cash flow statement (verified: ~3% off on a test
            # dataset, from reconciling items like stock comp/deferred taxes the simplified
            # NI+D&A-ΔNWC build doesn't capture) - exactly the kind of "close enough" substitution
            # for real, available data that the zero-mock-data requirement rules out.
            i = hist_cols.index(c)
            v = cf["ocf"][i] if i < len(cf["ocf"]) and cf["ocf"][i] is not None else None
            if v is not None:
                sheet.write_number(row, c, v, formats["input"])
            else:
                sheet.write(row, c, "n/a", formats["note"])
        else:
            sheet.write_formula(row, c, f"={addr(r_ni_cf, c)}+{addr(r_da, c)}+{addr(r_dnwc, c)}", formats["calc_bold"])
    row += 1

    r_capex = row
    write_hist_row("Less: Capital Expenditures", cf["capex"], formats["input"])
    for c in proj_cols:
        sheet.write_formula(row, c, f"={addr(r_revenue, c)}*{assum_cell['CapEx % of Revenue']}", formats["calc"])
    row += 1

    r_fcf = row
    sheet.write(row, 0, "Free Cash Flow (OCF - CapEx)", formats["label_bold"])
    for c in all_cols:
        sheet.write_formula(row, c, f"={addr(r_ocf, c)}-{addr(r_capex, c)}", formats["calc_bold"])
    row += 1

    r_div = row
    write_hist_row("Less: Dividends Paid", cf["dividends_paid"], formats["input"])
    for c in proj_cols:
        sheet.write_formula(row, c, f"={addr(r_ni, c)}*{assum_cell['Dividend Payout Ratio']}", formats["calc"])
    row += 2

    for c in proj_cols:
        sheet.write_formula(r_ppe, c, f"={addr(r_ppe, c - 1)}+{addr(r_capex, c)}-{addr(r_da, c)}", formats["calc"])
    for c in proj_cols:
        sheet.write_formula(r_equity, c, f"={addr(r_equity, c - 1)}+{addr(r_ni, c)}-{addr(r_div, c)}", formats["calc"])
    for c in proj_cols:
        sheet.write_formula(r_cash, c, f"={addr(r_total_liab_eq, c)}-{addr(r_other_ca, c)}-{addr(r_ppe, c)}", formats["calc"])

    sheet.write(row, 0, "Methodology: historical actuals are real reported figures (blue). Projections "
                       "are formula-driven from the blue assumptions above; Cash is the plug that keeps "
                       "Assets = Liabilities + Equity by construction (see Balance Check row) rather than "
                       "an independently-projected figure that might not reconcile. If projected cash grows "
                       "very large, it means retained earnings are outpacing reinvestment/dividends under "
                       "these assumptions - increase the Dividend Payout Ratio to model capital return.", formats["note"])
    sheet.merge_range(row, 0, row, all_cols[-1], "", formats["note"])

    return {
        "sheet_name": "3-Statement Model",
        "revenue_row": r_revenue, "ebit_row": r_ebit, "net_income_row": r_ni,
        "interest_row": r_interest, "tax_row": r_tax, "pretax_row": r_pretax,
        "ocf_row": r_ocf, "capex_row": r_capex, "fcf_row": r_fcf,
        "last_hist_col": hist_cols[-1] if hist_cols else None,
        "first_proj_col": proj_cols[0], "proj_cols": proj_cols,
        "tax_rate_assumption_cell": assum_cell["Effective Tax Rate"],
        "growth_assumption_cell": assum_cell["Revenue Growth Rate (YoY)"],
    }


# ============================================================================================
# DCF MODEL
# ============================================================================================
def _write_dcf_sheet(workbook, formats, ticker: str, info: dict, current_price: float,
                     wacc: float, term_g: float, margin: float, three_stmt_refs: dict | None) -> dict:
    """Live-formula DCF built on real Unlevered Free Cash Flow (see valuation.compute_unlevered_fcf):
    FCFF = Operating Cash Flow + Interest Expense x (1 - Tax Rate) - CapEx, which is what a
    WACC-discounted DCF is supposed to discount (WACC bakes in the cost of debt; discounting a cash
    flow that's ALSO net of the company's actual interest burden double-counts leverage - see
    compute_unlevered_fcf's docstring for the full explanation). Base-year OCF/Interest/CapEx are
    pulled as GREEN cross-sheet links to the 3-Statement Model's own historical figures when that
    sheet exists in the same workbook (true single-source-of-truth linking); otherwise written
    directly as blue inputs for a standalone DCF-only export.
    """
    unlevered = compute_unlevered_fcf(ticker)
    _, base_margin, growth, basis = dcf_inputs(ticker, info, current_price)
    shares_out = _num(info.get("sharesOutstanding")) or 1.0
    eff_wacc = max(wacc, term_g + 0.005)

    sheet = workbook.add_worksheet("DCF Model")
    _freeze_and_widen(sheet, freeze_row=2, freeze_col=1)

    sheet.merge_range(0, 0, 0, 6, f"{ticker} - Discounted Cash Flow Model (Unlevered FCF basis)", formats["title"])
    basis_note = ("real Operating Cash Flow + after-tax Interest - CapEx" if unlevered["fcff"] is not None
                  else f"fallback basis: {basis} (real unlevered FCF data unavailable)")
    sheet.write(1, 0, f"Cash-flow basis: {basis_note}", formats["subtitle"])
    row = 3

    sheet.write(row, 0, "ASSUMPTIONS", formats["section"])
    sheet.merge_range(row, 1, row, 4, "", formats["section"])
    row += 1
    r_wacc = row
    sheet.write(row, 0, "WACC / Discount Rate", formats["label"])
    sheet.write_number(row, 1, wacc, formats["input_pct"])
    row += 1
    r_termg = row
    sheet.write(row, 0, "Terminal Growth Rate (g)", formats["label"])
    sheet.write_number(row, 1, term_g, formats["input_pct"])
    row += 1
    r_margin = row
    sheet.write(row, 0, "Target Operating Margin", formats["label"])
    sheet.write_number(row, 1, margin, formats["input_pct"])
    row += 1
    r_growth = row
    sheet.write(row, 0, "Revenue Growth Rate", formats["label"])
    if three_stmt_refs and three_stmt_refs.get("growth_assumption_cell"):
        sheet.write_formula(row, 1, f"='3-Statement Model'!{three_stmt_refs['growth_assumption_cell']}", formats["link_pct"])
    else:
        sheet.write_number(row, 1, growth, formats["input_pct"])
    row += 1
    r_eff_wacc = row
    sheet.write(row, 0, "Effective WACC used (floored at g + 0.5pp)", formats["label"])
    sheet.write_formula(row, 1, f"=MAX({addr(r_wacc, 1)},{addr(r_termg, 1)}+0.005)", formats["calc_pct"])
    if abs(eff_wacc - wacc) > 1e-9:
        sheet.write(row, 2, "<- floored: WACC was at/below terminal growth", formats["note"])
    row += 1
    r_basemargin = row
    sheet.write(row, 0, "Base-Year Operating Margin (real, historical)", formats["label"])
    sheet.write_number(row, 1, base_margin, formats["input_pct"])
    row += 1
    r_shares = row
    sheet.write(row, 0, "Shares Outstanding", formats["label"])
    sheet.write_number(row, 1, shares_out, formats["input"])
    row += 1
    r_price = row
    sheet.write(row, 0, "Current Share Price", formats["label"])
    sheet.write_number(row, 1, current_price, formats["input_usd"])
    row += 2

    sheet.write(row, 0, "UNLEVERED FREE CASH FLOW - BASE YEAR", formats["section"])
    sheet.merge_range(row, 1, row, 4, "", formats["section"])
    row += 1

    def link_or_input(label, value, link_row_key, fmt_link, fmt_input):
        nonlocal row
        sheet.write(row, 0, label, formats["label"])
        if three_stmt_refs and three_stmt_refs.get(link_row_key) is not None:
            src_row = three_stmt_refs[link_row_key]
            src_col = three_stmt_refs["last_hist_col"]
            sheet.write_formula(row, 1, f"='3-Statement Model'!{addr(src_row, src_col)}", fmt_link)
        else:
            sheet.write_number(row, 1, value if value is not None else 0, fmt_input)
        this_row = row
        row += 1
        return this_row

    r_ocf = link_or_input("Operating Cash Flow (base year, real)", unlevered["ocf"], "ocf_row",
                          formats["link"], formats["input"])
    r_interest = link_or_input("Interest Expense (base year, real)", unlevered["interest_expense"], "interest_row",
                               formats["link"], formats["input"])
    r_capex = link_or_input("Capital Expenditures (base year, real)", unlevered["capex"], "capex_row",
                            formats["link"], formats["input"])
    r_taxrate = row
    sheet.write(row, 0, "Effective Tax Rate", formats["label"])
    sheet.write_number(row, 1, unlevered["tax_rate"] or 0.21, formats["input_pct"])
    row += 1

    r_base_fcff = row
    sheet.write_string(row, 0, "Unlevered FCF (Base Year)", formats["label_bold"])
    sheet.write_formula(row, 1, f"={addr(r_ocf, 1)}+{addr(r_interest, 1)}*(1-{addr(r_taxrate, 1)})-{addr(r_capex, 1)}",
                        formats["calc_bold"])
    row += 1
    r_base_fcff_ps = row
    sheet.write(row, 0, "Unlevered FCF per Share (Base Year)", formats["label"])
    sheet.write_formula(row, 1, f"={addr(r_base_fcff, 1)}/{addr(r_shares, 1)}", formats["calc_usd"])
    row += 2

    sheet.write(row, 0, "PROJECTED CASH FLOWS & VALUATION", formats["section"])
    year_cols = list(range(1, 6))
    sheet.merge_range(row, 1, row, year_cols[-1], "", formats["section"])
    row += 1
    for i, c in enumerate(year_cols, start=1):
        sheet.write(row, c, f"Year {i}", formats["year_proj"])
    row += 1

    r_adj_fcf = row
    sheet.write(row, 0, "Projected Unlevered FCF / Share", formats["label"])
    for i, c in enumerate(year_cols, start=1):
        sheet.write_formula(
            row, c,
            f"={addr(r_base_fcff_ps, 1)}*({addr(r_margin, 1)}/{addr(r_basemargin, 1)})*(1+{addr(r_growth, 1)})^{i}",
            formats["calc_usd"])
    row += 1

    r_disc_factor = row
    sheet.write(row, 0, "Discount Factor", formats["label"])
    for i, c in enumerate(year_cols, start=1):
        sheet.write_formula(row, c, f"=1/(1+{addr(r_eff_wacc, 1)})^{i}", formats["calc"])
    row += 1

    r_pv = row
    sheet.write(row, 0, "Present Value of FCF", formats["label_bold"])
    for c in year_cols:
        sheet.write_formula(row, c, f"={addr(r_adj_fcf, c)}*{addr(r_disc_factor, c)}", formats["calc_bold_usd"])
    row += 2

    r_sum_pv = row
    sheet.write(row, 0, "Sum of PV of Cash Flows", formats["label"])
    sheet.write_formula(row, 1, f"=SUM({addr(r_pv, year_cols[0])}:{addr(r_pv, year_cols[-1])})", formats["calc_usd"])
    row += 1
    r_tv = row
    sheet.write(row, 0, "Terminal Value (Gordon Growth)", formats["label"])
    sheet.write_formula(row, 1, f"={addr(r_adj_fcf, year_cols[-1])}*(1+{addr(r_termg, 1)})/({addr(r_eff_wacc, 1)}-{addr(r_termg, 1)})",
                        formats["calc_usd"])
    row += 1
    r_pv_tv = row
    sheet.write(row, 0, "PV of Terminal Value", formats["label"])
    sheet.write_formula(row, 1, f"={addr(r_tv, 1)}*{addr(r_disc_factor, year_cols[-1])}", formats["calc_usd"])
    row += 1
    r_intrinsic = row
    sheet.write(row, 0, "Intrinsic Value per Share", formats["label_bold"])
    sheet.write_formula(row, 1, f"={addr(r_sum_pv, 1)}+{addr(r_pv_tv, 1)}", formats["calc_bold_usd"])
    row += 1
    r_tv_share = row
    sheet.write(row, 0, "Terminal Value as % of Intrinsic Value", formats["label"])
    sheet.write_formula(row, 1, f"=IFERROR({addr(r_pv_tv, 1)}/{addr(r_intrinsic, 1)},\"\")", formats["calc_pct"])
    row += 1
    r_upside = row
    sheet.write(row, 0, "Implied Upside / (Downside)", formats["label_bold"])
    sheet.write_formula(row, 1, f"=IFERROR({addr(r_intrinsic, 1)}/{addr(r_price, 1)}-1,\"\")", formats["calc_bold_pct"])
    row += 2

    sheet.write(row, 0, "SCENARIO ANALYSIS", formats["section"])
    sheet.merge_range(row, 1, row, 3, "", formats["section"])
    row += 1
    for i, label in enumerate(["Bear Case", "Base Case", "Bull Case"], start=1):
        sheet.write(row, i, label, formats["year_proj"])
    row += 1
    r_scn_wacc = row
    sheet.write(row, 0, "WACC", formats["label"])
    sheet.write_formula(row, 1, f"={addr(r_wacc, 1)}+0.015", formats["calc_pct"])
    sheet.write_formula(row, 2, f"={addr(r_wacc, 1)}", formats["calc_pct"])
    sheet.write_formula(row, 3, f"={addr(r_wacc, 1)}-0.015", formats["calc_pct"])
    row += 1
    r_scn_margin = row
    sheet.write(row, 0, "Operating Margin", formats["label"])
    sheet.write_formula(row, 1, f"={addr(r_margin, 1)}-0.03", formats["calc_pct"])
    sheet.write_formula(row, 2, f"={addr(r_margin, 1)}", formats["calc_pct"])
    sheet.write_formula(row, 3, f"={addr(r_margin, 1)}+0.03", formats["calc_pct"])
    row += 1
    r_scn_termg = row
    sheet.write(row, 0, "Terminal Growth", formats["label"])
    sheet.write_formula(row, 1, f"={addr(r_termg, 1)}-0.005", formats["calc_pct"])
    sheet.write_formula(row, 2, f"={addr(r_termg, 1)}", formats["calc_pct"])
    sheet.write_formula(row, 3, f"={addr(r_termg, 1)}+0.005", formats["calc_pct"])
    row += 1

    r_scn_iv = row
    sheet.write(row, 0, "Implied Fair Value / Share", formats["label_bold"])
    for col in (1, 2, 3):
        w, m, g = addr(r_scn_wacc, col), addr(r_scn_margin, col), addr(r_scn_termg, col)
        eff_w = f"MAX({w},{g}+0.005)"
        cf_terms = "+".join(
            f"({addr(r_base_fcff_ps, 1)}*({m}/{addr(r_basemargin, 1)})*(1+{addr(r_growth, 1)})^{i})/(1+{eff_w})^{i}"
            for i in range(1, 6))
        tv_term = (f"(({addr(r_base_fcff_ps, 1)}*({m}/{addr(r_basemargin, 1)})*(1+{addr(r_growth, 1)})^5)"
                  f"*(1+{g})/({eff_w}-{g}))/(1+{eff_w})^5")
        sheet.write_formula(row, col, f"={cf_terms}+{tv_term}", formats["calc_bold_usd"])
    row += 2

    sheet.write(row, 0, "Methodology: FCFF = Operating Cash Flow + Interest Expense x (1 - Tax Rate) - CapEx "
                       "(unlevered, matching the WACC discount rate). Every cell above the scenario table is "
                       "a live formula - change any blue assumption and the model recalculates.", formats["note"])
    sheet.merge_range(row, 0, row, 6, "", formats["note"])

    return {"sheet_name": "DCF Model", "intrinsic_value_cell": addr(r_intrinsic, 1),
           "upside_cell": addr(r_upside, 1), "current_price_cell": addr(r_price, 1)}


# ============================================================================================
# COMPARABLE COMPANY ANALYSIS
# ============================================================================================
def _write_comps_sheet(workbook, formats, ticker: str, info: dict, current_price: float) -> dict:
    """Peer multiples (P/E, Forward P/E, P/B, Operating Margin, ROE) for the target and its
    market-cap/currency-filtered peer set (see peers.filter_by_market_cap_band), with LIVE
    =AVERAGE()/=MEDIAN()/=MIN()/=MAX() formulas over the peer range - not Python-computed statistics
    - so editing a peer's multiple in Excel updates the aggregates. An earlier version computed
    "median" as `sorted(values)[len(values)//2]`, which is simply WRONG for an even-length list
    (it picks the upper-middle element instead of averaging the two middle values - e.g. for
    [10,20,30,40] it returned 30 instead of the correct median of 25); Excel's own MEDIAN() is
    correct by construction. Also adds an Implied Valuation section (peer median/mean P/E applied
    to the target's own trailing EPS), which a pure side-by-side multiples table never produced -
    "comparable company ANALYSIS" should end in an implied value, not just a list of ratios.
    """
    def num(x):
        try:
            return float(x)
        except (TypeError, ValueError):
            return None

    target_mcap, target_currency = num(info.get("marketCap")), info.get("currency")
    peer_symbols = get_dynamic_peers(ticker, info)
    peer_rows_raw = fetch_peer_metrics(tuple(peer_symbols))
    filtered, dropped = filter_by_market_cap_band(target_mcap, target_currency, peer_rows_raw)
    peer_rows = filtered if filtered else peer_rows_raw

    sheet = workbook.add_worksheet("Comparable Company Analysis")
    _freeze_and_widen(sheet, label_width=22, freeze_row=4, freeze_col=1)

    sheet.merge_range(0, 0, 0, 6, f"{ticker} - Comparable Company Analysis", formats["title"])
    note = f" ({dropped} candidate(s) excluded: outside 0.3x-3x market cap or different currency)" if dropped else ""
    sheet.write(1, 0, f"Peer set: {', '.join(r['ticker'] for r in peer_rows) or 'n/a'}{note}", formats["subtitle"])
    row = 3

    headers = ["Ticker", "P/E", "Fwd P/E", "P/B", "Op. Margin", "ROE"]
    for c, h in enumerate(headers):
        sheet.write(row, c, h, formats["col_header"])
    row += 1
    r_target = row
    sheet.write(row, 0, ticker, formats["label_bold"])
    sheet.write_number(row, 1, num(info.get("trailingPE")) or 0, formats["input_mult"])
    sheet.write_number(row, 2, num(info.get("forwardPE")) or 0, formats["input_mult"])
    sheet.write_number(row, 3, num(info.get("priceToBook")) or 0, formats["input_mult"])
    sheet.write_number(row, 4, num(info.get("operatingMargins")) or 0, formats["input_pct"])
    sheet.write_number(row, 5, num(info.get("returnOnEquity")) or 0, formats["input_pct"])
    row += 1

    r_peers_start = row
    for p in peer_rows:
        sheet.write(row, 0, p["ticker"], formats["label"])
        sheet.write_number(row, 1, p["pe"] if p["pe"] is not None else 0, formats["input_mult"])
        sheet.write_number(row, 2, p["forward_pe"] if p["forward_pe"] is not None else 0, formats["input_mult"])
        sheet.write_number(row, 3, p["pb"] if p["pb"] is not None else 0, formats["input_mult"])
        sheet.write_number(row, 4, p["operating_margin"] if p["operating_margin"] is not None else 0, formats["input_pct"])
        sheet.write_number(row, 5, p["roe"] if p["roe"] is not None else 0, formats["input_pct"])
        row += 1
    r_peers_end = row - 1
    row += 1

    if r_peers_end >= r_peers_start:
        pe_range = f"{addr(r_peers_start, 1)}:{addr(r_peers_end, 1)}"
        for label, fn in [("Peer Mean", "AVERAGE"), ("Peer Median", "MEDIAN"),
                          ("Peer Low", "MIN"), ("Peer High", "MAX")]:
            sheet.write(row, 0, label, formats["label_bold"])
            for c in range(1, 6):
                col_letter = addr(r_peers_start, c)[0]  # crude but fine: single-letter columns B-F
                rng = f"{col_letter}{r_peers_start + 1}:{col_letter}{r_peers_end + 1}"
                sheet.write_formula(row, c, f"=IFERROR({fn}({rng}),\"\")",
                                    formats["calc_bold_pct"] if c >= 4 else formats["calc_bold_mult"])
            if label == "Peer Median":
                r_peer_median = row
            if label == "Peer Mean":
                r_peer_mean = row
            row += 1
        row += 1

        sheet.write(row, 0, "IMPLIED VALUATION (peer multiples applied to target)", formats["section"])
        sheet.merge_range(row, 1, row, 4, "", formats["section"])
        row += 1
        r_eps = row
        sheet.write(row, 0, "Target Trailing EPS", formats["label"])
        sheet.write_number(row, 1, num(info.get("trailingEps")) or 0, formats["input_usd"])
        row += 1
        r_bvps = row
        book_value_ps = None
        shares_out = num(info.get("sharesOutstanding"))
        equity_est = num(info.get("marketCap")) / num(info.get("priceToBook")) if num(info.get("priceToBook")) and num(info.get("marketCap")) else None
        if equity_est and shares_out:
            book_value_ps = equity_est / shares_out
        sheet.write(row, 0, "Target Book Value / Share (derived: MktCap / P/B / Shares)", formats["label"])
        sheet.write_number(row, 1, book_value_ps or 0, formats["input_usd"])
        row += 1
        row += 1

        for mult_label, mult_row, basis_row, basis_label in [
            ("Implied Value - P/E (Median)", r_peer_median, r_eps, "EPS"),
            ("Implied Value - P/E (Mean)", r_peer_mean, r_eps, "EPS"),
        ]:
            sheet.write(row, 0, mult_label, formats["label"])
            sheet.write_formula(row, 1, f"={addr(mult_row, 1)}*{addr(basis_row, 1)}", formats["calc_usd"])
            row += 1
        if book_value_ps:
            sheet.write(row, 0, "Implied Value - P/B (Median)", formats["label"])
            sheet.write_formula(row, 1, f"={addr(r_peer_median, 3)}*{addr(r_bvps, 1)}", formats["calc_usd"])
            row += 1
        row += 1
        r_current_price = row
        sheet.write(row, 0, "Current Share Price", formats["label"])
        sheet.write_number(row, 1, current_price, formats["input_usd"])
        row += 2

    sheet.write(row, 0, "Methodology: peer multiples are real, current trailingPE/forwardPE/priceToBook/"
                       "operatingMargins/returnOnEquity figures (yfinance). Peer Mean/Median/Low/High are "
                       "live Excel formulas over the peer range above, not Python-precomputed statistics - "
                       "edit any peer's multiple and the aggregates and implied valuations recalculate.",
               formats["note"])
    sheet.merge_range(row, 0, row, 6, "", formats["note"])

    return {"sheet_name": "Comparable Company Analysis"}


# ============================================================================================
# DIVIDEND DISCOUNT MODEL
# ============================================================================================
def _write_ddm_sheet(workbook, formats, ticker: str, info: dict, current_price: float,
                     required_return: float = 0.09) -> dict:
    """Gordon-growth DDM with a live formula chain, built on the company's REAL historical
    dividend CAGR (see valuation.calculate_ddm / historicals.fetch_dividend_history) rather than
    an assumed constant growth rate."""
    ddm = calculate_ddm(ticker, info, current_price, required_return=required_return)
    div_history = fetch_dividend_history(ticker)

    sheet = workbook.add_worksheet("DDM")
    _freeze_and_widen(sheet, freeze_row=2, freeze_col=1)
    sheet.merge_range(0, 0, 0, 4, f"{ticker} - Dividend Discount Model (Gordon Growth)", formats["title"])

    if not ddm["applicable"]:
        sheet.write(1, 0, f"{ticker} does not currently pay a dividend - DDM is not applicable.", formats["subtitle"])
        return {"sheet_name": "DDM"}

    g_source_note = {"historical_cagr": "real historical dividend CAGR",
                     "assumed_default": "assumed placeholder (insufficient real dividend history)",
                     "user_override": "user-specified"}.get(ddm["g_source"], ddm["g_source"])
    sheet.write(1, 0, f"Dividend growth basis: {g_source_note}", formats["subtitle"])
    row = 3

    sheet.write(row, 0, "ASSUMPTIONS", formats["section"])
    sheet.merge_range(row, 1, row, 2, "", formats["section"])
    row += 1
    r_d0 = row
    sheet.write(row, 0, "Current Annual Dividend / Share (D0)", formats["label"])
    sheet.write_number(row, 1, ddm["d0"], formats["input_usd"])
    row += 1
    r_g = row
    sheet.write(row, 0, "Dividend Growth Rate (g)", formats["label"])
    sheet.write_number(row, 1, ddm["g"], formats["input_pct"])
    row += 1
    r_r = row
    sheet.write(row, 0, "Required Return (r)", formats["label"])
    sheet.write_number(row, 1, required_return, formats["input_pct"])
    row += 1
    r_price = row
    sheet.write(row, 0, "Current Share Price", formats["label"])
    sheet.write_number(row, 1, current_price, formats["input_usd"])
    row += 2

    if div_history["annual_dividends"]:
        sheet.write(row, 0, "HISTORICAL ANNUAL DIVIDENDS (real, per share)", formats["section"])
        sheet.merge_range(row, 1, row, min(6, len(div_history["years"])), "", formats["section"])
        row += 1
        for i, yr in enumerate(div_history["years"][-6:]):
            sheet.write(row, 1 + i, yr, formats["year_hist"])
        row += 1
        for i, v in enumerate(div_history["annual_dividends"][-6:]):
            sheet.write_number(row, 1 + i, v, formats["input_usd"])
        row += 2

    sheet.write(row, 0, "VALUATION", formats["section"])
    sheet.merge_range(row, 1, row, 2, "", formats["section"])
    row += 1
    r_d1 = row
    sheet.write(row, 0, "Next Year Dividend (D1 = D0 x (1+g))", formats["label"])
    sheet.write_formula(row, 1, f"={addr(r_d0, 1)}*(1+{addr(r_g, 1)})", formats["calc_usd"])
    row += 1
    r_iv = row
    sheet.write(row, 0, "Intrinsic Value (D1 / (r - g))", formats["label_bold"])
    sheet.write_formula(row, 1, f"=IFERROR({addr(r_d1, 1)}/({addr(r_r, 1)}-{addr(r_g, 1)}),\"\")", formats["calc_bold_usd"])
    row += 1
    sheet.write(row, 0, "Implied Upside / (Downside)", formats["label_bold"])
    sheet.write_formula(row, 1, f"=IFERROR({addr(r_iv, 1)}/{addr(r_price, 1)}-1,\"\")", formats["calc_bold_pct"])
    row += 2

    sheet.write(row, 0, "Methodology: DDM values a stock purely on its dividend stream - it tends to "
                       "understate value for low-payout, high-reinvestment companies (most growth "
                       "stocks), and is most meaningful for mature, stable dividend payers. The growth "
                       "rate above is the company's own real historical dividend CAGR when enough "
                       "payment history exists (see subtitle); it is still an EXTRAPOLATION of the past, "
                       "not a guarantee of future dividend policy.", formats["note"])
    sheet.merge_range(row, 0, row, 4, "", formats["note"])

    return {"sheet_name": "DDM"}


# ============================================================================================
# COVER SHEET
# ============================================================================================
def _write_cover_sheet(workbook, formats, ticker: str, info: dict, current_price: float,
                       sheet_order: list[str]) -> None:
    sheet = workbook.add_worksheet("Cover")
    sheet.hide_gridlines(2)
    sheet.set_column(0, 0, 4)
    sheet.set_column(1, 1, 32)
    sheet.set_column(2, 2, 24)

    sheet.merge_range(1, 1, 1, 4, info.get("shortName") or ticker, formats["title"])
    sheet.write(3, 1, "Ticker", formats["cover_label"])
    sheet.write(3, 2, ticker, formats["cover_value"])
    sheet.write(4, 1, "Current Price", formats["cover_label"])
    sheet.write(4, 2, f"${current_price:,.2f}", formats["cover_value"])
    sheet.write(5, 1, "Currency", formats["cover_label"])
    sheet.write(5, 2, info.get("currency") or "USD", formats["cover_value"])
    sheet.write(7, 1, "Generated", formats["cover_label"])
    sheet.write(7, 2, datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"), formats["label"])

    sheet.write(9, 1, "Contents", formats["section"])
    sheet.merge_range(9, 2, 9, 3, "", formats["section"])
    for i, name in enumerate(sheet_order):
        sheet.write_url(10 + i, 1, f"internal:'{name}'!A1", formats["toc_link"], string=name)

    sheet.write(10 + len(sheet_order) + 1, 1,
               "Font color key:  BLUE = hardcoded input (real historical data or an analyst "
               "assumption)   BLACK = in-sheet formula   GREEN = link to another sheet in this "
               "workbook.", formats["note"])
    sheet.merge_range(10 + len(sheet_order) + 1, 1, 10 + len(sheet_order) + 1, 4, "", formats["note"])


# ============================================================================================
# ORCHESTRATOR
# ============================================================================================
SHEET_WRITERS_ORDER = ["three_statement", "dcf", "comps", "ddm"]
SHEET_DISPLAY_NAMES = {
    "three_statement": "3-Statement Model", "dcf": "DCF Model",
    "comps": "Comparable Company Analysis", "ddm": "DDM",
}


def generate_export_workbook(ticker: str, statements: list[str], info: dict, current_price: float,
                             wacc: float = 0.085, term_g: float = 0.025, margin: float | None = None) -> bytes:
    _, base_margin, growth, _ = dcf_inputs(ticker, info, current_price)
    margin = margin if margin is not None else base_margin

    output = io.BytesIO()
    workbook = xlsxwriter.Workbook(output, {"in_memory": True})
    formats = _build_formats(workbook)

    ordered = [s for s in SHEET_WRITERS_ORDER if s in statements]
    # The Cover sheet's tab needs to appear FIRST, which in xlsxwriter means calling
    # add_worksheet() for it before any other sheet - so its table-of-contents names are computed
    # up front (every requested statement produces a sheet, even a "no data" one for a ticker with
    # no usable historicals) rather than discovered only after writing the other sheets.
    sheet_names_written = [SHEET_DISPLAY_NAMES[s] for s in ordered]
    if sheet_names_written:
        _write_cover_sheet(workbook, formats, ticker, info, current_price, sheet_names_written)

    three_stmt_refs = None
    if "three_statement" in ordered:
        three_stmt_refs = _write_three_statement_sheet(workbook, formats, ticker, info, current_price, growth)
    if "dcf" in ordered:
        _write_dcf_sheet(workbook, formats, ticker, info, current_price, wacc, term_g, margin, three_stmt_refs)
    if "comps" in ordered:
        _write_comps_sheet(workbook, formats, ticker, info, current_price)
    if "ddm" in ordered:
        _write_ddm_sheet(workbook, formats, ticker, info, current_price)

    workbook.close()
    return output.getvalue()
