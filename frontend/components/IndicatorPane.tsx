"use client";

import { ColorType, createChart, type IChartApi, type UTCTimestamp } from "lightweight-charts";
import { useEffect, useRef } from "react";

export interface LineSeriesSpec {
  data: { time: number; value: number }[]; // unix seconds; cast to UTCTimestamp internally
  color: string;
  lineWidth?: 1 | 2 | 3 | 4;
  title?: string;
}

export interface HistogramPoint {
  time: number;
  value: number;
  color?: string;
}

interface Props {
  height?: number;
  lineSeries?: LineSeriesSpec[];
  histogram?: HistogramPoint[];
  guideLines?: { value: number; color: string }[];
  yRange?: { min: number; max: number };
  /** Called with the chart instance right after creation / right before it's destroyed, so a
   * parent (TechnicalChart) can sync this pane's visible time range with the other panes/price
   * chart - reading a divergence (e.g. price makes a new high, RSI doesn't) across UNSYNCED panes
   * is unreliable, so this isn't optional polish for a terminal meant for real analysis. */
  onChartReady?: (chart: IChartApi) => void;
  onChartDestroy?: (chart: IChartApi) => void;
}

export default function IndicatorPane({ height = 120, lineSeries = [], histogram, guideLines = [], yRange,
                                       onChartReady, onChartDestroy }: Props) {
  const containerRef = useRef<HTMLDivElement>(null);
  const chartRef = useRef<IChartApi | null>(null);

  useEffect(() => {
    const el = containerRef.current;
    if (!el) return;

    const chart = createChart(el, {
      width: el.clientWidth,
      height,
      layout: { background: { type: ColorType.Solid, color: "transparent" }, textColor: "#8a99a8" },
      grid: { vertLines: { visible: false }, horzLines: { color: "#1e3252" } },
      rightPriceScale: { borderColor: "#1e3252" },
      timeScale: { borderColor: "#1e3252", timeVisible: true },
      crosshair: { mode: 0 },
    });
    chartRef.current = chart;
    onChartReady?.(chart);

    const asTime = (t: number) => t as UTCTimestamp;
    // The SUPPORTED way to pin a pane's y-axis range in lightweight-charts v4 is a series-level
    // autoscaleInfoProvider returning a fixed priceRange - not faking it with invisible padding
    // series (a fragile hack from an earlier version: it depended on undocumented autoscale
    // behavior around hidden series and could silently stop working on a library upgrade).
    const fixedRange = yRange ? { priceRange: { minValue: yRange.min, maxValue: yRange.max } } : null;
    let autoscaleAttached = false;
    const autoscaleOption = () =>
      fixedRange && !autoscaleAttached ? ((autoscaleAttached = true), { autoscaleInfoProvider: () => fixedRange }) : {};

    if (histogram && histogram.length) {
      const hist = chart.addHistogramSeries({ priceLineVisible: false, ...autoscaleOption() });
      hist.setData(histogram.map((p) => ({ time: asTime(p.time), value: p.value, color: p.color })));
    }
    for (const spec of lineSeries) {
      const line = chart.addLineSeries({
        color: spec.color, lineWidth: spec.lineWidth ?? 1.5, title: spec.title, priceLineVisible: false,
        ...autoscaleOption(),
      });
      line.setData(spec.data.map((p) => ({ time: asTime(p.time), value: p.value })));
    }
    const baseTimes = (lineSeries[0]?.data ?? histogram ?? []).map((p) => p.time);
    for (const g of guideLines) {
      // A guide line (e.g. RSI 70/30) is drawn as a flat line series across the visible data.
      if (baseTimes.length) {
        const flat = chart.addLineSeries({ color: g.color, lineWidth: 1, lineStyle: 2, priceLineVisible: false });
        flat.setData(baseTimes.map((time) => ({ time: asTime(time), value: g.value })));
      }
    }

    const resize = () => chart.applyOptions({ width: el.clientWidth });
    window.addEventListener("resize", resize);
    return () => {
      window.removeEventListener("resize", resize);
      onChartDestroy?.(chart);
      chart.remove();
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [lineSeries, histogram, guideLines, yRange, height]);

  return <div ref={containerRef} className="lwc-chart-host" style={{ width: "100%" }} />;
}
