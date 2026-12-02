// Mirrors backend/app/models/schemas.py field-for-field. Keep the two in sync by hand -
// for a larger team, generate this file from the OpenAPI schema FastAPI already exposes at
// http://localhost:8000/openapi.json instead (e.g. with `openapi-typescript`).

export interface CompanyOverview {
  ticker: string;
  name: string;
  currency: string;
  currentPrice: number;
  previousClose: number;
  week52Low: number | null;
  week52High: number | null;
  marketCap: number | null;
  trailingEps: number | null;
  dividendYieldPct: number | null;
  beta: number | null;
  volatilityAnnPct: number | null;
  sector: string | null;
  infoAsOf: number | null;    // unix seconds - when the live quote was actually fetched
  chartAsOf: number | null;   // unix seconds - when the price history was actually fetched (may differ from infoAsOf)
}

export interface ChartPoint {
  time: number; // unix seconds, UTC
  open: number;
  high: number;
  low: number;
  close: number;
  volume: number;
  sma20: number | null;
  sma50: number | null;
  sma200: number | null;
  ema20: number | null;
  bbUpper: number | null;
  bbLower: number | null;
  rsi: number | null;
  macd: number | null;
  macdSignal: number | null;
  macdHist: number | null;
  atr: number | null;
  vwap: number | null;
}

export interface ChartResponse {
  ticker: string;
  timeframe: string;
  periodChange: number;
  periodChangePct: number;
  points: ChartPoint[];
  vwapSuppressedForSplit: boolean;   // true => a stock split falls within this window; VWAP is unreliable there
  isIntraday: boolean;               // false => `time` on each point is a trading-day label, not a true UTC instant
  infoAsOf: number | null;
  chartAsOf: number | null;
}

export interface DcfResult {
  wacc: number;                  // requested (slider) value
  effectiveWacc: number;         // actually used - see waccWasClamped
  waccWasClamped: boolean;
  terminalGrowth: number;
  operatingMargin: number;
  intrinsicValue: number;
  currentPrice: number;
  upsidePct: number;
  cashFlows: number[];
  cashFlowBasis: "unlevered_fcf_per_share" | "reported_fcf_per_share" | "eps_proxy";
  pvCashFlows: number;
  pvTerminalValue: number;
  terminalValue: number;
  terminalValueSharePct: number;
  defaultMargin: number;
}

export interface RiskQuality {
  currency: string;
  fcf: number | null;
  fcfYieldPct: number | null;
  evToFcf: number | null;
  roicPct: number | null;
  roicSpreadPp: number | null;
  netDebt: number | null;
  netDebtToEbitda: number | null;
  interestCoverage: number | null;
  accrualRatioPct: number | null;
  varHist95Pct: number | null;
  cvar95Pct: number | null;
  varParam95Pct: number | null;
  maxDrawdownPct: number | null;
  drawdownPeak: string | null;
  drawdownTrough: string | null;
  drawdownRecovered: boolean | null;
  dataQualityNotes: string[];
}

export interface PeerRow {
  ticker: string;
  pe: number | null;
  forwardPe: number | null;
  pb: number | null;
  operatingMarginPct: number | null;
  roePct: number | null;
  marketCap: number | null;
}

export interface PeerComparison {
  target: PeerRow;
  peers: PeerRow[];
  medianPeerPe: number | null;
  signal: "Undervalued" | "Overvalued" | "Fairly Valued" | null;
  peersExcludedForSizeOrCurrency: number;
  allPeersExcluded: boolean;
}

export interface HistogramBin {
  x: number;
  count: number;
}

export type DriftMode = "risk_neutral" | "historical";

export interface MonteCarloResult {
  p10: number;
  p50: number;
  p90: number;
  sensitivities: Record<string, number>;
  valueHistogram: HistogramBin[];
  pathPercentiles: Record<string, number[]> | null;
  samplePaths: number[][] | null;
  driftMode: DriftMode;
  driftAnnualPct: number | null;
}

export interface NewsItem {
  title: string;
  link: string;
  publisher: string;
  publishedAt: number;
  sentiment: "Bullish" | "Bearish" | "Neutral";
}

export type Timeframe = "1D" | "1W" | "1M" | "3M" | "6M" | "1Y" | "5Y" | "Max";
export const TIMEFRAMES: Timeframe[] = ["1D", "1W", "1M", "3M", "6M", "1Y", "5Y", "Max"];

export interface DcfParams {
  waccPct: number;
  termGPct: number;
  marginPct: number;
}

// ===================== Task 7: Ticker Tape =====================

export interface TickerTapeQuote {
  symbol: string;
  name: string;
  price: number | null;
  change: number | null;
  changePct: number | null;
  ok: boolean;
}

export const DEFAULT_TICKER_TAPE_SYMBOLS = ["^GSPC", "^IXIC", "^DJI", "^FTSE", "^N225", "CL=F", "GC=F"];

// ===================== Module 1: Data & Model Extraction =====================

export interface TickerInfo {
  ticker: string;
  name: string;
  sector: string | null;
  currency: string;
  marketCap: number | null;
  dividendYieldPct: number | null;
  hasDividend: boolean;
}

export type ExportStatementKey = "three_statement" | "dcf" | "comps" | "ddm";
export const EXPORT_STATEMENTS: { key: ExportStatementKey; label: string }[] = [
  { key: "three_statement", label: "3-Statement Model" },
  { key: "dcf", label: "DCF Model" },
  { key: "comps", label: "Comparable Company Analysis" },
  { key: "ddm", label: "DDM" },
];

// ===================== Module 2: Network / Supply Chain =====================

export type NetworkViewType = "competitors" | "splc";

export interface NetworkNode {
  id: string;
  label: string;
  type: "target" | "competitor" | "supplier" | "customer" | "strategic_partner";
  tier: number | null;
  industry: string | null;   // e.g. "AI" | "Pharma" | "Banking" - set for strategic_partner nodes
  marketCap: number | null;
  centrality: number | null;
}

export interface NetworkEdge {
  source: string;
  target: string;
  weight: number;
  label: string | null;
  relationshipSummary: string | null;
  agreementDate: string | null;     // ISO date; null for competitor-overlap edges (no real contract)
  durationStatus: string | null;    // e.g. "3-year agreement · Active"; null for competitor edges
}

export interface NetworkGraph {
  ticker: string;
  viewType: string;
  nodes: NetworkNode[];
  edges: NetworkEdge[];
  isMockData: boolean;
}

// ===================== Module 3: Consensus Estimates =====================

export interface EarningsSurprise {
  period: string;
  actualEps: number | null;
  estimateEps: number | null;
  surprisePct: number | null;
}

export interface PriceTargetRange {
  low: number | null;
  mean: number | null;
  median: number | null;
  high: number | null;
  numAnalysts: number | null;
}

export interface RevisionMomentum {
  upRevisions30d: number | null;
  downRevisions30d: number | null;
  upRevisions90d: number | null;
  downRevisions90d: number | null;
  netMomentum30d: number | null;
  netMomentum90d: number | null;
}

export interface ConsensusData {
  ticker: string;
  forwardEps: number | null;
  forwardRevenue: number | null;
  priceTarget: PriceTargetRange;
  revisionMomentum: RevisionMomentum;
  earningsSurprises: EarningsSurprise[];
  isMockData: boolean;
}

// ===================== Module 4: Options Sentiment =====================

export interface OptionsSentiment {
  ticker: string;
  expiration: string | null;
  daysToExpiration: number | null;
  impliedMovePct: number | null;
  atmIv: number | null;
  putCallVolumeRatio: number | null;
  putCallOiRatio: number | null;
  maxPainStrike: number | null;
  ivRankPct: number | null;
  isMockData: boolean;
}
