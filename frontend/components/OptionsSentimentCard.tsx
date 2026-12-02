import type { OptionsSentiment } from "@/lib/types";
import KpiGrid, { type KpiCardData, type KpiTone } from "./KpiGrid";

function tone(v: number | null, good: number, bad: number, higherIsBetter = true): KpiTone {
  if (v == null) return "";
  if (higherIsBetter) return v >= good ? "pos" : v <= bad ? "neg" : "warn";
  return v <= good ? "pos" : v >= bad ? "neg" : "warn";
}

export default function OptionsSentimentCard({ data, currentPrice }: { data: OptionsSentiment; currentPrice: number }) {
  const moveDollar = data.impliedMovePct != null ? (currentPrice * data.impliedMovePct) / 100 : null;

  const cards: KpiCardData[] = [
    {
      label: "Implied Move", value: data.impliedMovePct != null ? `±${data.impliedMovePct.toFixed(1)}%` : "N/A",
      sub: moveDollar != null ? `±$${moveDollar.toFixed(2)} by ${data.expiration ?? "expiry"}` : "",
      tip: "From the ATM straddle price of the nearest expiration",
    },
    {
      label: "ATM Implied Vol", value: data.atmIv != null ? `${data.atmIv.toFixed(1)}%` : "N/A",
      sub: data.daysToExpiration != null ? `${data.daysToExpiration}d to expiration` : "",
    },
    {
      label: "Put/Call Volume", value: data.putCallVolumeRatio != null ? data.putCallVolumeRatio.toFixed(2) : "N/A",
      tone: tone(data.putCallVolumeRatio, 0.7, 1.3, false),
      tip: "Put volume / call volume - above ~1.3 often reads as bearish positioning, below ~0.7 as bullish",
    },
    {
      label: "Put/Call OI", value: data.putCallOiRatio != null ? data.putCallOiRatio.toFixed(2) : "N/A",
      tone: tone(data.putCallOiRatio, 0.7, 1.3, false),
      tip: "Put open interest / call open interest",
    },
    {
      label: "Max Pain Strike", value: data.maxPainStrike != null ? `$${data.maxPainStrike.toFixed(2)}` : "N/A",
      sub: data.maxPainStrike != null ? `${(((data.maxPainStrike - currentPrice) / currentPrice) * 100).toFixed(1)}% vs spot` : "",
      tip: "Strike that minimizes total option-writer payout at expiration",
    },
    {
      label: "IV Rank (est.)", value: data.ivRankPct != null ? `${data.ivRankPct.toFixed(0)}%ile` : "N/A",
      tone: tone(data.ivRankPct, 60, 30),
      tip: "Approximated against the past year's realized volatility distribution (no free historical-IV source)",
    },
  ];

  return (
    <div className="card">
      <h4>
        Options &amp; Market Sentiment
        {data.isMockData && <span className="mock-badge">MOCK DATA</span>}
      </h4>
      <KpiGrid cards={cards} />
      <p className="dim">
        Nearest expiration{data.expiration ? ` (${data.expiration})` : ""}. Source: yfinance option chain
        (unofficial). IV Rank is an estimate - see tooltip.
      </p>
    </div>
  );
}
