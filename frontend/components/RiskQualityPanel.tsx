import type { RiskQuality } from "@/lib/types";
import KpiGrid, { type KpiCardData, type KpiTone } from "./KpiGrid";

function pct(v: number | null, signed = false): string {
  if (v == null) return "N/A";
  const sign = signed && v > 0 ? "+" : "";
  return `${sign}${v.toFixed(1)}%`;
}
function mult(v: number | null): string {
  return v == null ? "N/A" : `${v.toFixed(1)}x`;
}
function big(v: number | null, currency: string): string {
  return v == null ? "" : `${(v / 1e9).toLocaleString(undefined, { maximumFractionDigits: 1 })}B ${currency}`;
}
function tone(v: number | null, good: number, bad: number, higherIsBetter = true): KpiTone {
  if (v == null) return "";
  if (higherIsBetter) return v >= good ? "pos" : v <= bad ? "neg" : "warn";
  return v <= good ? "pos" : v >= bad ? "neg" : "warn";
}

interface RiskSection {
  title: string;
  description: string;
  cards: KpiCardData[];
}

function Section({ title, description, cards }: RiskSection) {
  if (cards.length === 0) return null;
  return (
    <div className="risk-subsection">
      <div className="risk-subsection-header">
        <p className="risk-subsection-title">{title}</p>
        <p className="risk-subsection-desc">{description}</p>
      </div>
      <KpiGrid cards={cards} />
    </div>
  );
}

export default function RiskQualityPanel({ data }: { data: RiskQuality }) {
  const ndLabel = data.netDebt != null && data.netDebt < 0 ? "Net cash" : mult(data.netDebtToEbitda);
  const ndSub =
    data.netDebt != null && data.netDebt < 0
      ? big(Math.abs(data.netDebt), data.currency)
      : data.netDebt != null
      ? `${big(data.netDebt, data.currency)} net debt`
      : "";

  // --- Classification rationale (corporate finance / investment-analysis theory) -----------------
  // 1. Market / Systematic Risk: price-based, undiversifiable risk an investor bears just from
  //    holding the position - tail-risk measures (VaR, CVaR) and drawdown, all derived purely from
  //    the return series, independent of the company's own fundamentals.
  // 2. Liquidity & Solvency Risk: balance-sheet capacity to service obligations - leverage
  //    (Net Debt/EBITDA) and debt-service coverage (Interest Coverage), the classic credit-analysis
  //    pairing for "can this company meet its obligations."
  // 3. Operational & Profitability Quality: how efficiently capital is deployed and whether
  //    reported earnings are backed by real cash - FCF yield, EV/FCF, ROIC vs. its cost of capital,
  //    and the Sloan accrual ratio (an earnings-quality / accounting-risk screen).
  const marketRiskCards: KpiCardData[] = [];
  if (data.varHist95Pct != null) {
    marketRiskCards.push({
      label: "1-Day VaR 95%", value: `${data.varHist95Pct.toFixed(2)}%`,
      sub: `CVaR ${data.cvar95Pct?.toFixed(2)}% | Param ${data.varParam95Pct?.toFixed(2)}%`,
      tip: "Historical 5th-percentile daily return over 3Y; CVaR = mean loss beyond VaR",
    });
    marketRiskCards.push({
      label: "Max Drawdown (3Y)", value: pct(data.maxDrawdownPct),
      sub: `${data.drawdownPeak ?? ""} to ${data.drawdownTrough ?? ""} | ${data.drawdownRecovered ? "recovered" : "open"}`,
      tone: tone(data.maxDrawdownPct, -15, -35, false),
      tip: "Largest peak-to-trough fall of the cumulative return series",
    });
  }

  const liquiditySolvencyCards: KpiCardData[] = [
    {
      label: "Net Debt / EBITDA", value: ndLabel, sub: ndSub,
      tone: tone(data.netDebtToEbitda, 1.5, 3.5, false), tip: "(Total Debt - Cash) / EBITDA",
    },
    {
      label: "Interest Coverage", value: mult(data.interestCoverage), sub: "EBIT / interest expense",
      tone: tone(data.interestCoverage, 5, 2), tip: "TTM EBIT / TTM interest expense",
    },
  ];

  const qualityCards: KpiCardData[] = [
    {
      label: "FCF Yield", value: pct(data.fcfYieldPct), sub: data.fcf ? `FCF ${big(data.fcf, data.currency)}` : "",
      tone: tone(data.fcfYieldPct, 4, 0), tip: "TTM Free Cash Flow / Market Cap",
    },
    {
      label: "EV / FCF", value: data.evToFcf != null ? mult(data.evToFcf) : "n.m.", sub: "EV / TTM FCF",
      tip: "Enterprise Value / TTM Free Cash Flow (n.m. when FCF <= 0)",
    },
    {
      label: "ROIC", value: pct(data.roicPct),
      sub: data.roicSpreadPp != null ? `vs WACC ${data.roicSpreadPp > 0 ? "+" : ""}${data.roicSpreadPp.toFixed(1)} pp` : "",
      tone: tone(data.roicSpreadPp, 0, 0), tip: "EBIT x (1 - tax) / average invested capital; spread uses the WACC slider",
    },
    {
      label: "Accrual Ratio", value: pct(data.accrualRatioPct, true), sub: "Sloan; above +10% is a flag",
      tone: tone(data.accrualRatioPct, 5, 10, false), tip: "(Net income - Operating cash flow) / average total assets",
    },
  ];

  return (
    <div className="card">
      <h4>Risk &amp; Quality</h4>

      <Section
        title="Market / Systematic Risk"
        description="Price-based, undiversifiable risk from holding the position - tail risk and drawdown."
        cards={marketRiskCards}
      />
      <Section
        title="Liquidity & Solvency Risk"
        description="Balance-sheet capacity to service debt obligations."
        cards={liquiditySolvencyCards}
      />
      <Section
        title="Operational & Profitability Quality"
        description="Capital efficiency and whether reported earnings are backed by real cash."
        cards={qualityCards}
      />

      <p className="dim" style={{ marginTop: 12 }}>
        Source: yfinance (unofficial Yahoo data). N/A means the line item was not reported or not parseable.
      </p>
      {data.dataQualityNotes.length > 0 && (
        <p style={{ color: "var(--amber)", fontSize: 12, marginTop: 4 }}>
          ⚠ {data.dataQualityNotes.join(" · ")}
        </p>
      )}
    </div>
  );
}
