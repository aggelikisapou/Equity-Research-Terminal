"use client";

import { useEffect, useMemo, useState } from "react";
import {
  Area, Bar, BarChart, CartesianGrid, Cell, ComposedChart, Line, ReferenceLine, ResponsiveContainer,
  Tooltip, XAxis, YAxis,
} from "recharts";

import { AbortedError, api } from "@/lib/api";
import type { DcfParams, DriftMode, MonteCarloResult } from "@/lib/types";

const GREEN = "#00e676";
const RED = "#ff3d57";
const BLUE = "#1e88e5";

// A curated, vibrant palette for the spaghetti plot - distinct enough from each other to read as
// separate trajectories against the dark navy background, cycling via index % length for however
// many sample paths the backend returns (currently up to 60; see routes/montecarlo.py).
const SPAGHETTI_PALETTE = [
  "#00e5ff", "#ff6ec7", "#ffd740", "#69f0ae", "#b388ff", "#ff8a65",
  "#40c4ff", "#f06292", "#d4e157", "#ff5252", "#64ffda", "#ba68c8",
  "#ffab40", "#4fc3f7",
];

type View = "Bell Curve" | "Tornado Diagram" | "Fan Chart" | "Spaghetti Plot";
const VIEWS: View[] = ["Fan Chart", "Bell Curve", "Tornado Diagram", "Spaghetti Plot"];

const DRIFT_MODES: { key: DriftMode; label: string }[] = [
  { key: "risk_neutral", label: "Risk-Neutral (default)" },
  { key: "historical", label: "Historical Trend" },
];

const axisProps = { stroke: "#8a99a8", fontSize: 11, tickLine: false, axisLine: { stroke: "#1e3252" } };

function money(v: number): string {
  return `$${v.toFixed(0)}`;
}

/** Wide-format dataset for a spaghetti plot: one row per trading day, one column per path. */
function buildSpaghettiData(paths: number[][]) {
  if (!paths.length) return [];
  const days = paths[0].length;
  const rows: Record<string, number>[] = [];
  for (let d = 0; d < days; d++) {
    const row: Record<string, number> = { day: d };
    paths.forEach((p, i) => { row[`p${i}`] = p[d]; });
    rows.push(row);
  }
  return rows;
}

function buildFanData(pct: Record<string, number[]>) {
  const days = pct.p50.length;
  return Array.from({ length: days }, (_, d) => ({
    day: d,
    outer: [pct.p5[d], pct.p95[d]] as [number, number],
    inner: [pct.p25[d], pct.p75[d]] as [number, number],
    median: pct.p50[d],
  }));
}

export default function MonteCarloPanel({ ticker, dcfParams }: { ticker: string; dcfParams: DcfParams }) {
  const [view, setView] = useState<View>("Fan Chart");
  const [driftMode, setDriftMode] = useState<DriftMode>("risk_neutral");
  const [data, setData] = useState<MonteCarloResult | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!ticker) return;
    const controller = new AbortController();
    setError(null);
    api.getMonteCarlo(ticker, dcfParams, driftMode, controller.signal)
      .then(setData)
      .catch((e) => { if (e instanceof AbortedError) return; setError("Could not run the Monte Carlo simulation for this ticker."); });
    return () => controller.abort();
  }, [ticker, dcfParams, driftMode]);

  const spaghettiData = useMemo(
    () => (view === "Spaghetti Plot" && data?.samplePaths ? buildSpaghettiData(data.samplePaths) : []),
    [view, data?.samplePaths],
  );
  const fanData = useMemo(
    () => (view === "Fan Chart" && data?.pathPercentiles ? buildFanData(data.pathPercentiles) : []),
    [view, data?.pathPercentiles],
  );
  const tornadoData = useMemo(
    () =>
      Object.entries(data?.sensitivities ?? {})
        .map(([variable, impact]) => ({ variable, impact }))
        .sort((a, b) => Math.abs(a.impact) - Math.abs(b.impact)),
    [data?.sensitivities],
  );

  if (error) {
    return (
      <div className="card">
        <h4>Monte Carlo Simulation (10k Iterations)</h4>
        <p className="dim">{error}</p>
      </div>
    );
  }
  if (!data) {
    return (
      <div className="card">
        <h4>Monte Carlo Simulation (10k Iterations)</h4>
        <p className="dim">Loading...</p>
      </div>
    );
  }

  return (
    <div className="card">
      <h4>Monte Carlo Simulation (10k Iterations)</h4>

      <div className="pill-row">
        {DRIFT_MODES.map((d) => (
          <button key={d.key} className={`pill ${driftMode === d.key ? "active" : ""}`.trim()} onClick={() => setDriftMode(d.key)}>
            {d.label}
          </button>
        ))}
      </div>
      {driftMode === "historical" && (
        <p style={{ color: "var(--amber)", fontSize: 12, margin: "0 0 10px" }}>
          ⚠ Historical Trend uses this ticker's own trailing 1-year average daily return as the drift.
          This mechanically extrapolates recent momentum (e.g. a stock that just fell sharply will show
          a median path that keeps falling) - it is <strong>not a forecast</strong>.
          {data.driftAnnualPct != null && ` Current annualized drift: ${data.driftAnnualPct >= 0 ? "+" : ""}${data.driftAnnualPct}%.`}
        </p>
      )}

      <div className="pill-row">
        {VIEWS.map((v) => (
          <button key={v} className={`pill ${view === v ? "active" : ""}`.trim()} onClick={() => setView(v)}>
            {v}
          </button>
        ))}
      </div>

      <ResponsiveContainer width="100%" height={230}>
        {view === "Bell Curve" ? (
          <BarChart data={data.valueHistogram}>
            <CartesianGrid stroke="#1e3252" vertical={false} />
            <XAxis dataKey="x" tickFormatter={money} {...axisProps} />
            <YAxis {...axisProps} />
            <Tooltip
              contentStyle={{ background: "#131f33", border: "1px solid #1e3252" }}
              labelFormatter={(v: number) => `~${money(Number(v))}`}
            />
            <Bar dataKey="count" fill={BLUE} />
            <ReferenceLine x={data.p10} stroke={RED} strokeDasharray="4 3" label={{ value: "Bear", fill: RED, fontSize: 11 }} />
            <ReferenceLine x={data.p50} stroke="#fff" label={{ value: "Base", fill: "#fff", fontSize: 11 }} />
            <ReferenceLine x={data.p90} stroke={GREEN} strokeDasharray="4 3" label={{ value: "Bull", fill: GREEN, fontSize: 11 }} />
          </BarChart>
        ) : view === "Tornado Diagram" ? (
          <BarChart data={tornadoData} layout="vertical" margin={{ left: 40 }}>
            <CartesianGrid stroke="#1e3252" horizontal={false} />
            <XAxis type="number" domain={[-1, 1]} {...axisProps} />
            <YAxis type="category" dataKey="variable" {...axisProps} width={120} />
            <Tooltip contentStyle={{ background: "#131f33", border: "1px solid #1e3252" }} />
            <ReferenceLine x={0} stroke="#1e3252" />
            <Bar dataKey="impact">
              {tornadoData.map((d) => (
                <Cell key={d.variable} fill={d.impact >= 0 ? GREEN : RED} />
              ))}
            </Bar>
          </BarChart>
        ) : view === "Fan Chart" ? (
          <ComposedChart data={fanData}>
            <CartesianGrid stroke="#1e3252" vertical={false} />
            <XAxis dataKey="day" {...axisProps} label={{ value: "Trading days ahead", fill: "#8a99a8", fontSize: 11, dy: 10 }} />
            <YAxis tickFormatter={money} {...axisProps} />
            <Tooltip contentStyle={{ background: "#131f33", border: "1px solid #1e3252" }} formatter={(v: number | [number, number]) => (Array.isArray(v) ? v.map(money).join(" - ") : money(Number(v)))} />
            <Area dataKey="outer" stroke="none" fill="rgba(30,136,229,0.15)" />
            <Area dataKey="inner" stroke="none" fill="rgba(30,136,229,0.30)" />
            <Line dataKey="median" stroke="#fff" strokeWidth={2} dot={false} name="Median" />
          </ComposedChart>
        ) : (
          <ComposedChart data={spaghettiData}>
            <CartesianGrid stroke="#1e3252" vertical={false} />
            <XAxis dataKey="day" {...axisProps} />
            <YAxis tickFormatter={money} {...axisProps} />
            <Tooltip contentStyle={{ background: "#131f33", border: "1px solid #1e3252" }} formatter={(v: number) => money(Number(v))} />
            {/* Each path gets a DISTINCT color from SPAGHETTI_PALETTE (cycling via modulo) - the
                previous version passed the same `stroke={BLUE}` constant to every <Line>, so all
                60 paths rendered identically and the "spaghetti" look was really just one thick
                translucent blue band. */}
            {data.samplePaths?.map((_, i) => (
              <Line
                key={i} dataKey={`p${i}`}
                stroke={SPAGHETTI_PALETTE[i % SPAGHETTI_PALETTE.length]}
                strokeOpacity={0.6} strokeWidth={1} dot={false} isAnimationActive={false}
              />
            ))}
          </ComposedChart>
        )}
      </ResponsiveContainer>

      <table className="mc-summary">
        <thead>
          <tr><th>Bearish (10th)</th><th>Median (50th)</th><th>Bullish (90th)</th></tr>
        </thead>
        <tbody>
          <tr>
            <td>{money(data.p10)}</td>
            <td className="median">{money(data.p50)}</td>
            <td>{money(data.p90)}</td>
          </tr>
        </tbody>
      </table>
    </div>
  );
}
