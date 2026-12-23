from __future__ import annotations

import logging
import math
import re
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup
from app.services.connectors.http_client import ConnectorHttpClient, RetryPolicy

logger = logging.getLogger(__name__)

FT_BASE_URL = "https://markets.ft.com"
FT_COMMODITIES_URL = f"{FT_BASE_URL}/data/commodities"
FT_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/122.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
}
_FT_COMMODITIES_SESSION = requests.Session()
_FT_COMMODITIES_HTTP = ConnectorHttpClient(
    provider="ft",
    session=_FT_COMMODITIES_SESSION,
    logger=logger,
    default_timeout=25,
    default_headers=FT_HEADERS,
)
_FT_COMMODITIES_RETRY = RetryPolicy(max_attempts=2, backoff_seconds=0.5)


def _text(node) -> str:
    if node is None:
        return ""
    return node.get_text(" ", strip=True)


def _to_float(value: str | None) -> float:
    text = str(value or "").strip()
    if not text:
        return math.nan
    compact = text.replace(",", "")
    compact = re.sub(r"[^0-9+\-.]", "", compact)
    if compact in {"", "+", "-", ".", "+.", "-."}:
        return math.nan
    try:
        return float(compact)
    except Exception:
        return math.nan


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
        return _FT_COMMODITIES_HTTP
    return ConnectorHttpClient(
        provider="ft",
        session=session,
        logger=logger,
        default_timeout=timeout,
        default_headers=FT_HEADERS,
    )


def _extract_direction(cell) -> str:
    marker = cell.select_one("span.mod-format--pos, span.mod-format--neg")
    if marker:
        classes = set(marker.get("class", []))
        if "mod-format--pos" in classes:
            return "pos"
        if "mod-format--neg" in classes:
            return "neg"
    text = _text(cell)
    if text.startswith("+"):
        return "pos"
    if text.startswith("-"):
        return "neg"
    return "neutral"


def _extract_range_position(range_cell, last_value: float, low_value: float, high_value: float) -> float | None:
    indicator = range_cell.select_one(".mod-ui-range-bar__indicator")
    if indicator:
        style = str(indicator.get("style", ""))
        match = re.search(r"left\s*:\s*([0-9.]+)%", style)
        if match:
            try:
                value = float(match.group(1))
                return max(0.0, min(100.0, value))
            except Exception:
                pass

    if math.isnan(last_value) or math.isnan(low_value) or math.isnan(high_value) or high_value <= low_value:
        return None
    pct = ((last_value - low_value) / (high_value - low_value)) * 100
    return max(0.0, min(100.0, pct))


def parse_commodities_sections(html_text: str) -> list[dict[str, object]]:
    soup = BeautifulSoup(str(html_text or ""), "html.parser")
    sections: list[dict[str, object]] = []
    tabs = soup.select(".mod-module__header--tabbed .mod-ui-tab")
    for tab in tabs:
        title = _text(tab)
        panel_id = str(tab.get("aria-controls", "")).strip()
        if not panel_id:
            continue
        panel = soup.select_one(f"#{panel_id}")
        if panel is None:
            continue

        rows: list[dict[str, object]] = []
        for tr in panel.select("tbody tr"):
            tds = tr.find_all("td")
            if len(tds) < 5:
                continue

            link = tds[0].select_one("a[href]")
            commodity = _text(link) or _text(tds[0])
            as_of = _text(tds[0].select_one(".mod-disclaimer"))

            last_parts = [chunk.strip() for chunk in tds[1].stripped_strings if str(chunk).strip()]
            last = " ".join(last_parts)
            last_value = _to_float(last_parts[0] if last_parts else "")

            change_parts = [chunk.strip() for chunk in tds[2].stripped_strings if str(chunk).strip()]
            change = change_parts[0] if len(change_parts) > 0 else ""
            change_pct = change_parts[1] if len(change_parts) > 1 else ""
            direction = _extract_direction(tds[2])

            low_node = tds[4].select_one(".mod-ui-range-bar__container__label--lo .mod-ui-range-bar__container__value")
            high_node = tds[4].select_one(".mod-ui-range-bar__container__label--hi .mod-ui-range-bar__container__value")
            low_52w = _text(low_node)
            high_52w = _text(high_node)
            low_52w_value = _to_float(low_52w)
            high_52w_value = _to_float(high_52w)

            low_date_nodes = tds[4].select(".mod-ui-range-bar__container__label--lo span")
            high_date_nodes = tds[4].select(".mod-ui-range-bar__container__label--hi span")
            low_52w_date = _text(low_date_nodes[1]) if len(low_date_nodes) > 1 else ""
            high_52w_date = _text(high_date_nodes[1]) if len(high_date_nodes) > 1 else ""

            position = _extract_range_position(tds[4], last_value, low_52w_value, high_52w_value)

            rows.append(
                {
                    "commodity": commodity,
                    "last": last,
                    "change": change,
                    "change_pct": change_pct,
                    "direction": direction,
                    "low_52w": low_52w,
                    "high_52w": high_52w,
                    "low_52w_date": low_52w_date,
                    "high_52w_date": high_52w_date,
                    "position_52w_pct": position,
                    "as_of": as_of,
                    "summary_url": _abs_url(link.get("href") if link else ""),
                }
            )

        sections.append(
            {
                "id": panel_id.replace("-panel", ""),
                "title": title,
                "rows": rows,
            }
        )

    return sections


def fetch_ft_commodities_snapshot(
    session: requests.Session | None = None,
    timeout: int = 25,
) -> list[dict[str, object]]:
    response = _http_client(session, timeout=timeout).get(
        FT_COMMODITIES_URL,
        operation="commodities_snapshot",
        headers=FT_HEADERS,
        timeout=timeout,
        retry_policy=_FT_COMMODITIES_RETRY,
    )
    response.raise_for_status()
    return parse_commodities_sections(response.text)
