"use client";

import { useEffect, useRef, useState, type ChangeEvent, type KeyboardEvent } from "react";

import ConsensusCard from "@/components/ConsensusCard";
import DcfControls from "@/components/DcfControls";
import ExportMenu from "@/components/ExportMenu";
import GeopoliticalMap from "@/components/GeopoliticalMap";
import KpiGrid, { type KpiCardData } from "@/components/KpiGrid";
import MonteCarloPanel from "@/components/MonteCarloPanel";
import NetworkGraph from "@/components/NetworkGraph";
import NewsFeed from "@/components/NewsFeed";
import OptionsSentimentCard from "@/components/OptionsSentimentCard";
import PeerComparison from "@/components/PeerComparison";
import RiskQualityPanel from "@/components/RiskQualityPanel";
import TechnicalChart from "@/components/TechnicalChart";
import { AbortedError, api, ApiError } from "@/lib/api";
import type {
  ChartResponse, CompanyOverview, ConsensusData, DcfParams, DcfResult,
  NewsItem, OptionsSentiment, PeerComparison as PeerComparisonData, RiskQuality, TickerInfo, Timeframe,
} from "@/lib/types";
import { TIMEFRAMES } from "@/lib/types";

/** Delays a value's propagation - used so dragging a DCF slider doesn't fire a backend request
 * on every pixel of movement, only once the user pauses. */
function useDebounced<T>(value: T, delayMs: number): T {
  const [debounced, setDebounced] = useState(value);
  useEffect(() => {
    const id = setTimeout(() => setDebounced(value), delayMs);
    return () => clearTimeout(id);
  }, [value, delayMs]);
  return debounced;
}

export default function DashboardPage() {
  const [tickerInput, setTickerInput] = useState("");
  const [ticker, setTicker] = useState("");
  const [timeframe, setTimeframe] = useState<Timeframe>("1Y");
  const [dcfParams, setDcfParams] = useState<DcfParams>({ waccPct: 8.5, termGPct: 2.5, marginPct: 15 });
  const [customPeersCsv, setCustomPeersCsv] = useState("");

  const [company, setCompany] = useState<CompanyOverview | null>(null);
  const [chart, setChart] = useState<ChartResponse | null>(null);
  const [dcf, setDcf] = useState<DcfResult | null>(null);
  const [risk, setRisk] = useState<RiskQuality | null>(null);
  const [peers, setPeers] = useState<PeerComparisonData | null>(null);
  const [news, setNews] = useState<NewsItem[]>([]);
  const [tickerInfo, setTickerInfo] = useState<TickerInfo | null>(null);
  const [consensus, setConsensus] = useState<ConsensusData | null>(null);
  const [optionsSentiment, setOptionsSentiment] = useState<OptionsSentiment | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  const debouncedDcfParams = useDebounced(dcfParams, 350);
  const defaultsAppliedFor = useRef<string>("");

  // Company overview + chart + peers + news: refetch on ticker or timeframe change.
  // Each effect below uses a real AbortController (not just a "cancelled" flag that discards the
  // response), so switching tickers/timeframes quickly actually cancels the in-flight backend
  // work instead of letting it run to completion for no reason - see lib/api.ts for why that
  // matters (the Monte Carlo endpoint in particular runs a real server-side simulation per call).
  useEffect(() => {
    if (!ticker) return;
    const controller = new AbortController();
    setLoading(true);
    setError(null);

    Promise.all([
      api.getCompany(ticker, controller.signal),
      api.getChart(ticker, timeframe, controller.signal),
      api.getPeers(ticker, customPeersCsv, controller.signal),
      api.getNews(ticker, controller.signal),
    ])
      .then(([companyRes, chartRes, peersRes, newsRes]) => {
        setCompany(companyRes);
        setChart(chartRes);
        setPeers(peersRes);
        setNews(newsRes);
      })
      .catch((e: unknown) => {
        if (e instanceof AbortedError) return;
        setError(e instanceof ApiError ? e.message : "Failed to load data for this ticker.");
        setCompany(null);
      })
      .finally(() => { if (!controller.signal.aborted) setLoading(false); });

    return () => controller.abort();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [ticker, timeframe]);

  // Peers alone refetch when the custom-peer box changes (without reloading company/chart/news).
  useEffect(() => {
    if (!ticker) return;
    const controller = new AbortController();
    api.getPeers(ticker, customPeersCsv, controller.signal).then(setPeers).catch(() => {});
    return () => controller.abort();
  }, [ticker, customPeersCsv]);

  // Modules 1/3/4: ticker-only data (no timeframe or DCF-slider dependency), so this is kept
  // separate from the effects above to avoid refetching it on every timeframe/slider change.
  useEffect(() => {
    if (!ticker) return;
    const controller = new AbortController();
    setTickerInfo(null);
    setConsensus(null);
    setOptionsSentiment(null);

    api.getTickerInfo(ticker, controller.signal).then(setTickerInfo).catch(() => {});
    api.getConsensus(ticker, controller.signal).then(setConsensus).catch(() => {});
    api.getOptionsSentiment(ticker, controller.signal).then(setOptionsSentiment).catch(() => {});

    return () => controller.abort();
  }, [ticker]);

  // DCF + risk: depend on the (debounced) slider values too. Monte Carlo fetches itself
  // (MonteCarloPanel owns its drift-mode toggle, which is its own extra query param).
  useEffect(() => {
    if (!ticker) return;
    const controller = new AbortController();

    Promise.all([
      api.getDcf(ticker, debouncedDcfParams, controller.signal),
      api.getRiskQuality(ticker, debouncedDcfParams.waccPct, controller.signal),
    ])
      .then(([dcfRes, riskRes]) => {
        setDcf(dcfRes);
        setRisk(riskRes);

        // Seed the margin slider from the company's own reported operating margin, once per ticker.
        if (defaultsAppliedFor.current !== ticker) {
          defaultsAppliedFor.current = ticker;
          setDcfParams((p) => ({ ...p, marginPct: dcfRes.defaultMargin }));
        }
      })
      .catch(() => { /* surfaced already via the company/chart fetch above */ });

    return () => controller.abort();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [ticker, debouncedDcfParams]);

  const submitTicker = (raw: string) => {
    const next = raw.trim().toUpperCase();
    if (!next || next === ticker) return;
    setDcfParams({ waccPct: 8.5, termGPct: 2.5, marginPct: 15 });
    setCustomPeersCsv("");
    setTicker(next);
  };

  const kpis: KpiCardData[] = [];
  if (company && dcf) {
    const change = chart?.periodChange ?? 0;
    const changePct = chart?.periodChangePct ?? 0;
    kpis.push(
      { label: "Current Price", value: `$${company.currentPrice.toFixed(2)}`,
        sub: `${change >= 0 ? "+" : ""}${change.toFixed(2)} (${changePct >= 0 ? "+" : ""}${changePct.toFixed(2)}%)`,
        tone: change >= 0 ? "pos" : "neg" },
      { label: "Intrinsic Value (DCF)", value: `$${dcf.intrinsicValue.toFixed(2)}`,
        sub: `${dcf.upsidePct >= 0 ? "+" : ""}${dcf.upsidePct.toFixed(1)}% vs Price`,
        tone: dcf.upsidePct >= 0 ? "pos" : "neg",
        tip: "5-year per-share earnings DCF with Gordon-growth terminal value" },
      { label: "52-Week Range",
        value: company.week52Low && company.week52High ? `$${company.week52Low.toFixed(1)} - ${company.week52High.toFixed(1)}` : "N/A" },
      { label: "Market Cap", value: company.marketCap ? `$${(company.marketCap / 1e9).toFixed(2)}B` : "N/A" },
      { label: "Trailing EPS", value: company.trailingEps != null ? `$${company.trailingEps.toFixed(2)}` : "N/A" },
      { label: "Dividend Yield", value: `${(company.dividendYieldPct ?? 0).toFixed(2)}%` },
      { label: "LT Growth (g)", value: `${dcf.terminalGrowth.toFixed(1)}%`, sub: "Tuned (slider)" },
      { label: "Volatility (Ann.)", value: company.volatilityAnnPct != null ? `${company.volatilityAnnPct.toFixed(1)}%` : "N/A",
        sub: `Beta: ${company.beta != null ? company.beta.toFixed(2) : "N/A"}`,
        tip: "Std. dev. of 1Y daily returns x sqrt(252)" },
    );
  }

  return (
    <div className="container">
      <h2>⚡ Financial Market Terminal</h2>
      <input
        className="ticker-input"
        placeholder="Enter Ticker (e.g., AAPL, MSFT, TSLA)..."
        value={tickerInput}
        onChange={(e: ChangeEvent<HTMLInputElement>) => setTickerInput(e.target.value)}
        onKeyDown={(e: KeyboardEvent<HTMLInputElement>) => { if (e.key === "Enter") submitTicker(tickerInput); }}
        onBlur={() => submitTicker(tickerInput)}
      />

      {!ticker && <p className="dim">Enter a stock ticker above to generate the dashboard.</p>}
      {error && <div className="error-box">{error}</div>}
      {loading && <div className="loading-box">Loading {ticker}...</div>}

      {company && (
        <>
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", flexWrap: "wrap", gap: 12 }}>
            <h3>{company.name} ({company.ticker})</h3>
            <ExportMenu
              tickerInfo={tickerInfo}
              buildExportUrl={(statements) => api.exportStatementsUrl(ticker, statements, debouncedDcfParams)}
            />
          </div>

          <div className="pill-row">
            {TIMEFRAMES.map((tf) => (
              <button key={tf} className={`pill ${timeframe === tf ? "active" : ""}`.trim()} onClick={() => setTimeframe(tf)}>
                {tf}
              </button>
            ))}
          </div>

          <DcfControls
            params={dcfParams}
            defaultMargin={dcf?.defaultMargin ?? 15}
            onChange={setDcfParams}
            exportUrl={api.dcfExportUrl(ticker, debouncedDcfParams)}
            dcf={dcf}
          />

          {company && chart && (() => {
            const fmt = (s: number | null) => (s ? new Date(s * 1000).toLocaleTimeString() : "unknown");
            const gapSec = company.infoAsOf && chart.infoAsOf ? Math.abs(company.infoAsOf - chart.infoAsOf) : 0;
            return (
              <p className="dim" style={{ fontSize: 11, marginTop: -4, marginBottom: 10 }}>
                Quote as of {fmt(company.infoAsOf)} · Chart data as of {fmt(chart.chartAsOf)}
                {gapSec > 30 && (
                  <span style={{ color: "var(--amber)" }}> (these are {Math.round(gapSec)}s apart - cached independently)</span>
                )}
              </p>
            );
          })()}

          {kpis.length > 0 && <KpiGrid cards={kpis} />}

          <div className="layout">
            <div>
              {chart && (
                <TechnicalChart
                  points={chart.points} timeframe={timeframe}
                  vwapSuppressedForSplit={chart.vwapSuppressedForSplit}
                />
              )}
              {risk && <RiskQualityPanel data={risk} />}
            </div>
            <div>
              {peers && (
                <PeerComparison
                  data={peers}
                  customPeersValue={customPeersCsv}
                  onCustomPeersChange={setCustomPeersCsv}
                  onPivot={(t) => { setTickerInput(t); submitTicker(t); }}
                />
              )}
              <MonteCarloPanel ticker={ticker} dcfParams={debouncedDcfParams} />
            </div>
          </div>

          <NetworkGraph ticker={ticker} />
          <GeopoliticalMap />

          <div className="layout">
            <div>
              {consensus && dcf && <ConsensusCard data={consensus} currentPrice={dcf.currentPrice} />}
            </div>
            <div>
              {optionsSentiment && dcf && <OptionsSentimentCard data={optionsSentiment} currentPrice={dcf.currentPrice} />}
            </div>
          </div>

          <div className="card">
            <h4>Live Company News &amp; Analyst Sentiment</h4>
            <NewsFeed items={news} />
          </div>
        </>
      )}
    </div>
  );
}
