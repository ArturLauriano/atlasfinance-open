from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from functools import lru_cache
from urllib.parse import urlparse
from xml.etree import ElementTree

import requests
from bs4 import BeautifulSoup

from app.schemas.contracts import NewsItem


@dataclass(frozen=True)
class RssFeedSpec:
    url: str
    source: str
    category: str


WSJ_RSS_FEEDS: tuple[RssFeedSpec, ...] = (
    RssFeedSpec(
        url="https://feeds.content.dowjones.io/public/rss/RSSMarketsMain",
        source="WSJ Markets",
        category="markets",
    ),
    RssFeedSpec(
        url="https://feeds.content.dowjones.io/public/rss/RSSWorldNews",
        source="WSJ World",
        category="world",
    ),
    RssFeedSpec(
        url="https://feeds.content.dowjones.io/public/rss/socialeconomyfeed",
        source="WSJ Social Economy",
        category="economy",
    ),
    RssFeedSpec(
        url="https://feeds.content.dowjones.io/public/rss/socialpoliticsfeed",
        source="WSJ Social Politics",
        category="politics",
    ),
)

RSS_HEADERS = {
    "User-Agent": "atlasfinance/1.0 (+https://github.com/ArturLauriano/atlasfinance)",
    "Accept": "application/rss+xml, application/xml;q=0.9, */*;q=0.8",
}

BLOCKED_PARAGRAPH_MARKERS = (
    "please enable js",
    "disable any ad blocker",
    "verificando o dispositivo",
    "conteudo solicitado estara disponivel",
)


def _clean_text(text: str | None) -> str:
    return str(text or "").strip()


def _first_non_empty(*values: str | None) -> str:
    for value in values:
        normalized = _clean_text(value)
        if normalized:
            return normalized
    return ""


def _parse_published_at(pub_date: str | None) -> datetime:
    parsed_raw = _clean_text(pub_date)
    if not parsed_raw:
        return datetime.now(UTC)
    try:
        parsed = parsedate_to_datetime(parsed_raw)
        return parsed.astimezone(UTC) if parsed.tzinfo else parsed.replace(tzinfo=UTC)
    except Exception:
        return datetime.now(UTC)


def _clean_summary(summary_html: str | None) -> str | None:
    text = BeautifulSoup(summary_html or "", "html.parser").get_text(" ", strip=True)
    return text or None


def _extract_image_url(item: ElementTree.Element, fallback_html: str | None) -> str | None:
    media_content = item.find("{http://search.yahoo.com/mrss/}content")
    if media_content is not None:
        media_url = _clean_text(media_content.get("url"))
        if media_url:
            return media_url

    media_thumbnail = item.find("{http://search.yahoo.com/mrss/}thumbnail")
    if media_thumbnail is not None:
        thumb_url = _clean_text(media_thumbnail.get("url"))
        if thumb_url:
            return thumb_url

    enclosure = item.find("enclosure")
    if enclosure is not None:
        enclosure_url = _clean_text(enclosure.get("url"))
        if enclosure_url:
            return enclosure_url

    if fallback_html:
        soup = BeautifulSoup(fallback_html, "html.parser")
        img = soup.find("img")
        if img is not None:
            src = _clean_text(img.get("src"))
            if src:
                return src

    return None


def _extract_first_paragraph_from_html(html_text: str) -> str | None:
    soup = BeautifulSoup(html_text or "", "html.parser")
    selectors = (
        "main article section p",
        "article section p",
        "article p",
        "main p",
    )
    for selector in selectors:
        for node in soup.select(selector):
            text = " ".join(node.get_text(" ", strip=True).split())
            if len(text) < 40:
                continue
            lowered = text.lower()
            if any(marker in lowered for marker in BLOCKED_PARAGRAPH_MARKERS):
                continue
            return text

    og_desc = soup.find("meta", attrs={"property": "og:description"}) or soup.find("meta", attrs={"name": "description"})
    if og_desc is not None:
        desc = _clean_text(og_desc.get("content"))
        if len(desc) >= 40:
            return desc
    return None


def _is_allowed_news_url(url: str) -> bool:
    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"}:
        return False
    hostname = (parsed.hostname or "").lower()
    return hostname.endswith("wsj.com")


@lru_cache(maxsize=256)
def _cached_news_lead_paragraph(url: str) -> str | None:
    try:
        response = requests.get(
            url,
            timeout=12,
            headers={
                "User-Agent": "Mozilla/5.0",
                "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
                "Accept-Language": "en-US,en;q=0.9",
            },
            allow_redirects=True,
        )
    except Exception:
        return None

    html_text = response.text or ""
    return _extract_first_paragraph_from_html(html_text)


def _rss_news(spec: RssFeedSpec, timeout: int = 8, per_feed_limit: int = 80) -> list[NewsItem]:
    try:
        response = requests.get(spec.url, timeout=timeout, headers=RSS_HEADERS)
        response.raise_for_status()
        root = ElementTree.fromstring(response.content)
    except Exception:
        return []

    items = root.findall("./channel/item")
    if not items:
        items = root.findall(".//item")

    rows: list[NewsItem] = []
    for item in items[:per_feed_limit]:
        headline = _clean_text(item.findtext("title"))
        link = _clean_text(item.findtext("link"))
        guid = _clean_text(item.findtext("guid"))
        description = _clean_text(item.findtext("description"))
        content_encoded = _clean_text(item.findtext("{http://purl.org/rss/1.0/modules/content/}encoded"))
        published_at = _parse_published_at(item.findtext("pubDate"))
        merged_html = _first_non_empty(content_encoded, description)

        canonical_url = _first_non_empty(link, guid)
        if not headline or not canonical_url:
            continue

        rows.append(
            NewsItem(
                source=spec.source,
                headline=headline,
                url=canonical_url,
                published_at=published_at,
                category=spec.category,
                summary=_clean_summary(merged_html),
                guid=guid or None,
                image_url=_extract_image_url(item, merged_html),
                tags=["rss", "wsj", spec.category],
            )
        )
    return rows


def _dedupe_news(rows: list[NewsItem]) -> list[NewsItem]:
    output: list[NewsItem] = []
    seen: set[str] = set()
    for row in rows:
        key = _first_non_empty(row.url, row.guid, f"{row.source}|{row.headline}|{row.published_at.isoformat()}")
        if key in seen:
            continue
        seen.add(key)
        output.append(row)
    return output


def _cache_bucket(ttl_seconds: int = 30) -> int:
    return int(datetime.now(UTC).timestamp() // ttl_seconds)


@lru_cache(maxsize=8)
def _cached_wsj_news(bucket: int) -> tuple[NewsItem, ...]:
    del bucket
    rows: list[NewsItem] = []
    for spec in WSJ_RSS_FEEDS:
        rows.extend(_rss_news(spec))
    rows = _dedupe_news(rows)
    rows.sort(key=lambda row: row.published_at, reverse=True)
    return tuple(rows)


def get_news_headlines(limit: int = 20) -> list[NewsItem]:
    capped_limit = max(1, min(limit, 200))
    rows = list(_cached_wsj_news(_cache_bucket()))
    return rows[:capped_limit]


def get_news_lead_paragraph(url: str) -> str | None:
    candidate = _clean_text(url)
    if not candidate or len(candidate) > 2000:
        return None
    if not _is_allowed_news_url(candidate):
        return None
    return _cached_news_lead_paragraph(candidate)
