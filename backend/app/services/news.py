"""Google News RSS syndication + TextBlob polarity sentiment (section 3 / Panel D of the original)."""
import email.utils
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime

from textblob import TextBlob

from app.core.cache import ttl_cache
from app.core.config import settings


def get_sentiment(text: str) -> str:
    score = TextBlob(text).sentiment.polarity
    if score > 0.1:
        return "Bullish"
    if score < -0.1:
        return "Bearish"
    return "Neutral"


@ttl_cache(settings.TTL_NEWS)
def fetch_company_news(ticker_symbol: str) -> list[dict]:
    try:
        q = urllib.parse.quote_plus(f"{ticker_symbol} stock news")
        url = f"https://news.google.com/rss/search?q={q}&hl=en-US&gl=US&ceid=US:en"
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=8) as response:
            xml_data = response.read()
        root = ET.fromstring(xml_data)
        parsed = []
        for item in root.findall(".//item")[:9]:
            title_el, link_el, date_el = item.find("title"), item.find("link"), item.find("pubDate")
            if title_el is None or link_el is None or not title_el.text:
                continue
            ts = datetime.now().timestamp()
            if date_el is not None and date_el.text:
                tt = email.utils.parsedate_tz(date_el.text)
                if tt:
                    ts = email.utils.mktime_tz(tt)
            full_title = title_el.text
            if " - " in full_title:
                title, publisher = full_title.rsplit(" - ", 1)
            else:
                title, publisher = full_title, "Financial News"
            parsed.append({
                "title": title,
                "link": link_el.text or "#",
                "publisher": publisher,
                "published_at": int(ts),
                "sentiment": get_sentiment(title),
            })
        return parsed
    except Exception:
        return []
