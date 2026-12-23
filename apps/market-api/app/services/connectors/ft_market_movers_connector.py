from __future__ import annotations

import logging
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup
from app.services.connectors.http_client import ConnectorHttpClient, RetryPolicy

logger = logging.getLogger(__name__)

FT_BASE_URL = "https://markets.ft.com"
FT_EQUITIES_URL = f"{FT_BASE_URL}/data/equities"
FT_MARKET_MOVERS_URL = f"{FT_BASE_URL}/data/equities/ajax/updatemarketmovers"
FT_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/122.0.0.0 Safari/537.36"
    ),
    "Accept": "application/json, text/plain, */*",
    "X-Requested-With": "XMLHttpRequest",
}
_FT_MARKET_MOVERS_SESSION = requests.Session()
_FT_MARKET_MOVERS_HTTP = ConnectorHttpClient(
    provider="ft",
    session=_FT_MARKET_MOVERS_SESSION,
    logger=logger,
    default_timeout=25,
    default_headers=FT_HEADERS,
)
_FT_MARKET_MOVERS_RETRY = RetryPolicy(max_attempts=2, backoff_seconds=0.5)


def _text(node) -> str:
    if node is None:
        return ""
    return node.get_text(" ", strip=True)


def _abs_url(href: str | None) -> str:
    if not href:
        return ""
    href = str(href).strip()
    if not href:
        return ""
    if href.startswith("//"):
        return f"https:{href}"
    return urljoin(FT_BASE_URL, href)


def _http_client(session: requests.Session | None = None, *, timeout: int = 25) -> ConnectorHttpClient:
    if session is None:
        return _FT_MARKET_MOVERS_HTTP
    return ConnectorHttpClient(
        provider="ft",
        session=session,
        logger=logger,
        default_timeout=timeout,
        default_headers=FT_HEADERS,
    )


def _extract_direction(change_cell) -> str:
    marker = change_cell.select_one("span.mod-format--pos, span.mod-format--neg")
    if marker:
        classes = set(marker.get("class", []))
        if "mod-format--pos" in classes:
            return "pos"
        if "mod-format--neg" in classes:
            return "neg"
    content = _text(change_cell)
    if content.startswith("+"):
        return "pos"
    if content.startswith("-"):
        return "neg"
    return "neutral"


def parse_market_mover_sets(html_text: str) -> list[dict[str, str]]:
    soup = BeautifulSoup(str(html_text or ""), "html.parser")
    select = soup.select_one("select.mod-equities-market-movers__controls__select--rankingset")
    if select is None:
        return []

    out: list[dict[str, str]] = []
    seen: set[str] = set()
    for option in select.select("option"):
        value = str(option.get("value", "")).strip()
        label = _text(option)
        if not value or value in seen:
            continue
        seen.add(value)
        out.append({"value": value, "label": label or value})
    return out


def parse_market_movers_table(content_html: str) -> list[dict[str, str]]:
    soup = BeautifulSoup(str(content_html or ""), "html.parser")
    rows: list[dict[str, str]] = []
    for tr in soup.select("tbody tr"):
        tds = tr.find_all("td")
        if len(tds) < 4:
            continue

        listing_link = tds[0].select_one("a[href]")
        listing = _text(listing_link) or _text(tds[0])
        symbol = _text(tds[0].select_one(".mod-ui-table__cell__disclaimer"))

        last_parts = [chunk.strip() for chunk in tds[1].stripped_strings if str(chunk).strip()]
        last = " ".join(last_parts)

        change_parts = [chunk.strip() for chunk in tds[2].stripped_strings if str(chunk).strip()]
        change = change_parts[0] if len(change_parts) > 0 else ""
        change_pct = change_parts[1] if len(change_parts) > 1 else ""
        direction = _extract_direction(tds[2])

        volume = _text(tds[3])

        chart_link = tds[4].select_one("a[href]") if len(tds) > 4 else None
        rows.append(
            {
                "name": listing,
                "symbol": symbol,
                "last": last,
                "change": change,
                "change_pct": change_pct,
                "volume": volume,
                "summary_url": _abs_url(listing_link.get("href") if listing_link else ""),
                "chart_url": _abs_url(chart_link.get("href") if chart_link else ""),
                "direction": direction,
            }
        )

    return rows


def fetch_market_mover_sets(
    session: requests.Session | None = None,
    timeout: int = 25,
) -> list[dict[str, str]]:
    response = _http_client(session, timeout=timeout).get(
        FT_EQUITIES_URL,
        operation="market_movers_sets",
        headers=FT_HEADERS,
        timeout=timeout,
        retry_policy=_FT_MARKET_MOVERS_RETRY,
    )
    response.raise_for_status()
    return parse_market_mover_sets(response.text)


def fetch_market_movers_table(
    ranking_set: str,
    ranking_type: str,
    session: requests.Session | None = None,
    timeout: int = 25,
) -> dict[str, object]:
    response = _http_client(session, timeout=timeout).get(
        FT_MARKET_MOVERS_URL,
        operation="market_movers_table",
        params={
            "rankingSet": ranking_set,
            "rankingType": ranking_type,
        },
        headers=FT_HEADERS,
        timeout=timeout,
        retry_policy=_FT_MARKET_MOVERS_RETRY,
    )
    response.raise_for_status()
    payload = response.json()
    data = payload.get("data", {})
    if not isinstance(data, dict):
        return {"caption": "", "rows": []}
    content = str(data.get("content", "") or "")
    caption = str(data.get("caption", "") or "")
    return {
        "caption": caption,
        "rows": parse_market_movers_table(content),
    }
