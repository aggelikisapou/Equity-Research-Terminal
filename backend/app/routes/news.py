from fastapi import APIRouter

from app.models.schemas import NewsItem
from app.services.news import fetch_company_news

router = APIRouter(prefix="/api/news", tags=["news"])


@router.get("/{ticker}", response_model=list[NewsItem])
def get_news(ticker: str):
    items = fetch_company_news(ticker.strip().upper())
    return [
        NewsItem(title=i["title"], link=i["link"], publisher=i["publisher"],
                publishedAt=i["published_at"], sentiment=i["sentiment"])
        for i in items
    ]
