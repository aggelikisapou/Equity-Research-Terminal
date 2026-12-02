from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import settings
from app.routes import (
    chart, company, consensus, dcf, export, montecarlo, network, news, options, peers, risk,
    ticker_info, ticker_tape,
)

app = FastAPI(
    title="Financial Market Terminal API",
    description="Backend for the Financial Market Terminal: quotes, technicals, DCF, Monte Carlo, "
               "risk/quality metrics, peer comparison and news sentiment.",
    version="2.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(company.router)
app.include_router(chart.router)
app.include_router(dcf.router)
app.include_router(risk.router)
app.include_router(peers.router)
app.include_router(montecarlo.router)
app.include_router(news.router)

# Added for the four advanced modules.
app.include_router(ticker_info.router)   # Module 1 - drives the export menu's DDM-disable logic
app.include_router(export.router)        # Module 1 - multi-sheet Excel export
app.include_router(network.router)       # Module 2 - competitor orbit / supply chain graphs
app.include_router(consensus.router)     # Module 3 - sell-side consensus estimates
app.include_router(options.router)       # Module 4 - options implied volatility & sentiment
app.include_router(ticker_tape.router)   # Task 7 - global watchlist ticker tape


@app.get("/api/health", tags=["health"])
def health_check():
    return {"status": "ok"}
