from typing import Optional

from pydantic import BaseModel


class CompanyOverview(BaseModel):
    ticker: str
    name: str
    currency: str
    currentPrice: float
    previousClose: float
    week52Low: Optional[float] = None
    week52High: Optional[float] = None
    marketCap: Optional[float] = None
    trailingEps: Optional[float] = None
    dividendYieldPct: Optional[float] = None
    beta: Optional[float] = None
    volatilityAnnPct: Optional[float] = None
    sector: Optional[str] = None
    # When the underlying quote vs. the underlying price history were each actually fetched (unix
    # seconds). These are two SEPARATE caches with independent TTL clocks - currentPrice can be
    # newer or older than the data volatilityAnnPct was computed from by up to one cache TTL.
    infoAsOf: Optional[int] = None
    chartAsOf: Optional[int] = None


class ChartPoint(BaseModel):
    time: int                      # unix seconds, UTC - what lightweight-charts expects
    open: float
    high: float
    low: float
    close: float
    volume: float
    sma20: Optional[float] = None
    sma50: Optional[float] = None
    sma200: Optional[float] = None
    ema20: Optional[float] = None
    bbUpper: Optional[float] = None
    bbLower: Optional[float] = None
    rsi: Optional[float] = None
    macd: Optional[float] = None
    macdSignal: Optional[float] = None
    macdHist: Optional[float] = None
    atr: Optional[float] = None
    vwap: Optional[float] = None


class ChartResponse(BaseModel):
    ticker: str
    timeframe: str
    periodChange: float
    periodChangePct: float
    points: list[ChartPoint]
    vwapSuppressedForSplit: bool = False   # see market_data.fetch_splits() - VWAP is unreliable across a split
    isIntraday: bool = False               # false => `time` is a trading-day label, not a true UTC instant
    # periodChange mixes a live quote (infoAsOf) with the oldest bar in this chart (chartAsOf) -
    # these can be from different moments; see ttl_cache.cached_at() docstring.
    infoAsOf: Optional[int] = None
    chartAsOf: Optional[int] = None


class DcfResult(BaseModel):
    wacc: float                     # the WACC the user actually requested (slider value)
    effectiveWacc: float            # the WACC actually used in the math - see waccWasClamped
    waccWasClamped: bool            # true if effectiveWacc != wacc (wacc <= terminal growth + 0.5pp)
    terminalGrowth: float
    operatingMargin: float
    intrinsicValue: float
    currentPrice: float
    upsidePct: float
    cashFlows: list[float]
    cashFlowBasis: str              # "reported_fcf_per_share" | "eps_proxy" - see valuation.dcf_inputs
    pvCashFlows: float
    pvTerminalValue: float
    terminalValue: float
    terminalValueSharePct: float    # % of intrinsic value coming from the terminal value term
    defaultMargin: float            # the company's own reported margin - used to seed the frontend slider


class RiskQuality(BaseModel):
    currency: str
    fcf: Optional[float] = None
    fcfYieldPct: Optional[float] = None
    evToFcf: Optional[float] = None
    roicPct: Optional[float] = None
    roicSpreadPp: Optional[float] = None
    netDebt: Optional[float] = None
    netDebtToEbitda: Optional[float] = None
    interestCoverage: Optional[float] = None
    accrualRatioPct: Optional[float] = None
    varHist95Pct: Optional[float] = None
    cvar95Pct: Optional[float] = None
    varParam95Pct: Optional[float] = None
    maxDrawdownPct: Optional[float] = None
    drawdownPeak: Optional[str] = None
    drawdownTrough: Optional[str] = None
    drawdownRecovered: Optional[bool] = None
    dataQualityNotes: list[str] = []   # e.g. a TTM figure fell back to annual due to a quarterly gap


class PeerRow(BaseModel):
    ticker: str
    pe: Optional[float] = None
    forwardPe: Optional[float] = None
    pb: Optional[float] = None
    operatingMarginPct: Optional[float] = None
    roePct: Optional[float] = None
    marketCap: Optional[float] = None


class PeerComparison(BaseModel):
    target: PeerRow
    peers: list[PeerRow]
    medianPeerPe: Optional[float] = None
    signal: Optional[str] = None    # "Undervalued" | "Overvalued" | "Fairly Valued" | None
    peersExcludedForSizeOrCurrency: int = 0   # candidates dropped by the 0.3x-3x market-cap/currency filter
    allPeersExcluded: bool = False            # true if filtering would have left zero peers (shown unfiltered instead)


class HistogramBin(BaseModel):
    x: float        # bin midpoint (simulated intrinsic value, $)
    count: int


class MonteCarloResult(BaseModel):
    p10: float
    p50: float
    p90: float
    sensitivities: dict[str, float]            # {"WACC": -0.41, "Revenue Growth": 0.33, ...}
    valueHistogram: list[HistogramBin]         # binned distribution of simulated intrinsic values
    pathPercentiles: Optional[dict[str, list[float]]] = None   # "p5".."p95" -> list of prices by day
    samplePaths: Optional[list[list[float]]] = None            # up to 60 raw paths, for a spaghetti view
    driftMode: str = "risk_neutral"            # "risk_neutral" | "historical" - see routes/montecarlo.py
    driftAnnualPct: Optional[float] = None      # the annualized drift actually used, for disclosure


class NewsItem(BaseModel):
    title: str
    link: str
    publisher: str
    publishedAt: int                # unix seconds
    sentiment: str                  # "Bullish" | "Bearish" | "Neutral"


# ===================== Module 1: Data & Model Extraction =====================

class TickerInfo(BaseModel):
    ticker: str
    name: str
    sector: Optional[str] = None
    currency: str
    marketCap: Optional[float] = None
    dividendYieldPct: Optional[float] = None
    hasDividend: bool               # drives the frontend's DDM-disable logic


# ===================== Module 2: Network / Supply Chain =====================

class NetworkNode(BaseModel):
    id: str
    label: str
    type: str                       # "target" | "competitor" | "supplier" | "customer" | "strategic_partner"
    tier: Optional[int] = None      # 1 or 2 for ecosystem-view suppliers; None otherwise
    industry: Optional[str] = None  # e.g. "AI", "Pharma", "Banking" - set for strategic_partner nodes
    marketCap: Optional[float] = None
    centrality: Optional[float] = None   # NetworkX degree centrality, drives node size


class NetworkEdge(BaseModel):
    source: str
    target: str
    weight: float = 1.0
    label: Optional[str] = None
    # Relationship detail surfaced in the frontend's edge-hover tooltip. This is mock data (see
    # services/network.py's module docstring) - there is no free data source for real contract
    # terms - but it's structured the way a real relationship-intelligence feed would be, so wiring
    # in a real provider later is a drop-in replacement for these three fields.
    relationshipSummary: Optional[str] = None
    agreementDate: Optional[str] = None       # ISO date, e.g. "2024-03-15"
    durationStatus: Optional[str] = None      # e.g. "3-year agreement · Active"


class NetworkGraph(BaseModel):
    ticker: str
    viewType: str                   # "competitors" | "splc"
    nodes: list[NetworkNode]
    edges: list[NetworkEdge]
    isMockData: bool = True          # always true today - see services/network.py


# ===================== Module 3: Consensus Estimates =====================

class EarningsSurprise(BaseModel):
    period: str                     # e.g. "Q2 2026"
    actualEps: Optional[float] = None
    estimateEps: Optional[float] = None
    surprisePct: Optional[float] = None


class PriceTargetRange(BaseModel):
    low: Optional[float] = None
    mean: Optional[float] = None
    median: Optional[float] = None
    high: Optional[float] = None
    numAnalysts: Optional[int] = None


class RevisionMomentum(BaseModel):
    upRevisions30d: Optional[int] = None
    downRevisions30d: Optional[int] = None
    upRevisions90d: Optional[int] = None
    downRevisions90d: Optional[int] = None
    netMomentum30d: Optional[float] = None   # (up - down) / total, in [-1, 1]
    netMomentum90d: Optional[float] = None


class ConsensusData(BaseModel):
    ticker: str
    forwardEps: Optional[float] = None
    forwardRevenue: Optional[float] = None
    priceTarget: PriceTargetRange
    revisionMomentum: RevisionMomentum
    earningsSurprises: list[EarningsSurprise]
    isMockData: bool = False


# ===================== Module 4: Options Sentiment =====================

class OptionsSentiment(BaseModel):
    ticker: str
    expiration: Optional[str] = None
    daysToExpiration: Optional[int] = None
    impliedMovePct: Optional[float] = None
    atmIv: Optional[float] = None
    putCallVolumeRatio: Optional[float] = None
    putCallOiRatio: Optional[float] = None
    maxPainStrike: Optional[float] = None
    ivRankPct: Optional[float] = None
    isMockData: bool = False


class TickerTapeQuote(BaseModel):
    symbol: str
    name: str
    price: Optional[float] = None
    change: Optional[float] = None
    changePct: Optional[float] = None
    ok: bool = True   # false if this symbol failed to fetch (bad ticker, delisted, etc.)


# ===================== Module 1: Export =====================

EXPORT_STATEMENTS = ("three_statement", "dcf", "comps", "ddm")
