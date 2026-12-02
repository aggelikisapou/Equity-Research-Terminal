import io

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import StreamingResponse

from app.models.schemas import EXPORT_STATEMENTS
from app.services.export_excel import generate_export_workbook
from app.services.market_data import fetch_info

router = APIRouter(prefix="/api/export", tags=["export"])


def _num(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


@router.get("/{ticker}")
def export_statements(ticker: str,
                      statements: str = Query(..., description="Comma-separated: three_statement,dcf,comps,ddm"),
                      wacc_pct: float = Query(8.5, ge=4.0, le=16.0),
                      term_g_pct: float = Query(2.5, ge=0.5, le=5.0),
                      margin_pct: float | None = Query(None, ge=1.0, le=60.0)):
    ticker = ticker.strip().upper()
    info = fetch_info(ticker)
    if not info:
        raise HTTPException(status_code=404, detail=f"Could not find data for '{ticker}'.")

    requested = [s.strip() for s in statements.split(",") if s.strip()]
    valid = [s for s in requested if s in EXPORT_STATEMENTS]
    if not valid:
        raise HTTPException(status_code=400, detail=f"No valid statement types given. Choose from {EXPORT_STATEMENTS}.")

    current_price = _num(info.get("currentPrice")) or _num(info.get("regularMarketPrice")) or 0.0
    xlsx_bytes = generate_export_workbook(
        ticker, valid, info, current_price,
        wacc=wacc_pct / 100, term_g=term_g_pct / 100,
        margin=(margin_pct / 100) if margin_pct is not None else None,
    )

    filename = f"{ticker}_Export_{'-'.join(valid)}.xlsx"
    return StreamingResponse(
        io.BytesIO(xlsx_bytes),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
