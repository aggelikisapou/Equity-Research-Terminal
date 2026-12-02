"""Central settings. Override any of these with environment variables, e.g. CORS_ORIGINS=https://myapp.com"""
import os


class Settings:
    CORS_ORIGINS: list[str] = os.getenv("CORS_ORIGINS", "http://localhost:3000").split(",")

    # Cache TTLs (seconds) - mirrors the @st.cache_data ttl values in the original Streamlit app.
    TTL_INFO = int(os.getenv("TTL_INFO", 300))
    TTL_CLOSES = int(os.getenv("TTL_CLOSES", 900))
    TTL_CHART = int(os.getenv("TTL_CHART", 300))
    TTL_FUNDAMENTALS = int(os.getenv("TTL_FUNDAMENTALS", 3600))
    TTL_PEERS = int(os.getenv("TTL_PEERS", 600))
    TTL_NEWS = int(os.getenv("TTL_NEWS", 600))
    TTL_MONTE_CARLO = int(os.getenv("TTL_MONTE_CARLO", 300))
    TTL_TICKER_TAPE = int(os.getenv("TTL_TICKER_TAPE", 30))   # short TTL - this bar is meant to feel live

    # Default GBM drift for the price-path simulation. This is a STATIC placeholder, not a live
    # Treasury yield feed (no such feed is wired up in this project) - swap it for a real risk-free
    # rate source before using this in anything resembling production. It exists so the *default*
    # simulation isn't driftless-looking-arbitrary, and - more importantly - isn't a historical-mean
    # momentum extrapolation (see services/valuation.py::run_price_paths_gbm for why that's dangerous).
    RISK_FREE_RATE_ANNUAL = float(os.getenv("RISK_FREE_RATE_ANNUAL", 0.045))


settings = Settings()
