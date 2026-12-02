"use client";

import type { ChangeEvent } from "react";

import type { DcfParams, DcfResult } from "@/lib/types";

const PRESETS: Record<string, { wacc: number; termG: number; marginMult: number }> = {
  "Consensus Base": { wacc: 8.5, termG: 2.5, marginMult: 1.0 },
  "Recession Shock": { wacc: 11.0, termG: 1.0, marginMult: 0.8 },
  "Tech Boom": { wacc: 7.5, termG: 3.5, marginMult: 1.2 },
};

interface Props {
  params: DcfParams;
  defaultMargin: number;
  onChange: (params: DcfParams) => void;
  exportUrl: string;
  dcf: DcfResult | null;
}

export default function DcfControls({ params, defaultMargin, onChange, exportUrl, dcf }: Props) {
  const applyPreset = (name: string) => {
    const preset = PRESETS[name];
    const margin = Math.min(60, Math.max(1, Math.round(defaultMargin * preset.marginMult * 10) / 10));
    onChange({ waccPct: preset.wacc, termGPct: preset.termG, marginPct: margin });
  };

  return (
    <div className="card">
      <h4>Interactive DCF Valuation Assumptions</h4>

      <div className="pill-row">
        {Object.keys(PRESETS).map((name) => (
          <button key={name} className="pill" onClick={() => applyPreset(name)}>
            {name}
          </button>
        ))}
      </div>

      <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(200px, 1fr))", gap: 16 }}>
        <label className="slider-row">
          WACC / Discount Rate <span className="slider-value">{params.waccPct.toFixed(1)}%</span>
          <input
            type="range" min={4} max={16} step={0.1} value={params.waccPct}
            onChange={(e: ChangeEvent<HTMLInputElement>) => onChange({ ...params, waccPct: parseFloat(e.target.value) })}
          />
        </label>
        <label className="slider-row">
          Terminal Growth Rate (g) <span className="slider-value">{params.termGPct.toFixed(1)}%</span>
          <input
            type="range" min={0.5} max={5} step={0.1} value={params.termGPct}
            onChange={(e: ChangeEvent<HTMLInputElement>) => onChange({ ...params, termGPct: parseFloat(e.target.value) })}
          />
        </label>
        <label className="slider-row">
          Target Operating Margin <span className="slider-value">{params.marginPct.toFixed(1)}%</span>
          <input
            type="range" min={1} max={60} step={0.5} value={params.marginPct}
            onChange={(e: ChangeEvent<HTMLInputElement>) => onChange({ ...params, marginPct: parseFloat(e.target.value) })}
          />
        </label>
      </div>

      {dcf && (
        <div className="dim" style={{ marginTop: 12, display: "flex", flexDirection: "column", gap: 4 }}>
          {dcf.waccWasClamped && (
            <p style={{ color: "var(--amber)", margin: 0 }}>
              ⚠ WACC floored to {dcf.effectiveWacc.toFixed(2)}% (your {dcf.wacc.toFixed(1)}% is at or below
              the terminal growth rate, which breaks the Gordon-growth math) - the value below uses
              {" "}{dcf.effectiveWacc.toFixed(2)}%, not the slider's {dcf.wacc.toFixed(1)}%.
            </p>
          )}
          <p style={{ margin: 0 }}>
            Cash flow basis:{" "}
            {dcf.cashFlowBasis === "unlevered_fcf_per_share"
              ? "real Unlevered Free Cash Flow / share (OCF + after-tax interest - CapEx - the correct basis for a WACC-discounted DCF)"
              : dcf.cashFlowBasis === "reported_fcf_per_share"
              ? "reported (levered) Free Cash Flow / share - a weaker fallback, since WACC assumes an unlevered cash flow"
              : "trailing EPS (no reported FCF available - a weaker proxy, since net income excludes D&A, capex and working-capital changes)"}
            {" · "}Terminal value is {dcf.terminalValueSharePct.toFixed(0)}% of this valuation.
          </p>
        </div>
      )}

      <div style={{ marginTop: 14 }}>
        {/* A plain <a> download keeps this a zero-JS, zero-extra-request action; the browser
            streams the FastAPI StreamingResponse straight to disk. */}
        <a className="btn" href={exportUrl} download>
          Export Live DCF Model to Excel
        </a>
      </div>
    </div>
  );
}
