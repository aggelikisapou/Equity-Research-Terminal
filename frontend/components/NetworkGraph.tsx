"use client";

import cytoscape, { type Core, type EdgeSingular, type EventObject } from "cytoscape";
import { useEffect, useRef, useState } from "react";

import { AbortedError, api } from "@/lib/api";
import type { NetworkGraph as NetworkGraphData, NetworkViewType } from "@/lib/types";

const VIEWS: { key: NetworkViewType; label: string }[] = [
  { key: "competitors", label: "Competitor Orbit" },
  { key: "splc", label: "Ecosystem (Suppliers / Partners)" },
];

/** Reads the dashboard's own CSS custom properties rather than hardcoding new colors, so the
 * graph always matches the existing palette exactly, including if it's themed differently later. */
function readThemeColors() {
  const s = getComputedStyle(document.documentElement);
  const v = (name: string, fallback: string) => s.getPropertyValue(name).trim() || fallback;
  return {
    accent: v("--accent", "#1e88e5"),
    green: v("--green", "#00e676"),
    amber: v("--amber", "#ff9800"),
    red: v("--red", "#ff3d57"),
    border: v("--border", "#1e3252"),
    text: v("--text", "#e0e6ed"),
    card: v("--card", "#131f33"),
  };
}

// Only 4 "data" colors exist in the theme (accent/green/amber/red) but there are now 5 node
// categories (Task 4 added strategic_partner), so strategic_partner reuses `accent` and is instead
// told apart by SHAPE (diamond vs. the default ellipse) rather than inventing a 5th color.
const TYPE_COLOR_VAR: Record<string, keyof ReturnType<typeof readThemeColors>> = {
  target: "accent", competitor: "red", supplier: "amber", customer: "green", strategic_partner: "accent",
};
const TYPE_SHAPE: Record<string, string> = {
  target: "ellipse", competitor: "ellipse", supplier: "ellipse", customer: "ellipse",
  strategic_partner: "diamond",
};

interface EdgeTooltip {
  x: number;
  y: number;
  label: string;
  summary: string | null;
  agreementDate: string | null;
  durationStatus: string | null;
}

function buildElements(graph: NetworkGraphData, colors: ReturnType<typeof readThemeColors>) {
  const nodes = graph.nodes.map((n) => {
    const base = n.type === "target" ? 56 : 34;
    const sizeFromCap = n.marketCap ? Math.max(24, Math.min(70, Math.sqrt(n.marketCap) / 4000)) : base;
    const sizeFromCentrality = n.centrality != null ? 30 + n.centrality * 40 : null;
    return {
      data: {
        id: n.id, label: n.label, size: sizeFromCentrality ?? sizeFromCap,
        color: colors[TYPE_COLOR_VAR[n.type]], shape: TYPE_SHAPE[n.type] ?? "ellipse",
      },
    };
  });
  const edges = graph.edges.map((e, i) => ({
    data: {
      id: `e${i}`, source: e.source, target: e.target, label: e.label ?? "",
      width: Math.max(1, e.weight * 2.5),
      relationshipSummary: e.relationshipSummary, agreementDate: e.agreementDate, durationStatus: e.durationStatus,
    },
  }));
  return [...nodes, ...edges];
}

export default function NetworkGraph({ ticker }: { ticker: string }) {
  const [view, setView] = useState<NetworkViewType>("competitors");
  const [graph, setGraph] = useState<NetworkGraphData | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [tooltip, setTooltip] = useState<EdgeTooltip | null>(null);
  const containerRef = useRef<HTMLDivElement>(null);
  const cyRef = useRef<Core | null>(null);

  useEffect(() => {
    const controller = new AbortController();
    setError(null);
    api.getNetwork(ticker, view, controller.signal)
      .then(setGraph)
      .catch((e) => { if (e instanceof AbortedError) return; setError("Could not load the network graph for this ticker."); });
    return () => controller.abort();
  }, [ticker, view]);

  useEffect(() => {
    const el = containerRef.current;
    if (!el || !graph) return;
    const colors = readThemeColors();

    const cy = cytoscape({
      container: el,
      elements: buildElements(graph, colors),
      style: [
        {
          selector: "node",
          style: {
            "background-color": "data(color)",
            "shape": "data(shape)",
            "label": "data(label)",
            "width": "data(size)",
            "height": "data(size)",
            "color": colors.text,
            "font-size": 10,
            "text-valign": "bottom",
            "text-margin-y": 6,
            "border-width": 2,
            "border-color": colors.card,
          },
        },
        {
          selector: "edge",
          style: {
            "width": "data(width)",
            "line-color": colors.border,
            "target-arrow-color": colors.border,
            "target-arrow-shape": graph.viewType === "splc" ? "triangle" : "none",
            "curve-style": "bezier",
            "opacity": 0.7,
          },
        },
        // Edge hover feedback (Task 4): the line itself brightens on hover so it's clear which
        // edge the tooltip is describing, especially once several edges converge on one node.
        {
          selector: "edge:active, edge.hovered",
          style: { "line-color": colors.accent, "target-arrow-color": colors.accent, "opacity": 1, "width": 3 },
        },
      ],
      layout: { name: "cose", animate: false, padding: 30 },
      userZoomingEnabled: true,
      userPanningEnabled: true,
      boxSelectionEnabled: false,
    });
    cyRef.current = cy;

    const showTooltip = (edge: EdgeSingular, x: number, y: number) => {
      const d = edge.data();
      edge.addClass("hovered");
      setTooltip({
        x, y, label: d.label || "Relationship",
        summary: d.relationshipSummary ?? null, agreementDate: d.agreementDate ?? null,
        durationStatus: d.durationStatus ?? null,
      });
    };
    cy.on("mouseover", "edge", (evt: EventObject) => showTooltip(evt.target, evt.renderedPosition.x, evt.renderedPosition.y));
    cy.on("mousemove", "edge", (evt: EventObject) => showTooltip(evt.target, evt.renderedPosition.x, evt.renderedPosition.y));
    cy.on("mouseout", "edge", (evt: EventObject) => {
      evt.target.removeClass("hovered");
      setTooltip(null);
    });

    const resize = () => cy.resize();
    window.addEventListener("resize", resize);
    return () => {
      window.removeEventListener("resize", resize);
      cy.destroy();
    };
  }, [graph]);

  return (
    <div className="card">
      <h4>
        Network &amp; Ecosystem
        {graph?.isMockData && <span className="mock-badge">MOCK DATA</span>}
      </h4>
      <div className="pill-row">
        {VIEWS.map((v) => (
          <button key={v.key} className={`pill ${view === v.key ? "active" : ""}`.trim()} onClick={() => setView(v.key)}>
            {v.label}
          </button>
        ))}
      </div>

      {error && <p className="dim">{error}</p>}
      <div className="network-graph-container" ref={containerRef}>
        {tooltip && (
          <div className="network-edge-tooltip" style={{ left: tooltip.x, top: tooltip.y }}>
            <strong>{tooltip.label}</strong>
            {tooltip.summary && <p style={{ margin: "6px 0 0" }}>{tooltip.summary}</p>}
            {(tooltip.agreementDate || tooltip.durationStatus) && (
              <div className="network-edge-tooltip-meta">
                {tooltip.agreementDate && <span>Agreement: {tooltip.agreementDate}</span>}
                {tooltip.durationStatus && <span>{tooltip.durationStatus}</span>}
              </div>
            )}
          </div>
        )}
      </div>

      <div className="network-legend">
        {view === "competitors" ? (
          <>
            <span><span className="network-legend-dot" style={{ background: "var(--accent)" }} />Target (node size ~ market cap)</span>
            <span><span className="network-legend-dot" style={{ background: "var(--red)" }} />Competitor</span>
          </>
        ) : (
          <>
            <span><span className="network-legend-dot" style={{ background: "var(--accent)" }} />Target</span>
            <span><span className="network-legend-dot" style={{ background: "var(--amber)" }} />Supplier (tier 1/2)</span>
            <span><span className="network-legend-dot" style={{ background: "var(--green)" }} />Customer</span>
            <span><span className="network-legend-dot" style={{ background: "var(--accent)", borderRadius: 2, transform: "rotate(45deg)" }} />Strategic Partner (diamond)</span>
          </>
        )}
      </div>
      <p className="dim" style={{ marginTop: 6 }}>Hover any connection for relationship details.</p>
    </div>
  );
}
