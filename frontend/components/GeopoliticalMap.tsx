"use client";

import { useState } from "react";
import {
  ComposableMap, Geographies, Geography, Marker, ZoomableGroup,
} from "react-simple-maps";

// Public, CDN-hosted world topology used throughout react-simple-maps' own documentation/examples.
// Fetched client-side by <Geographies> at render time - no local map file is bundled with this app.
const GEO_URL = "https://cdn.jsdelivr.net/npm/world-atlas@2/countries-110m.json";

// Minimal local shapes for react-simple-maps' render-prop callbacks (kept loose deliberately -
// the full upstream types pull in d3-geo generics that add noise without adding real safety here).
interface GeoFeature { rsmKey: string; [key: string]: unknown; }
interface MapPosition { coordinates: [number, number]; zoom: number; }

type EventCategory = "Tariff" | "Sanctions" | "Transit Route" | "Policy";

interface GeoEvent {
  id: string;
  name: string;
  coordinates: [number, number]; // [longitude, latitude]
  category: EventCategory;
  headline: string;
  summary: string;
  marketTransmission: string[];
  sourceName: string;
  sourceUrl: string;
  date: string;
}

// STRUCTURED MOCK DATA (Task 6 explicitly asks for this, not a live feed - there is no free,
// reliable real-time geopolitical-event API wired into this project). Deliberately scoped to
// macro/geopolitical developments only (tariffs, embargoes, transit-route risk, policy) - no
// single-company news, per the brief. Source links point to the general top-level domain of a
// real, legitimate outlet/agency (not a fabricated specific article URL, since that would risk
// presenting invented content as if it were a real, verifiable report).
const GEO_EVENTS: GeoEvent[] = [
  {
    id: "hormuz", name: "Strait of Hormuz", coordinates: [56.25, 26.57], category: "Transit Route",
    headline: "Tanker insurance premiums rise amid regional naval tensions",
    summary: "War-risk insurance premiums for tankers transiting the Strait of Hormuz have climbed "
            + "as regional naval activity increases. Roughly a fifth of global oil and a large share "
            + "of global LNG trade pass through this chokepoint, so even a temporary slowdown in "
            + "transit times propagates quickly into spot energy prices.",
    marketTransmission: ["Brent/WTI crude spot prices", "Tanker freight and war-risk insurance rates",
                         "LNG spot prices (esp. Asia)", "Energy-sector equities and energy ETFs"],
    sourceName: "U.S. Energy Information Administration (sample link)", sourceUrl: "https://www.eia.gov",
    date: "2026-09-18",
  },
  {
    id: "suez", name: "Suez Canal", coordinates: [32.55, 30.5], category: "Transit Route",
    headline: "Container lines extend Cape of Good Hope rerouting",
    summary: "Major container carriers have extended voluntary rerouting of Asia-Europe services "
            + "around the Cape of Good Hope rather than the Suez Canal, adding 7-10 days of transit "
            + "time per voyage. The resulting capacity absorption has kept spot freight rates "
            + "elevated on the affected trade lanes.",
    marketTransmission: ["Container spot freight rates", "Global shipping/logistics equities",
                         "Input-cost inflation for European importers", "Suez Canal Authority transit revenue"],
    sourceName: "Reuters (sample link)", sourceUrl: "https://www.reuters.com",
    date: "2026-08-22",
  },
  {
    id: "iran", name: "Iran", coordinates: [51.39, 35.69], category: "Sanctions",
    headline: "Expanded secondary sanctions target crude export intermediaries",
    summary: "An expanded round of secondary sanctions targets shipping and financial intermediaries "
            + "involved in moving sanctioned crude to export markets. Analysts expect the practical "
            + "effect on realized export volumes to be partial, mirroring past enforcement cycles, "
            + "but compliance costs for counterparties have risen.",
    marketTransmission: ["Crude oil spot/forward curves", "Shadow-fleet tanker day rates",
                         "Regional currency and sovereign-risk spreads"],
    sourceName: "U.S. Department of the Treasury (sample link)", sourceUrl: "https://home.treasury.gov",
    date: "2026-07-30",
  },
  {
    id: "uae", name: "United Arab Emirates", coordinates: [54.37, 24.45], category: "Policy",
    headline: "Expanded free-trade and critical-minerals agreements signed",
    summary: "New bilateral trade and critical-minerals supply agreements aim to diversify sourcing "
            + "away from more geopolitically exposed routes. The agreements include preferential "
            + "tariff treatment for processed battery and semiconductor materials.",
    marketTransmission: ["Battery-metals and rare-earth pricing", "Regional sovereign wealth fund flows",
                         "Logistics/free-zone real estate demand"],
    sourceName: "Reuters (sample link)", sourceUrl: "https://www.reuters.com",
    date: "2026-09-02",
  },
  {
    id: "europe", name: "European Union", coordinates: [4.35, 50.85], category: "Tariff",
    headline: "Carbon Border Adjustment Mechanism enforcement phase begins",
    summary: "The EU's carbon border tariff moves from reporting-only to full financial enforcement "
            + "on a wider set of imported goods categories. Exporters into the EU without equivalent "
            + "domestic carbon pricing face a new landed-cost headwind.",
    marketTransmission: ["EU import input costs across steel/cement/aluminum", "Carbon credit (EU ETS) pricing",
                         "Trade-exposed EU manufacturers' margins"],
    sourceName: "European Commission (sample link)", sourceUrl: "https://ec.europa.eu",
    date: "2026-10-01",
  },
  {
    id: "usa", name: "United States", coordinates: [-77.03, 38.89], category: "Tariff",
    headline: "Tariff schedule revisions on select strategic-sector imports",
    summary: "Revised tariff schedules affect a defined list of strategic-sector imports, with a "
            + "phase-in period for existing supply contracts. The scope is narrower than earlier "
            + "proposals but still raises landed costs for the affected import categories.",
    marketTransmission: ["Affected-sector input costs and margins", "USD trade-partner currency pairs",
                         "Reshoring-linked industrial and automation equities"],
    sourceName: "Office of the U.S. Trade Representative (sample link)", sourceUrl: "https://ustr.gov",
    date: "2026-09-25",
  },
];

const CATEGORY_COLOR: Record<EventCategory, string> = {
  Tariff: "var(--amber)", Sanctions: "var(--red)", "Transit Route": "var(--accent)", Policy: "var(--green)",
};

export default function GeopoliticalMap() {
  const [center, setCenter] = useState<[number, number]>([20, 20]);
  const [zoom, setZoom] = useState(1);
  const [selected, setSelected] = useState<GeoEvent | null>(null);

  const focusEvent = (event: GeoEvent) => {
    setCenter(event.coordinates);
    setZoom(4);
    setSelected(event);
  };
  const reset = () => {
    setCenter([20, 20]);
    setZoom(1);
    setSelected(null);
  };

  return (
    <div className="card">
      <h4>
        Geopolitical Risk Map
        <span className="mock-badge">MOCK DATA</span>
      </h4>
      <p className="dim" style={{ marginBottom: 10 }}>
        Macro/geopolitical developments only (tariffs, sanctions, transit-route risk, policy) - no
        single-company news. Click a marker to zoom in and see details.
      </p>

      <div className="geo-map-container">
        <ComposableMap
          projectionConfig={{ scale: 148 }}
          style={{ width: "100%", height: "100%" }}
        >
          <ZoomableGroup
            center={center} zoom={zoom}
            onMoveEnd={({ coordinates, zoom: z }: MapPosition) => { setCenter(coordinates); setZoom(z); }}
          >
            <Geographies geography={GEO_URL}>
              {({ geographies }: { geographies: GeoFeature[] }) =>
                geographies.map((geo: GeoFeature) => (
                  <Geography
                    key={geo.rsmKey}
                    geography={geo}
                    style={{
                      default: { fill: "var(--card)", stroke: "var(--border)", strokeWidth: 0.5, outline: "none" },
                      hover: { fill: "var(--border)", stroke: "var(--border)", strokeWidth: 0.5, outline: "none" },
                      pressed: { fill: "var(--border)", stroke: "var(--border)", strokeWidth: 0.5, outline: "none" },
                    }}
                  />
                ))
              }
            </Geographies>

            {GEO_EVENTS.map((event) => (
              <Marker key={event.id} coordinates={event.coordinates} onClick={() => focusEvent(event)}>
                <circle className="geo-marker-pulse" r={9} />
                <circle className="geo-marker-dot" r={5} fill={CATEGORY_COLOR[event.category]} />
              </Marker>
            ))}
          </ZoomableGroup>
        </ComposableMap>

        {selected && (
          <div className="geo-drawer">
            <button className="geo-drawer-close" onClick={reset}>✕ Close</button>
            <span className="geo-category-badge">{selected.category}</span>
            <h4 style={{ marginTop: 10 }}>{selected.name}</h4>
            <p className="dim" style={{ marginTop: -6, marginBottom: 10 }}>{selected.date}</p>
            <p style={{ fontWeight: 600, marginBottom: 6 }}>{selected.headline}</p>
            <p style={{ fontSize: 13, lineHeight: 1.5 }}>{selected.summary}</p>

            <p className="dim" style={{ marginTop: 14, marginBottom: 0 }}>Market transmission channels</p>
            <ul className="geo-transmission-list">
              {selected.marketTransmission.map((ch) => <li key={ch}>{ch}</li>)}
            </ul>

            <a
              href={selected.sourceUrl} target="_blank" rel="noopener noreferrer"
              className="btn" style={{ display: "inline-block", marginTop: 16, textDecoration: "none" }}
            >
              Read Source →
            </a>
            <p className="dim" style={{ fontSize: 11, marginTop: 6 }}>{selected.sourceName}</p>
          </div>
        )}
      </div>

      <div className="network-legend" style={{ marginTop: 10 }}>
        {(Object.keys(CATEGORY_COLOR) as EventCategory[]).map((cat) => (
          <span key={cat}>
            <span className="network-legend-dot" style={{ background: CATEGORY_COLOR[cat] }} />{cat}
          </span>
        ))}
      </div>
    </div>
  );
}
