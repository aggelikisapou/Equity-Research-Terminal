"use client";

import { useState, type ChangeEvent, type KeyboardEvent } from "react";

import type { PeerComparison as PeerComparisonData, PeerRow } from "@/lib/types";

function fx(v: number | null, d = 1): string {
  return v == null ? "N/A" : v.toFixed(d);
}
function fp(v: number | null): string {
  return v == null ? "N/A" : `${v.toFixed(1)}%`;
}

const SIGNAL_COLOR: Record<string, string> = {
  Undervalued: "var(--green)",
  Overvalued: "var(--red)",
  "Fairly Valued": "var(--accent)",
};

interface Props {
  data: PeerComparisonData;
  onPivot: (ticker: string) => void;
  onCustomPeersChange: (csv: string) => void;
  customPeersValue: string;
}

export default function PeerComparison({ data, onPivot, onCustomPeersChange, customPeersValue }: Props) {
  const [draft, setDraft] = useState(customPeersValue);
  const rows: PeerRow[] = [data.target, ...data.peers];

  return (
    <div className="card">
      <h4>Interactive Peer Comparison</h4>
      <p className="dim" style={{ marginBottom: 10 }}>
        Click a ticker to pivot the terminal, or type your own peers below.
      </p>
      <input
        className="ticker-input"
        placeholder="Custom peers, e.g. AMD, INTC, QCOM (max 6)"
        value={draft}
        onChange={(e: ChangeEvent<HTMLInputElement>) => setDraft(e.target.value)}
        onKeyDown={(e: KeyboardEvent<HTMLInputElement>) => { if (e.key === "Enter") onCustomPeersChange(draft); }}
        onBlur={() => onCustomPeersChange(draft)}
      />

      <table className="peer-table">
        <thead>
          <tr>
            <th>Ticker</th><th>P/E</th><th>Fwd P/E</th><th>P/B</th><th>Margin</th><th>ROE</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((r) => (
            <tr key={r.ticker}>
              <td>
                <button className="peer-ticker-btn" onClick={() => onPivot(r.ticker)}>{r.ticker}</button>
              </td>
              <td>{fx(r.pe)}</td>
              <td>{fx(r.forwardPe)}</td>
              <td>{fx(r.pb, 2)}</td>
              <td>{fp(r.operatingMarginPct)}</td>
              <td>{fp(r.roePct)}</td>
            </tr>
          ))}
        </tbody>
      </table>

      {data.signal && (
        <p style={{ marginTop: 12 }}>
          <strong>Relative Valuation Signal: </strong>
          <span style={{ color: SIGNAL_COLOR[data.signal] }}>{data.signal}</span>
          <span className="dim"> vs Peer Median P/E ({fx(data.medianPeerPe)})</span>
        </p>
      )}
      {data.allPeersExcluded && (
        <p style={{ color: "var(--amber)", fontSize: 12, marginTop: 4 }}>
          ⚠ None of these peers are within 0.3x-3x this company's market cap (or share its reporting
          currency) - shown anyway since no better match was available, but treat the valuation
          signal above with real skepticism.
        </p>
      )}
      {!data.allPeersExcluded && data.peersExcludedForSizeOrCurrency > 0 && (
        <p className="dim" style={{ fontSize: 12, marginTop: 4 }}>
          {data.peersExcludedForSizeOrCurrency} candidate(s) excluded as too large/small or a different currency.
        </p>
      )}
    </div>
  );
}
