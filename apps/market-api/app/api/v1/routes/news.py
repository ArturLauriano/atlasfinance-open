from __future__ import annotations

from fastapi import APIRouter, Query

from app.schemas.contracts import NewsItem, NewsLeadPreview
from app.services.news_calendar_service import get_news_headlines, get_news_lead_paragraph

router = APIRouter(tags=["news"])


@router.get("/news/headlines", response_model=list[NewsItem])
def news_headlines(limit: int = Query(default=30, ge=1, le=200)) -> list[NewsItem]:
    return get_news_headlines(limit=limit)


@router.get("/news/lead", response_model=NewsLeadPreview)
def news_lead(url: str = Query(min_length=8, max_length=2000)) -> NewsLeadPreview:
    return NewsLeadPreview(url=url, lead_paragraph=get_news_lead_paragraph(url))

