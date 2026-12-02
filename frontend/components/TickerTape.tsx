"use client";

import { useEffect, useState, type ChangeEvent, type KeyboardEvent, type MouseEvent } from "react";

import { AbortedError, api } from "@/lib/api";
import { DEFAULT_TICKER_TAPE_SYMBOLS, type TickerTapeQuote } from "@/lib/types";

const STORAGE_KEY = "fmt_ticker_tape_symbols";
const REFRESH_MS = 30_000;

function loadSymbols(): string[] {
  // Guard for SSR: localStorage only exists in the browser, and this must run after hydration
  // (inside useEffect, not during render) to avoid a server/client markup mismatch.
  if (typeof window === "undefined") return DEFAULT_TICKER_TAPE_SYMBOLS;
  try {
    const raw = window.localStorage.getItem(STORAGE_KEY);
    if (!raw) return DEFAULT_TICKER_TAPE_SYMBOLS;
    const parsed = JSON.parse(raw);
    return Array.isArray(parsed) && parsed.length > 0 ? parsed : DEFAULT_TICKER_TAPE_SYMBOLS;
  } catch {
    return DEFAULT_TICKER_TAPE_SYMBOLS;
  }
}

function saveSymbols(symbols: string[]) {
  try {
    window.localStorage.setItem(STORAGE_KEY, JSON.stringify(symbols));
  } catch {
    // Storage can be unavailable (private browsing, quota) - the tape still works for this
    // session, it just won't persist. Not worth surfacing as an error to the user.
  }
}

function fmtPrice(v: number | null): string {
  return v == null ? "—" : v.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 });
}
function fmtChangePct(v: number | null): string {
  return v == null ? "" : `${v >= 0 ? "+" : ""}${v.toFixed(2)}%`;
}

function ConfigModal({ symbols, onChange, onClose }: {
  symbols: string[]; onChange: (s: string[]) => void; onClose: () => void;
}) {
  const [draft, setDraft] = useState("");

  const add = () => {
    const sym = draft.trim().toUpperCase();
    if (!sym || symbols.includes(sym)) return;
    onChange([...symbols, sym]);
    setDraft("");
  };
  const remove = (sym: string) => onChange(symbols.filter((s) => s !== sym));
  const move = (index: number, dir: -1 | 1) => {
    const next = [...symbols];
    const swapWith = index + dir;
    if (swapWith < 0 || swapWith >= next.length) return;
    [next[index], next[swapWith]] = [next[swapWith], next[index]];
    onChange(next);
  };

  return (
    <div className="ticker-tape-modal-backdrop" onClick={onClose}>
      <div className="ticker-tape-modal" onClick={(e: MouseEvent) => e.stopPropagation()}>
        <h4 style={{ marginTop: 0 }}>Ticker Tape Settings</h4>
        <p className="dim" style={{ marginTop: -6 }}>Add, remove, or reorder the symbols shown in the scrolling bar.</p>

        <div style={{ display: "flex", gap: 6, margin: "10px 0 14px" }}>
          <input
            className="ticker-input" style={{ marginBottom: 0 }}
            placeholder="e.g. AAPL, ^VIX, BTC-USD" value={draft}
            onChange={(e: ChangeEvent<HTMLInputElement>) => setDraft(e.target.value)}
            onKeyDown={(e: KeyboardEvent<HTMLInputElement>) => { if (e.key === "Enter") add(); }}
          />
          <button className="btn" onClick={add}>Add</button>
        </div>

        {symbols.map((sym, i) => (
          <div className="ticker-tape-modal-row" key={sym}>
            <span>{sym}</span>
            <span className="ticker-tape-modal-row-btns">
              <button onClick={() => move(i, -1)} disabled={i === 0} title="Move up">↑</button>
              <button onClick={() => move(i, 1)} disabled={i === symbols.length - 1} title="Move down">↓</button>
              <button onClick={() => remove(sym)} title="Remove">✕</button>
            </span>
          </div>
        ))}

        <div style={{ display: "flex", justifyContent: "space-between", marginTop: 16 }}>
          <button className="btn secondary" onClick={() => onChange(DEFAULT_TICKER_TAPE_SYMBOLS)}>Reset to Default</button>
          <button className="btn" onClick={onClose}>Done</button>
        </div>
      </div>
    </div>
  );
}

export default function TickerTape() {
  const [symbols, setSymbols] = useState<string[]>(DEFAULT_TICKER_TAPE_SYMBOLS);
  const [quotes, setQuotes] = useState<TickerTapeQuote[]>([]);
  const [configOpen, setConfigOpen] = useState(false);
  const [loaded, setLoaded] = useState(false);

  // Load persisted symbols once, after mount (see loadSymbols()'s SSR guard).
  useEffect(() => {
    setSymbols(loadSymbols());
    setLoaded(true);
  }, []);

  const updateSymbols = (next: string[]) => {
    setSymbols(next);
    saveSymbols(next);
  };

  // Fetch on symbol-list change, then poll every REFRESH_MS while mounted so prices keep moving.
  useEffect(() => {
    if (!loaded || symbols.length === 0) return;
    let controller = new AbortController();

    const fetchQuotes = () => {
      controller = new AbortController();
      api.getTickerTape(symbols, controller.signal).then(setQuotes).catch((e) => { if (!(e instanceof AbortedError)) { /* keep showing the last good quotes rather than clearing the bar on a transient error */ } });
    };
    fetchQuotes();
    const interval = setInterval(fetchQuotes, REFRESH_MS);
    return () => { clearInterval(interval); controller.abort(); };
  }, [loaded, symbols]);

  if (!loaded) return <div className="ticker-tape-bar" />;

  const renderItems = (keyPrefix: string) =>
    quotes.map((q) => (
      <span className="ticker-tape-item" key={`${keyPrefix}-${q.symbol}`}>
        <span className="ticker-tape-symbol">{q.name}</span>
        <span className="ticker-tape-price">{q.ok ? fmtPrice(q.price) : "N/A"}</span>
        {q.ok && q.changePct != null && (
          <span className={`ticker-tape-change ${q.changePct >= 0 ? "pos" : "neg"}`}>{fmtChangePct(q.changePct)}</span>
        )}
      </span>
    ));

  return (
    <>
      <div className="ticker-tape-bar">
        <div className="ticker-tape-track-wrap">
          {/* The item list is duplicated back-to-back and the track scrolls exactly 50% of its
              own width, so the loop point is seamless regardless of how many symbols there are. */}
          <div className="ticker-tape-track">
            {renderItems("a")}
            {renderItems("b")}
          </div>
        </div>
        <button className="ticker-tape-gear" onClick={() => setConfigOpen(true)} title="Configure ticker tape">⚙</button>
      </div>
      {configOpen && <ConfigModal symbols={symbols} onChange={updateSymbols} onClose={() => setConfigOpen(false)} />}
    </>
  );
}
