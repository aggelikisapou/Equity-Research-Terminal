import type { NewsItem } from "@/lib/types";

function timeAgo(unixSeconds: number): string {
  const hours = Math.max(0, Math.floor((Date.now() / 1000 - unixSeconds) / 3600));
  if (hours < 1) return "Just now";
  if (hours < 24) return `${hours}h ago`;
  return `${Math.floor(hours / 24)}d ago`;
}

const BADGE_CLASS: Record<NewsItem["sentiment"], string> = {
  Bullish: "badge bullish",
  Bearish: "badge bearish",
  Neutral: "badge neutral",
};

export default function NewsFeed({ items }: { items: NewsItem[] }) {
  if (items.length === 0) {
    return <p className="dim">News feed currently unavailable for this ticker.</p>;
  }
  return (
    <div className="news-grid">
      {items.map((item, i) => (
        <div className="news-card" key={`${item.link}-${i}`}>
          <div className="news-meta">
            <span>📰 {item.publisher.slice(0, 18)} • {timeAgo(item.publishedAt)}</span>
            <span className={BADGE_CLASS[item.sentiment]}>{item.sentiment}</span>
          </div>
          <a className="news-title" href={item.link} target="_blank" rel="noopener noreferrer">
            {item.title}
          </a>
        </div>
      ))}
    </div>
  );
}
