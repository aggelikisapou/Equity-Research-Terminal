import io

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import StreamingResponse

from app.models.schemas import DcfResult
from app.services.market_data import fetch_info
from app.services.export_excel import generate_export_workbook
from app.services.valuation import calculate_interactive_dcf, dcf_inputs

router = APIRouter(prefix="/api/dcf", tags=["dcf"])


def _num(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


def _resolve(ticker: str):
    ticker = ticker.strip().upper()
    info = fetch_info(ticker)
    if not info:
        raise HTTPException(status_code=404, detail=f"Could not find data for '{ticker}'.")
    current_price = _num(info.get("currentPrice")) or _num(info.get("regularMarketPrice")) or 0.0
    return ticker, info, current_price


@router.get("/{ticker}", response_model=DcfResult)
def get_dcf(ticker: str,
            wacc_pct: float = Query(8.5, ge=4.0, le=16.0, description="WACC, in percent"),
            term_g_pct: float = Query(2.5, ge=0.5, le=5.0, description="Terminal growth, in percent"),
            margin_pct: float = Query(15.0, ge=1.0, le=60.0, description="Target operating margin, in percent")):
    ticker, info, current_price = _resolve(ticker)
    _, base_margin, _, _ = dcf_inputs(ticker, info, current_price)

    (intrinsic_val, cash_flows, pv_cf, pv_tv, terminal_value,
     eff_wacc, tv_share_pct, basis) = calculate_interactive_dcf(
        ticker, info, current_price, wacc=wacc_pct / 100, terminal_g=term_g_pct / 100, target_margin=margin_pct / 100)
    upside_pct = ((intrinsic_val - current_price) / current_price * 100) if current_price else 0.0

    return DcfResult(
        wacc=wacc_pct, effectiveWacc=round(eff_wacc * 100, 3),
        waccWasClamped=abs(eff_wacc - wacc_pct / 100) > 1e-9,
        terminalGrowth=term_g_pct, operatingMargin=margin_pct,
        intrinsicValue=intrinsic_val, currentPrice=current_price, upsidePct=upside_pct,
        cashFlows=cash_flows, cashFlowBasis=basis,
        pvCashFlows=pv_cf, pvTerminalValue=pv_tv, terminalValue=terminal_value,
        terminalValueSharePct=round(tv_share_pct, 1) if tv_share_pct is not None else 0.0,
        defaultMargin=round(min(60.0, max(1.0, base_margin * 100)), 1),
    )


@router.get("/{ticker}/export")
def export_dcf_excel(ticker: str,
                     wacc_pct: float = Query(8.5, ge=4.0, le=16.0),
                     term_g_pct: float = Query(2.5, ge=0.5, le=5.0),
                     margin_pct: float = Query(15.0, ge=1.0, le=60.0)):
    ticker, info, current_price = _resolve(ticker)
    # Both DCF export entry points (this single-sheet one, and /api/export's multi-statement one)
    # now call the SAME writer in services/export_excel.py - an earlier version of this route had
    # its own separate, divergent Excel generator (services/valuation.py::generate_dcf_excel),
    # which wrote static values instead of formulas and had drifted out of sync with the real
    # multi-sheet export's DCF sheet. One implementation, not two.
    xlsx_bytes = generate_export_workbook(ticker, ["dcf"], info, current_price,
                                          wacc=wacc_pct / 100, term_g=term_g_pct / 100, margin=margin_pct / 100)
    filename = f"{ticker}_DCF_Model.xlsx"
    return StreamingResponse(
        io.BytesIO(xlsx_bytes),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
