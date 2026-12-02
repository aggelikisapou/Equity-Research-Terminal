# Financial Market Terminal - decoupled architecture

A FastAPI backend + Next.js (TypeScript) frontend, migrated from the original single-file
Streamlit script (`Stock_Analytics_Dashboard.py`). Logic was extracted 1:1 into backend
services; nothing was redesigned beyond the bug fixes noted below.

**v2.1 adds four advanced modules** (Data & Model Extraction, Network/Supply Chain, Consensus
Estimates, Options Sentiment - see "New in this version" below). The existing color palette, CSS
variables, and component styling are untouched: every new rule in `globals.css` is appended below
the original file and reuses the same `--bg`/`--card`/`--border`/`--accent`/`--green`/`--red`/
`--amber` variables rather than introducing new colors.

**v2.2 is a remediation pass against a rigorous quant/data-engineering audit** of v2.1 - see
"Remediation pass (v2.2)" below for the full list of what was actually wrong and what changed.
Every item was verified with a targeted test (not just reasoned about), and the one item
deliberately NOT fixed is called out explicitly rather than silently skipped.

**v2.3 adds 7 more fixes/features** (chart-artifact fix, multi-colored Monte Carlo spaghetti plot,
finance-grounded Risk & Quality categorization, an expanded cross-industry ecosystem network graph
with edge-hover relationship tooltips, an options-sentiment null-handling audit, a Geopolitical Risk
Map, and a customizable global ticker tape) - see "v2.3: UI refactors and new features" below. One
substitution worth knowing up front: v2.3 was requested with Tailwind CSS class names
(`bg-slate-900`, etc.), but this project has never used Tailwind - it uses the plain CSS custom
properties above. Rather than splitting the app across two styling systems, v2.3's new components
use the same `--bg`/`--card`/`--border`/`--text` variables (already a slate-ish dark navy,
functionally equivalent to the requested Tailwind classes).

## Project structure

```
project/
├── backend/
│   ├── app/
│   │   ├── main.py                 FastAPI app, CORS, router registration
│   │   ├── core/
│   │   │   ├── config.py           Settings (CORS origins, cache TTLs)
│   │   │   └── cache.py            Dependency-free TTL cache (replaces st.cache_data)
│   │   ├── models/
│   │   │   └── schemas.py          Pydantic request/response contracts
│   │   ├── services/                 ── business logic, no FastAPI imports ──
│   │   │   ├── market_data.py      Quotes, OHLCV, technical indicators
│   │   │   ├── valuation.py        DCF, Monte Carlo, GBM price paths, Excel export
│   │   │   ├── risk.py             FCF/ROIC/leverage fundamentals, VaR/drawdown
│   │   │   ├── peers.py            Sector peer discovery + peer multiples
│   │   │   └── news.py             Google News RSS + sentiment
│   │   └── routes/                   ── HTTP endpoints, thin wrappers over services ──
│   │       ├── company.py          GET /api/company/{ticker}
│   │       ├── chart.py            GET /api/chart/{ticker}
│   │       ├── dcf.py              GET /api/dcf/{ticker}, GET /api/dcf/{ticker}/export
│   │       ├── risk.py             GET /api/risk/{ticker}
│   │       ├── peers.py            GET /api/peers/{ticker}
│   │       ├── montecarlo.py       GET /api/montecarlo/{ticker}
│   │       ├── news.py             GET /api/news/{ticker}
│   │       ├── ticker_info.py      GET /api/ticker-info/{ticker}             (Module 1)
│   │       ├── export.py           GET /api/export/{ticker}                 (Module 1)
│   │       ├── network.py          GET /api/network/{ticker}/{view_type}    (Module 2)
│   │       ├── consensus.py        GET /api/consensus/{ticker}               (Module 3)
│   │       └── options.py          GET /api/options-sentiment/{ticker}       (Module 4)
│   └── requirements.txt
│
└── frontend/
    ├── app/
    │   ├── layout.tsx               Root HTML shell + metadata
    │   ├── page.tsx                 Dashboard: state, data fetching, panel layout
    │   └── globals.css              Dark terminal theme (ported from the Streamlit CSS)
    ├── components/
    │   ├── PriceChart.tsx           Candlestick/line + overlays (lightweight-charts)
    │   ├── IndicatorPane.tsx        Generic RSI/MACD/ATR/Volume sub-chart (lightweight-charts)
    │   ├── TechnicalChart.tsx       Toggle controls + composes the two above
    │   ├── DcfControls.tsx          WACC/g/margin sliders, scenario presets, Excel export link
    │   ├── KpiGrid.tsx              Reusable KPI card grid
    │   ├── RiskQualityPanel.tsx     FCF yield, ROIC, leverage, VaR, drawdown cards
    │   ├── PeerComparison.tsx       Peer table with click-to-pivot + custom peer box
    │   ├── MonteCarloPanel.tsx      Bell curve / tornado / fan / spaghetti (Recharts)
    │   ├── NewsFeed.tsx             News cards with sentiment badges
    │   ├── ExportMenu.tsx           Module 1 - export menu, dynamic DDM-disable + tooltip
    │   ├── NetworkGraph.tsx         Module 2 - force-directed graph (Cytoscape)
    │   ├── ConsensusCard.tsx        Module 3 - surprise history, price target, revisions
    │   └── OptionsSentimentCard.tsx Module 4 - implied move, P/C ratios, max pain, IV rank
    ├── lib/
    │   ├── types.ts                 TypeScript types mirroring the backend schemas
    │   └── api.ts                   Typed fetch client for the FastAPI backend
    ├── package.json
    └── tsconfig.json
```

**Why this split:** `services/` holds every yfinance call, every formula, and the Excel/Monte
Carlo engines, with zero FastAPI imports - they're plain, testable Python functions. `routes/`
only translates HTTP query params into service calls and service output into Pydantic models.
`components/` are presentational; all data fetching lives in `app/page.tsx` so panels stay easy
to reuse or test in isolation.

## Bug fixes carried over from the architecture review

These were wrong in the original single-file script and are fixed here (see inline comments in
`services/valuation.py` and `services/market_data.py`):

- **GBM volatility scale.** The price-path simulation now always uses 1-year *daily* returns,
  regardless of which chart timeframe is selected (the original script fed it whatever
  timeframe's returns were on screen, so a 1D view would wildly understate volatility).
- **Monte Carlo vs. DCF consistency.** `run_dcf_monte_carlo` now shares the exact growth/margin/
  terminal-growth logic of `calculate_interactive_dcf`, so the simulation's median lines up with
  the headline intrinsic value instead of using a hardcoded terminal growth rate.
- **Tornado/sensitivity sign.** Correlations are computed directly (no `* -1` flip), so WACC
  correctly shows as a negative driver of value and growth/margin as positive.
- **Dividend yield.** Computed as `dividendRate / price` rather than trusting yfinance's own
  yield field, whose units have changed across versions.
- **SMA 200 warm-up.** The chart endpoint downloads extra history before the requested window and
  trims it after computing indicators, so SMA 200 is valid on the first visible bar instead of
  being blank for the first ~200 bars of a 1M/3M view.

## New in this version: four advanced modules

### Module 1 - Data & Model Extraction (Excel export)
`GET /api/ticker-info/{ticker}` returns dividend status; the frontend's export menu
(`ExportMenu.tsx`) uses it to disable the "DDM" item with a tooltip
("N/A: Company does not issue dividends.") whenever `dividendYieldPct` is 0/null.
`GET /api/export/{ticker}?statements=three_statement,dcf,comps,ddm` builds one `.xlsx` in memory
(`pandas.ExcelWriter` + `xlsxwriter` + `io.BytesIO`) and streams it back. The DCF and Comparable
Company Analysis sheets reuse the real DCF/peer logic already in the app; the 3-Statement Model
sheet projects Revenue/EBIT/Net Income from the same growth/margin assumptions and explicitly
labels the Balance Sheet/Cash Flow rows as placeholders for a fuller build-out; the DDM sheet is a
Gordon-growth model (`services/valuation.py::calculate_ddm`).

### Module 2 - Network & Supply Chain Visualization
`GET /api/network/{ticker}/{view_type}` (`view_type` is `competitors` or `splc`) returns NetworkX
graphs as `nodes`/`edges` JSON. **There is no free data source for real supply-chain or
competitive-overlap relationships**, so both views are an explicit, deterministic mock generator
(seeded by ticker, so results are stable across requests) - this is by design, per the brief, so the
frontend graph is testable immediately. `NetworkGraph.tsx` renders it with **Cytoscape** (`cose`
force-directed layout), reading node/edge colors live from the page's own CSS variables
(`getComputedStyle(...).getPropertyValue("--accent")`, etc.) so it always matches the existing
palette rather than hardcoding new colors.

### Module 3 - Sell-Side Consensus Estimates & Revisions
`GET /api/consensus/{ticker}` tries real yfinance fields (forward EPS, analyst price targets,
`earnings_dates` surprise history) and falls back to a seeded mock for anything sparse or missing -
including estimate-revision counts, which yfinance doesn't expose at all (that needs a paid feed
like Refinitiv/FactSet), so `isMockData` is always `true` for at least that part of the response.
`ConsensusCard.tsx` shows the surprise history as a Recharts bar chart, the price-target range as a
low/mean/median/high bar, and 30d/90d revision momentum as a badge.

### Module 4 - Options Implied Volatility & Sentiment
`GET /api/options-sentiment/{ticker}` fetches the nearest-expiration option chain via yfinance and
computes, from real data when available: Put/Call volume and OI ratios, **Max Pain** (the strike
minimizing total option-writer payout - `services/options_sentiment.py::max_pain`), and the
**implied move** from the ATM straddle price. **IV Rank is an honest approximation**: a real IV
Rank needs a 52-week history of implied volatility, which yfinance doesn't provide, so this
compares current ATM IV against the past year's rolling 21-day *realized* volatility distribution
instead - flagged in the UI tooltip, not presented as the textbook metric. Falls back to a seeded
mock when no option chain is available for the ticker.

## Remediation pass (v2.2)

Each item below was a real, verified bug or disclosure gap - not a style nitpick. "Verified" means I
ran a targeted test against the fix (shown inline), not just reasoned about it.

**Data pipeline:**
- **RSI returned 100 (max overbought) for a flat/halted ticker.** `gain==0 and loss==0` (no price
  movement at all) was indistinguishable from `gain>0 and loss==0` (pure uptrend) in the old
  `.where(loss != 0, 100.0)` branch. Fixed in `market_data.py::add_indicators` to return 50
  (neutral) for the former. Verified: a 20-bar constant-price series now returns RSI 50, not 100; a
  pure uptrend still correctly returns 100.
- **VWAP silently mixed split-adjusted price with un-adjusted volume.** `yfinance`'s
  `auto_adjust=True` back-adjusts OHLC for splits but leaves `Volume` in whatever share-count units
  were actually reported - so a VWAP window spanning a split was a real unit mismatch. Added
  `market_data.py::fetch_splits`/`_has_split_in_range`; `load_chart_frame` now nulls out VWAP and
  sets `vwapSuppressedForSplit=true` whenever a split falls inside the display window, and the
  frontend (`TechnicalChart.tsx`) shows why instead of just rendering an empty line. Verified with a
  synthetic split date.
- **TTM figures could silently sum non-contiguous quarters.** `_row()`'s `.dropna()` could drop a
  gap quarter, so "the first 4 remaining dates" could span 5+ calendar quarters. Added
  `risk.py::_is_contiguous_quarterly`; `_ttm()` now falls back to the latest annual figure (and
  reports *why* via a new `dataQualityNotes` field on `RiskQuality`) instead of silently summing a
  non-contiguous window. Verified with a synthetic gapped-quarter dataset (correctly fell back to
  annual and flagged the gap; a contiguous dataset was unaffected).
- **Two independently-timed caches could combine two different "moments" into one number with no
  disclosure.** `fetch_info` and `load_chart_frame` are separate `ttl_cache` instances with
  independent expiry clocks. `core/cache.py::ttl_cache` now exposes `.cached_at(*args)`; responses
  (`CompanyOverview`, `ChartResponse`) carry `infoAsOf`/`chartAsOf`, and the frontend shows both
  timestamps and flags it when they're more than 30 seconds apart, rather than presenting one
  "as of now" number.
- **Daily/weekly/monthly bar timestamps were silently given the same "UTC instant" semantics as
  intraday bars**, even though yfinance returns them tz-naive (a trading-day label, not a real
  moment). `ChartResponse.isIntraday` now discloses which kind the caller is getting.

**Valuation math:**
- **The DCF discounted EPS mislabeled as "FCF proxy"** (the old code even said so in a comment).
  `valuation.py::dcf_inputs` now tries a real TTM Free Cash Flow figure (via `risk.fetch_fundamentals`,
  divided by shares outstanding) first, and only falls back to trailing EPS if no FCF data is
  available - and `DcfResult.cashFlowBasis` discloses which one was actually used, surfaced as a
  visible note in `DcfControls.tsx`, not buried. Verified both paths with synthetic data.
- **The discount rate shown on the slider wasn't always the one used in the math.**
  `eff_wacc = max(wacc, terminal_g + 0.005)` silently substituted a different WACC with zero
  disclosure when the slider ranges overlapped (WACC 4-16%, terminal growth 0.5-5%).
  `calculate_interactive_dcf` now returns `eff_wacc` explicitly; `DcfResult.waccWasClamped` /
  `effectiveWacc` surface it, and the frontend shows an explicit warning when it triggers. Verified:
  wacc=4%, terminal_g=5% now correctly clamps to 5.5% and the API reports both numbers.
- **Terminal value's share of the total valuation was never disclosed**, despite usually being
  70-90%+ of a 5-year DCF. Added `terminalValueSharePct`, shown in both the UI and the Excel export.
- **The Monte Carlo GBM price-path simulation used the ticker's own trailing 1-year mean daily
  return as forward drift** - a momentum-extrapolation bug: a stock that just crashed on bad news
  has a strongly negative trailing mean, so the simulation would mechanically continue the decline
  in its "probabilistic" fan chart for no reason other than the lookback window containing the
  crash. This was flagged as the single most dangerous assumption in the codebase. Fixed:
  `/api/montecarlo` now defaults to a **risk-neutral drift** (`RISK_FREE_RATE_ANNUAL`, a static
  placeholder config value - not a live Treasury feed, which isn't wired up here) with the old
  historical-mean behavior available only as an explicit, clearly-labeled "Historical Trend (not a
  forecast)" toggle in `MonteCarloPanel.tsx`. Verified: a simulated post-crash mean return now only
  drives the (clearly labeled) Historical mode; the default mode's median path tracks the
  risk-free-adjusted theoretical value.
- **Peer benchmarking had no market-cap or currency awareness and was explicitly survivorship-biased**
  (a static, hand-curated list of today's sector mega-caps). Added
  `peers.py::filter_by_market_cap_band` (drops comps outside 0.3x-3x the target's market cap, or
  reported in a different currency); the "Undervalued/Overvalued" signal, the live Peer Comparison
  panel, and the exported Comps sheet all use it now, with the excluded count (or an explicit "no
  good match" warning) disclosed rather than silently comparing anyway. Verified with synthetic
  peers of varying size/currency.

**Frontend/UX:**
- **Chart panes (Price/Volume/RSI/MACD/ATR) were not crosshair- or zoom-synced** - a real workflow
  gap for reading divergences. `TechnicalChart.tsx` now wires every pane's
  `subscribeVisibleLogicalRangeChange` together (with re-entrancy guarded via a single
  `isSyncing` flag), so zooming or scrolling any one pane moves them all.
- **RSI's fixed 0-100 range was pinned using two invisible "padding" line series** - a fragile hack
  riding on undocumented autoscale behavior. Replaced with `lightweight-charts`' actual supported
  `autoscaleInfoProvider` series option in `IndicatorPane.tsx`.
- **Rapid ticker/timeframe/slider changes discarded stale responses but never canceled the
  underlying request** - `lib/api.ts` had no `AbortController`, so switching through several
  tickers quickly fired several complete, uncancelled backend computations (including the
  non-trivial Monte Carlo simulation) for every discarded one. Every `api.*` method now accepts an
  `AbortSignal`; `page.tsx`, `MonteCarloPanel.tsx`, and `NetworkGraph.tsx` all create a real
  `AbortController` per effect and abort it on cleanup.

**Explicitly NOT fixed in this pass:** a model-validation/backtesting harness (logging DCF/Monte
Carlo outputs and comparing them against realized price N months later). This needs a persistent
datastore decision (which database, retention policy, who owns the accuracy dashboard) that's a
genuine architecture choice, not a bounded code fix - bolting on a fake version would be worse than
leaving it as a documented gap.

## v2.3: UI refactors and new features

- **Chart artifact (Task 1).** The symbol at the bottom-left of Price/RSI/Volume/MACD/ATR wasn't a
  Recharts artifact - those panes don't use Recharts at all (only `MonteCarloPanel`/`ConsensusCard`
  do). It's `lightweight-charts`' own attribution link, injected directly into the chart's host div.
  Fixed via a scoped `.lwc-chart-host a { display: none }` CSS rule in `globals.css`.
- **Monte Carlo spaghetti plot colors (Task 2).** Every simulated path previously used the same
  `stroke={BLUE}` constant. `MonteCarloPanel.tsx` now cycles through a 14-color
  `SPAGHETTI_PALETTE`.
- **Risk & Quality categorization (Task 3).** `RiskQualityPanel.tsx` now groups its 8 metrics into
  3 theory-grounded sections: Market/Systematic Risk (VaR, CVaR, Max Drawdown), Liquidity &
  Solvency Risk (Net Debt/EBITDA, Interest Coverage), and Operational & Profitability Quality (FCF
  Yield, EV/FCF, ROIC vs. WACC, Accrual Ratio).
- **Ecosystem network graph (Task 4).** `services/network.py`'s "peer" category was renamed
  "competitor" and a new **Strategic Partner** category was added, spanning AI (cloud/compute),
  Pharma (research collaboration), and Banking (treasury/credit) - a genuinely cross-industry
  ecosystem beyond same-sector peers. Every supplier/customer/partner edge now carries a mock
  `relationshipSummary`/`agreementDate`/`durationStatus`, shown in a new Cytoscape edge-hover
  tooltip (`NetworkGraph.tsx`). Competitor-overlap edges deliberately leave the date/duration
  fields `null` - two rivals don't have a "contract," and fabricating one just to fill a tooltip
  field would be worse than leaving it blank.
- **Options sentiment audit (Task 5).** No literal `"data"`/`"No data"` string bug was found
  anywhere in the frontend after a full audit - it already guards every field with `!= null`
  checks. A real, related bug *was* found in the backend instead: `implied_move_from_straddle`
  used Python truthiness (`if bid and ask`, `if (iv_call or iv_put)`) rather than explicit `None`
  checks, so a legitimate `$0.00` bid or `0.0%` IV reading (common for deep OTM options) was
  silently treated as missing. Fixed, with the result routed through the existing NaN/Infinity
  guard too.
- **Geopolitical Risk Map (Task 6).** New `GeopoliticalMap.tsx` using `react-simple-maps`, with
  click-to-zoom markers (USA, UAE, Iran, EU, Suez Canal, Strait of Hormuz), a slide-in detail
  drawer, and structured mock event data strictly scoped to macro/geopolitical themes (tariffs,
  sanctions, transit-route risk, policy) - no single-company news. **Not runtime-tested**: this
  sandbox has no network access to `npm install` the library, so this was verified with a
  TypeScript compile pass (ambient type stubs) but not an actual browser render - test the
  zoom-transition smoothness once installed.
- **Global ticker tape (Task 7).** `GET /api/ticker-tape` (new `services/ticker_tape.py` +
  `routes/ticker_tape.py`) returns batched quotes for a symbol list, defaulting to
  `^GSPC, ^IXIC, ^DJI, ^FTSE, ^N225, CL=F, GC=F`, with a 30s cache TTL. `TickerTape.tsx` is a
  scrolling marquee bar mounted in `app/layout.tsx` (persistent across the whole terminal), with a
  config modal (add/remove/reorder) persisted to `localStorage`.

## v2.4: Institutional-grade Excel export (real formulas, zero mock data)

The entire Excel export pipeline (`services/export_excel.py`) was rebuilt from scratch. Previously
it used `pandas.DataFrame.to_excel()` to write static, Python-precomputed VALUES with no formatting
at all; the 3-Statement sheet's Balance Sheet and Cash Flow rows were explicitly placeholder blanks.
Now every cell that's a calculation is a real Excel formula (`write_formula()`), every historical
figure is pulled from yfinance's actual reported statements (new `services/historicals.py`), and
standard IB formatting conventions are applied throughout (blue = hardcoded input, black = in-sheet
formula, green = cross-sheet link, frozen panes, Accounting number formats).

**Real bugs found and fixed** (each verified by actually forcing LibreOffice to recalculate the
generated workbook and reading back the computed values - not just checking the formula strings
compile):

- **DCF discounted the wrong kind of cash flow.** The model discounted "OCF - CapEx" (levered free
  cash flow, net of the company's actual interest expense) at WACC - a rate that already prices in
  the cost of debt. That double-counts leverage. Fixed to proper unlevered FCFF:
  `Operating Cash Flow + Interest Expense x (1 - Tax Rate) - CapEx` (`valuation.compute_unlevered_fcf`).
- **DDM assumed a flat 4% dividend growth rate for every dividend payer**, regardless of its real
  track record. Fixed to use the company's own real historical dividend CAGR
  (`historicals.fetch_dividend_history`), falling back to the disclosed 4% placeholder only when
  there's too little real payment history to compute one.
- **The Comps sheet's "median" was computed as `sorted(values)[len//2]`**, which is wrong for an
  even-length peer list (it picks the upper-middle value instead of averaging the two middle
  values). Replaced with live Excel `=MEDIAN()`/`=AVERAGE()`/`=MIN()`/`=MAX()` formulas over the
  peer range, plus an Implied Valuation section (peer median/mean P/E applied to the target's own
  EPS) that a bare multiples table never produced.
- **The 3-Statement Model's historical Total Liabilities was computed as just Current Liabilities +
  Long-Term Debt**, silently dropping anything else real companies normally report (deferred
  taxes, lease liabilities, minority interest, etc.) - this produced a nonzero Balance Check against
  a realistic test dataset, which should be mathematically impossible for real, audited historical
  data. Fixed by anchoring an "Other Liabilities" residual directly to the real reported Total
  Assets figure, so the balance identity holds exactly regardless of what else is in that gap.
- **Three of four historical years' Operating Cash Flow were silently replaced with a formula
  estimate** (`Net Income + D&A - Change in NWC`) instead of the real reported OCF figure, which was
  only used for the very first historical column. Fixed so every historical year uses the real
  reported OCF directly; the formula build is used only for projected years.
- Two sheets - the single-DCF export (`/api/dcf/{ticker}/export`) and the multi-statement export
  (`/api/export/{ticker}`) - previously had **two separate, divergent DCF Excel writers**
  (`valuation.py`'s now-removed `generate_dcf_excel` and `export_excel.py`'s own writer), which
  could give different numbers for the same ticker/assumptions. Consolidated into one.

**Verification method:** every sheet was checked with an actual spreadsheet engine (LibreOffice
Calc, driven headlessly via its UNO scripting API), not just by reading the formula strings - this
is what caught all five bugs above. The DCF sheet's recalculated output was also cross-checked
against the live `/api/dcf` endpoint's own Python calculation for the same inputs and confirmed to
match exactly, so the exported workbook and the in-app numbers can never silently disagree.

## Prerequisites

- Python 3.10+
- Node.js 18.18+ (or 20+) and npm

## Run the backend

```bash
cd backend
python3 -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

The API is now at `http://localhost:8000`, with interactive docs at
`http://localhost:8000/docs`.

## Run the frontend

```bash
cd frontend
cp .env.local.example .env.local      # NEXT_PUBLIC_API_BASE=http://localhost:8000
npm install
npm run dev
```

Open `http://localhost:3000`, type a ticker (e.g. `AAPL`), and the dashboard loads.

## Notes on what's deliberately simplified

- **Caching** is an in-process TTL dict (`core/cache.py`), matching the original `@st.cache_data`
  behavior for a single backend process. For multiple Uvicorn workers or horizontal scaling,
  swap it for Redis - the function signatures are unchanged either way.
- **`lib/types.ts` is hand-maintained** to mirror `models/schemas.py`. For a larger team, generate
  it from FastAPI's own OpenAPI schema (`http://localhost:8000/openapi.json`) with a tool like
  `openapi-typescript` instead of keeping the two in sync by hand.
- **Module 2's graph data is entirely mocked** (no real supply-chain/competitor-overlap data
  source exists for free) and **Module 3's revision-momentum counts are always mocked** (yfinance
  doesn't expose them) - both are clearly flagged via `isMockData` in the API response and a "MOCK
  DATA" badge in the UI, rather than presented as real figures.
- **Module 4's IV Rank is an approximation** (realized-vol proxy, not true historical-IV
  percentile) for the same reason - no free historical-IV data source - and is labeled as an
  estimate in its tooltip.
- **`cytoscape` ships its own TypeScript types** (no separate `@types/cytoscape` needed); if your
  bundler complains about missing types, confirm you're on `cytoscape@3.19+`.
