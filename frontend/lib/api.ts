import type {
  ChartResponse, CompanyOverview, ConsensusData, DcfParams, DcfResult, DriftMode,
  ExportStatementKey, MonteCarloResult, NetworkGraph, NetworkViewType, NewsItem, OptionsSentiment,
  PeerComparison, RiskQuality, TickerInfo, TickerTapeQuote, Timeframe,
} from "./types";

const API_BASE = process.env.NEXT_PUBLIC_API_BASE ?? "http://localhost:8000";

export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

/** Thrown by getJson for an aborted request (navigator sent AbortSignal.abort()) so callers can
 * distinguish "the user moved on" from "the backend actually failed" and skip showing an error for
 * the former. Browsers throw a DOMException named "AbortError" for this; this normalizes it. */
export class AbortedError extends Error {
  constructor() {
    super("Request aborted");
    this.name = "AbortedError";
  }
}

async function getJson<T>(path: string, signal?: AbortSignal): Promise<T> {
  let res: Response;
  try {
    res = await fetch(`${API_BASE}${path}`, { cache: "no-store", signal });
  } catch (err) {
    if (err instanceof DOMException && err.name === "AbortError") throw new AbortedError();
    throw err;
  }
  if (!res.ok) {
    const body = await res.json().catch(() => ({}));
    throw new ApiError(res.status, body.detail ?? `Request failed: ${path}`);
  }
  return res.json() as Promise<T>;
}

function dcfQuery(p: DcfParams): string {
  return `wacc_pct=${p.waccPct}&term_g_pct=${p.termGPct}&margin_pct=${p.marginPct}`;
}

// Every data-fetching method below takes an optional AbortSignal as its last argument. Callers
// (see app/page.tsx) create an AbortController per effect and call .abort() in the cleanup
// function, so switching tickers/timeframes/sliders quickly actually CANCELS the in-flight
// backend work (including the non-trivial Monte Carlo simulation) instead of merely discarding
// the response once it arrives - a prior version only did the latter, which meant rapid ticker
// switching fired full, uncancelled backend computations for every ticker the user passed through.
export const api = {
  getCompany: (ticker: string, signal?: AbortSignal) =>
    getJson<CompanyOverview>(`/api/company/${ticker}`, signal),

  getChart: (ticker: string, timeframe: Timeframe, signal?: AbortSignal) =>
    getJson<ChartResponse>(`/api/chart/${ticker}?timeframe=${timeframe}`, signal),

  getDcf: (ticker: string, params: DcfParams, signal?: AbortSignal) =>
    getJson<DcfResult>(`/api/dcf/${ticker}?${dcfQuery(params)}`, signal),

  dcfExportUrl: (ticker: string, params: DcfParams) =>
    `${API_BASE}/api/dcf/${ticker}/export?${dcfQuery(params)}`,

  getRiskQuality: (ticker: string, waccPct: number, signal?: AbortSignal) =>
    getJson<RiskQuality>(`/api/risk/${ticker}?wacc_pct=${waccPct}`, signal),

  getPeers: (ticker: string, customCsv: string, signal?: AbortSignal) =>
    getJson<PeerComparison>(`/api/peers/${ticker}?custom=${encodeURIComponent(customCsv)}`, signal),

  getMonteCarlo: (ticker: string, params: DcfParams, driftMode: DriftMode, signal?: AbortSignal) =>
    getJson<MonteCarloResult>(`/api/montecarlo/${ticker}?${dcfQuery(params)}&drift_mode=${driftMode}`, signal),

  getNews: (ticker: string, signal?: AbortSignal) => getJson<NewsItem[]>(`/api/news/${ticker}`, signal),

  // ----- Module 1: Data & Model Extraction -----
  getTickerInfo: (ticker: string, signal?: AbortSignal) =>
    getJson<TickerInfo>(`/api/ticker-info/${ticker}`, signal),

  exportStatementsUrl: (ticker: string, statements: ExportStatementKey[], params: DcfParams) =>
    `${API_BASE}/api/export/${ticker}?statements=${statements.join(",")}&${dcfQuery(params)}`,

  // ----- Module 2: Network / Supply Chain -----
  getNetwork: (ticker: string, viewType: NetworkViewType, signal?: AbortSignal) =>
    getJson<NetworkGraph>(`/api/network/${ticker}/${viewType}`, signal),

  // ----- Module 3: Consensus Estimates -----
  getConsensus: (ticker: string, signal?: AbortSignal) =>
    getJson<ConsensusData>(`/api/consensus/${ticker}`, signal),

  // ----- Module 4: Options Sentiment -----
  getOptionsSentiment: (ticker: string, signal?: AbortSignal) =>
    getJson<OptionsSentiment>(`/api/options-sentiment/${ticker}`, signal),

  // ----- Task 7: Ticker Tape -----
  getTickerTape: (symbols: string[], signal?: AbortSignal) =>
    getJson<TickerTapeQuote[]>(`/api/ticker-tape?symbols=${encodeURIComponent(symbols.join(","))}`, signal),
};
