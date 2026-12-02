export type KpiTone = "" | "pos" | "neg" | "warn";

export interface KpiCardData {
  label: string;
  value: string;
  sub?: string;
  tone?: KpiTone;
  tip?: string;
}

function KpiCard({ label, value, sub, tone = "", tip }: KpiCardData) {
  return (
    <div className="kpi" title={tip}>
      <div className="kpi-label">{label}</div>
      <div className="kpi-value">{value}</div>
      <div className={`kpi-sub ${tone}`.trim()}>{sub || "\u00A0"}</div>
    </div>
  );
}

export default function KpiGrid({ cards }: { cards: KpiCardData[] }) {
  return (
    <div className="kpi-grid">
      {cards.map((c, i) => (
        <KpiCard key={`${c.label}-${i}`} {...c} />
      ))}
    </div>
  );
}
