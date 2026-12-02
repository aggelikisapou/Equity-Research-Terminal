"use client";

import type { IChartApi, LogicalRange } from "lightweight-charts";
import { useRef, useState } from "react";

import type { ChartPoint, Timeframe } from "@/lib/types";
import IndicatorPane from "./IndicatorPane";
import PriceChart from "./PriceChart";

const OVERLAYS = ["Bollinger", "SMA 50", "SMA 200", "EMA 20", "VWAP"];
const PANES = ["Volume", "RSI", "MACD", "ATR"];
const GREEN = "#00e676";
const RED = "#ff3d57";
const BLUE = "#1e88e5";
const AMBER = "#ff9800";

function togglePill(active: boolean, label: string, onClick: () => void) {
  return (
    <button key={label} className={`pill ${active ? "active" : ""}`.trim()} onClick={onClick}>
      {label}
    </button>
  );
}

interface TechnicalChartProps {
  points: ChartPoint[];
  timeframe: Timeframe;
  vwapSuppressedForSplit?: boolean;
}

export default function TechnicalChart({ points, timeframe, vwapSuppressedForSplit }: TechnicalChartProps) {
  const [chartStyle, setChartStyle] = useState<"Candles" | "Line">("Candles");
  const [logScale, setLogScale] = useState(false);
  const [overlays, setOverlays] = useState<string[]>(["Bollinger", "SMA 50", "SMA 200"]);
  const [panes, setPanes] = useState<string[]>(["Volume", "RSI"]);

  const toggle = (list: string[], value: string, set: (v: string[]) => void) =>
    set(list.includes(value) ? list.filter((v) => v !== value) : [...list, value]);

  // Keep every pane's visible time range in sync with the price chart (and each other), so a
  // divergence read (e.g. price makes a new high while RSI doesn't) is actually visible across
  // panes instead of requiring the user to eyeball-align independently-zoomed charts.
  const syncedCharts = useRef<Set<IChartApi>>(new Set());
  const isSyncing = useRef(false);

  const propagateRange = (from: IChartApi, range: LogicalRange | null) => {
    if (!range || isSyncing.current) return;
    isSyncing.current = true;
    syncedCharts.current.forEach((chart) => {
      if (chart !== from) chart.timeScale().setVisibleLogicalRange(range);
    });
    isSyncing.current = false;
  };

  const registerChart = (chart: IChartApi) => {
    syncedCharts.current.add(chart);
    chart.timeScale().subscribeVisibleLogicalRangeChange((range: LogicalRange | null) => propagateRange(chart, range));
  };
  const unregisterChart = (chart: IChartApi) => {
    syncedCharts.current.delete(chart);
  };

  return (
    <div className="card">
      <div style={{ display: "flex", flexWrap: "wrap", gap: 20, marginBottom: 10 }}>
        <div className="pill-row">
          {togglePill(chartStyle === "Candles", "Candles", () => setChartStyle("Candles"))}
          {togglePill(chartStyle === "Line", "Line", () => setChartStyle("Line"))}
        </div>
        <div className="pill-row">
          {togglePill(!logScale, "Linear", () => setLogScale(false))}
          {togglePill(logScale, "Log", () => setLogScale(true))}
        </div>
      </div>
      <div className="pill-row">
        {OVERLAYS.map((o) => togglePill(overlays.includes(o), o, () => toggle(overlays, o, setOverlays)))}
      </div>
      {vwapSuppressedForSplit && overlays.includes("VWAP") && (
        <p style={{ color: "var(--amber)", fontSize: 12, margin: "0 0 8px" }}>
          ⚠ A stock split falls within this window. VWAP mixes split-adjusted price with
          un-adjusted volume across a split boundary, so it's suppressed here rather than shown wrong.
        </p>
      )}
      <div className="pill-row">
        {PANES.map((p) => togglePill(panes.includes(p), p, () => toggle(panes, p, setPanes)))}
      </div>

      {points.length === 0 ? (
        <p className="dim">No price data returned for this timeframe.</p>
      ) : (
        <>
          <PriceChart
            points={points} style={chartStyle} logScale={logScale} overlays={overlays}
            onChartReady={registerChart} onChartDestroy={unregisterChart}
          />

          {panes.includes("Volume") && (
            <IndicatorPane
              height={110}
              histogram={points.map((p) => ({
                time: p.time, value: p.volume, color: p.close >= p.open ? GREEN : RED,
              }))}
              onChartReady={registerChart} onChartDestroy={unregisterChart}
            />
          )}
          {panes.includes("RSI") && (
            <IndicatorPane
              height={130}
              yRange={{ min: 0, max: 100 }}
              guideLines={[{ value: 70, color: RED }, { value: 30, color: GREEN }]}
              lineSeries={[{
                color: AMBER, title: "RSI 14",
                data: points.filter((p) => p.rsi != null).map((p) => ({ time: p.time, value: p.rsi as number })),
              }]}
              onChartReady={registerChart} onChartDestroy={unregisterChart}
            />
          )}
          {panes.includes("MACD") && (
            <IndicatorPane
              height={130}
              histogram={points
                .filter((p) => p.macdHist != null)
                .map((p) => ({ time: p.time, value: p.macdHist as number, color: (p.macdHist as number) >= 0 ? GREEN : RED }))}
              lineSeries={[
                { color: BLUE, title: "MACD", data: points.filter((p) => p.macd != null).map((p) => ({ time: p.time, value: p.macd as number })) },
                { color: AMBER, title: "Signal", data: points.filter((p) => p.macdSignal != null).map((p) => ({ time: p.time, value: p.macdSignal as number })) },
              ]}
              onChartReady={registerChart} onChartDestroy={unregisterChart}
            />
          )}
          {panes.includes("ATR") && (
            <IndicatorPane
              height={110}
              lineSeries={[{
                color: "#b388ff", title: "ATR 14",
                data: points.filter((p) => p.atr != null).map((p) => ({ time: p.time, value: p.atr as number })),
              }]}
              onChartReady={registerChart} onChartDestroy={unregisterChart}
            />
          )}
          <p className="dim" style={{ marginTop: 8 }}>
            Indicator windows are measured in bars of the {timeframe} interval. All panes share a
            synced time range with the price chart above (zoom/scroll any one of them).
          </p>
        </>
      )}
    </div>
  );
}
