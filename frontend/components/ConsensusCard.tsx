"use client";

import { Bar, BarChart, CartesianGrid, Cell, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";

import type { ConsensusData } from "@/lib/types";
import KpiGrid, { type KpiCardData } from "./KpiGrid";

const GREEN = "#00e676";
const RED = "#ff3d57";
const axisProps = { stroke: "#8a99a8", fontSize: 11, tickLine: false, axisLine: { stroke: "#1e3252" } };

function momentumLabel(score: number | null): { text: string; cls: string } {
  if (score == null) return { text: "N/A", cls: "neutral" };
  if (score > 0.15) return { text: "Improving", cls: "pos" };
  if (score < -0.15) return { text: "Deteriorating", cls: "neg" };
  return { text: "Stable", cls: "neutral" };
}

export default function ConsensusCard({ data, currentPrice }: { data: ConsensusData; currentPrice: number }) {
  const { low, mean, median, high, numAnalysts } = data.priceTarget;
  const hasRange = low != null && high != null && high > low;
  const span = hasRange ? (high as number) - (low as number) : 0;
  const pctOf = (v: number | null) => (hasRange && v != null ? ((v - (low as number)) / span) * 100 : null);

  const kpis: KpiCardData[] = [
    { label: "Forward EPS", value: data.forwardEps != null ? `$${data.forwardEps.toFixed(2)}` : "N/A" },
    { label: "Forward Revenue", value: data.forwardRevenue != null ? `$${(data.forwardRevenue / 1e9).toFixed(1)}B` : "N/A" },
    { label: "Analyst Coverage", value: numAnalysts != null ? `${numAnalysts} analysts` : "N/A" },
  ];

  const m30 = momentumLabel(data.revisionMomentum.netMomentum30d);
  const m90 = momentumLabel(data.revisionMomentum.netMomentum90d);

  return (
    <div className="card">
      <h4>
        Sell-Side Consensus
        {data.isMockData && <span className="mock-badge">MOCK DATA</span>}
      </h4>

      <KpiGrid cards={kpis} />

      <p className="dim" style={{ marginTop: 10, marginBottom: 0 }}>Historical Earnings Surprise</p>
      <ResponsiveContainer width="100%" height={160}>
        <BarChart data={data.earningsSurprises}>
          <CartesianGrid stroke="#1e3252" vertical={false} />
          <XAxis dataKey="period" {...axisProps} />
          <YAxis {...axisProps} tickFormatter={(v: number) => `${v}%`} />
          <Tooltip
            contentStyle={{ background: "#131f33", border: "1px solid #1e3252" }}
            formatter={(v: number) => `${v > 0 ? "+" : ""}${v}%`}
          />
          <Bar dataKey="surprisePct">
            {data.earningsSurprises.map((s, i) => (
              <Cell key={i} fill={(s.surprisePct ?? 0) >= 0 ? GREEN : RED} />
            ))}
          </Bar>
        </BarChart>
      </ResponsiveContainer>

      <p className="dim" style={{ marginTop: 14, marginBottom: 0 }}>Forward Consensus Price Target</p>
      {hasRange ? (
        <div style={{ padding: "0 4px" }}>
          <div className="range-bar-track">
            {mean != null && <div className="range-bar-marker" style={{ left: `${pctOf(mean)}%` }} title={`Mean: $${mean}`} />}
            {median != null && <div className="range-bar-marker median" style={{ left: `${pctOf(median)}%` }} title={`Median: $${median}`} />}
            <div className="range-bar-marker" style={{ left: `${Math.max(0, Math.min(100, ((currentPrice - (low as number)) / span) * 100))}%`, background: "#fff", opacity: 0.5 }} title={`Current: $${currentPrice.toFixed(2)}`} />
          </div>
          <div className="range-bar-labels">
            <span>Low ${low?.toFixed(0)}</span>
            <span>Mean ${mean?.toFixed(0)} / Median ${median?.toFixed(0)}</span>
            <span>High ${high?.toFixed(0)}</span>
          </div>
        </div>
      ) : (
        <p className="dim">No analyst price target data available.</p>
      )}

      <p className="dim" style={{ marginTop: 14, marginBottom: 4 }}>Earnings Revision Momentum</p>
      <div style={{ display: "flex", gap: 24, flexWrap: "wrap" }}>
        <div>
          <span className="dim">30-Day: </span>
          <span className={`momentum-badge ${m30.cls}`}>{m30.text}</span>
          <span className="dim"> ({data.revisionMomentum.upRevisions30d ?? 0}↑ / {data.revisionMomentum.downRevisions30d ?? 0}↓)</span>
        </div>
        <div>
          <span className="dim">90-Day: </span>
          <span className={`momentum-badge ${m90.cls}`}>{m90.text}</span>
          <span className="dim"> ({data.revisionMomentum.upRevisions90d ?? 0}↑ / {data.revisionMomentum.downRevisions90d ?? 0}↓)</span>
        </div>
      </div>
    </div>
  );
}
