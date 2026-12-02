from fastapi import APIRouter, HTTPException

from app.models.schemas import NetworkEdge, NetworkGraph, NetworkNode
from app.services.market_data import fetch_info
from app.services.network import build_network

router = APIRouter(prefix="/api/network", tags=["network"])
VALID_VIEWS = ("competitors", "splc")


@router.get("/{ticker}/{view_type}", response_model=NetworkGraph)
def get_network(ticker: str, view_type: str):
    ticker = ticker.strip().upper()
    if view_type not in VALID_VIEWS:
        raise HTTPException(status_code=400, detail=f"view_type must be one of {VALID_VIEWS}.")
    if not fetch_info(ticker):
        raise HTTPException(status_code=404, detail=f"Could not find data for '{ticker}'.")

    graph = build_network(ticker, view_type)
    return NetworkGraph(
        ticker=ticker, viewType=view_type,
        nodes=[NetworkNode(**n) for n in graph["nodes"]],
        edges=[NetworkEdge(**e) for e in graph["edges"]],
        isMockData=True,
    )
