"use client";

import {
  ColorType, createChart, type IChartApi, type UTCTimestamp,
} from "lightweight-charts";
import { useEffect, useRef } from "react";

import type { ChartPoint } from "@/lib/types";

const GREEN = "#00e676";
const RED = "#ff3d57";
const BLUE = "#1e88e5";
const AMBER = "#ff9800";

interface Props {
  points: ChartPoint[];
  style: "Candles" | "Line";
  logScale: boolean;
  overlays: string[]; // subset of "Bollinger" | "SMA 50" | "SMA 200" | "EMA 20" | "VWAP"
  height?: number;
  onChartReady?: (chart: IChartApi) => void;
  onChartDestroy?: (chart: IChartApi) => void;
}

export default function PriceChart({ points, style, logScale, overlays, height = 380,
                                    onChartReady, onChartDestroy }: Props) {
  const containerRef = useRef<HTMLDivElement>(null);
  const chartRef = useRef<IChartApi | null>(null);

  useEffect(() => {
    const el = containerRef.current;
    if (!el || points.length === 0) return;

    const chart = createChart(el, {
      width: el.clientWidth,
      height,
      layout: { background: { type: ColorType.Solid, color: "transparent" }, textColor: "#8a99a8" },
      grid: { vertLines: { visible: false }, horzLines: { color: "#1e3252" } },
      rightPriceScale: { borderColor: "#1e3252", mode: logScale ? 1 : 0 }, // 1 = PriceScaleMode.Logarithmic
      timeScale: { borderColor: "#1e3252", timeVisible: true, secondsVisible: false },
      crosshair: { mode: 0 },
    });
    chartRef.current = chart;
    onChartReady?.(chart);

    const t = (p: ChartPoint) => p.time as UTCTimestamp;

    if (style === "Candles") {
      const candles = chart.addCandlestickSeries({
        upColor: GREEN, downColor: RED, borderVisible: false, wickUpColor: GREEN, wickDownColor: RED,
      });
      candles.setData(points.map((p) => ({ time: t(p), open: p.open, high: p.high, low: p.low, close: p.close })));
    } else {
      const line = chart.addLineSeries({ color: BLUE, lineWidth: 2 });
      line.setData(points.map((p) => ({ time: t(p), value: p.close })));
    }

    if (overlays.includes("Bollinger")) {
      const edge = "rgba(173,216,230,0.55)";
      const upper = chart.addLineSeries({ color: edge, lineWidth: 1, priceLineVisible: false, lastValueVisible: false });
      const lower = chart.addLineSeries({ color: edge, lineWidth: 1, priceLineVisible: false, lastValueVisible: false });
      upper.setData(points.filter((p) => p.bbUpper != null).map((p) => ({ time: t(p), value: p.bbUpper as number })));
      lower.setData(points.filter((p) => p.bbLower != null).map((p) => ({ time: t(p), value: p.bbLower as number })));
    }
    if (overlays.includes("SMA 50")) {
      const s = chart.addLineSeries({ color: BLUE, lineWidth: 1.5, title: "SMA 50", priceLineVisible: false });
      s.setData(points.filter((p) => p.sma50 != null).map((p) => ({ time: t(p), value: p.sma50 as number })));
    }
    if (overlays.includes("SMA 200")) {
      const s = chart.addLineSeries({ color: "#cfd8dc", lineWidth: 1.5, title: "SMA 200", priceLineVisible: false });
      s.setData(points.filter((p) => p.sma200 != null).map((p) => ({ time: t(p), value: p.sma200 as number })));
    }
    if (overlays.includes("EMA 20")) {
      const s = chart.addLineSeries({ color: AMBER, lineWidth: 1.5, title: "EMA 20", priceLineVisible: false });
      s.setData(points.filter((p) => p.ema20 != null).map((p) => ({ time: t(p), value: p.ema20 as number })));
    }
    if (overlays.includes("VWAP")) {
      const s = chart.addLineSeries({
        color: "#b388ff", lineWidth: 1.5, lineStyle: 2, title: "VWAP", priceLineVisible: false,
      });
      s.setData(points.filter((p) => p.vwap != null).map((p) => ({ time: t(p), value: p.vwap as number })));
    }

    chart.timeScale().fitContent();

    const resize = () => chart.applyOptions({ width: el.clientWidth });
    window.addEventListener("resize", resize);
    return () => {
      window.removeEventListener("resize", resize);
      onChartDestroy?.(chart);
      chart.remove();
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [points, style, logScale, overlays, height]);

  return <div ref={containerRef} className="lwc-chart-host" style={{ width: "100%" }} />;
}
