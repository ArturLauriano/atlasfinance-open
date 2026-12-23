from __future__ import annotations

import logging
import math
import re

import requests
from bs4 import BeautifulSoup
from app.services.connectors.http_client import ConnectorHttpClient, RetryPolicy

logger = logging.getLogger(__name__)

FT_BASE_URL = "https://markets.ft.com"
FT_BONDS_CURVE_URL = f"{FT_BASE_URL}/data/bonds/ajax/getyieldschartdata"
FT_BONDS_TABLE_URL = f"{FT_BASE_URL}/data/bonds/ajax/getyieldstable"
FT_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/122.0.0.0 Safari/537.36"
    ),
    "Accept": "application/json, text/plain, */*",
    "X-Requested-With": "XMLHttpRequest",
}
_FT_BONDS_SESSION = requests.Session()
_FT_BONDS_HTTP = ConnectorHttpClient(
    provider="ft",
    session=_FT_BONDS_SESSION,
    logger=logger,
    default_timeout=25,
    default_headers=FT_HEADERS,
)
_FT_BONDS_RETRY = RetryPolicy(max_attempts=2, backoff_seconds=0.5)

BOND_REGION_LABELS = {
    "US": "United States",
    "UK": "United Kingdom",
    "JP": "Japan",
    "EUR": "Eurozone",
}


def _text(node) -> str:
    if node is None:
        return ""
    return node.get_text(" ", strip=True)


def _to_float(value: object) -> float:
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


def _http_client(session: requests.Session | None = None, *, timeout: int = 25) -> ConnectorHttpClient:
    if session is None:
        return _FT_BONDS_HTTP
    return ConnectorHttpClient(
        provider="ft",
        session=session,
        logger=logger,
        default_timeout=timeout,
        default_headers=FT_HEADERS,
    )


def parse_bond_curve_payload(data: dict[str, object]) -> dict[str, object]:
    categories = list(data.get("categories", []) or [])
    latest = list(data.get("latest", []) or [])
    one_week = list(data.get("oneWeek", []) or [])
    one_month = list(data.get("oneMonth", []) or [])

    out_categories: list[str] = [str(item) for item in categories]
    def as_float_or_none(values: list[object]) -> list[float | None]:
        out: list[float | None] = []
        for item in values:
            parsed = _to_float(item)
            out.append(None if math.isnan(parsed) else float(parsed))
        return out

    out_latest = as_float_or_none(latest)
    out_one_week = as_float_or_none(one_week)
    out_one_month = as_float_or_none(one_month)

    return {
        "categories": out_categories,
        "latest": out_latest,
        "one_week": out_one_week,
        "one_month": out_one_month,
    }


def parse_bond_yield_table_html(html_text: str) -> list[dict[str, str]]:
    soup = BeautifulSoup(str(html_text or ""), "html.parser")
    rows: list[dict[str, str]] = []
    for tr in soup.select("tbody tr"):
        tds = tr.find_all("td")
        if len(tds) < 5:
            continue

        short = _text(tds[0].select_one(".mod-ui-hide-small-above"))
        full = _text(tds[0].select_one(".mod-ui-hide-xsmall"))
        maturity = full or short or _text(tds[0])
        rows.append(
            {
                "maturity": maturity,
                "current": _text(tds[1]),
                "today_change": _text(tds[2]),
                "one_week_ago": _text(tds[3]),
                "one_month_ago": _text(tds[4]),
            }
        )
    return rows


def fetch_bond_curve(
    region_code: str,
    session: requests.Session | None = None,
    timeout: int = 25,
) -> dict[str, object]:
    response = _http_client(session, timeout=timeout).get(
        FT_BONDS_CURVE_URL,
        operation="bonds_curve",
        params={"regionCode": region_code},
        headers=FT_HEADERS,
        timeout=timeout,
        retry_policy=_FT_BONDS_RETRY,
    )
    response.raise_for_status()
    payload = response.json()
    data = payload.get("data", {})
    if not isinstance(data, dict):
        return {"categories": [], "latest": [], "one_week": [], "one_month": []}
    return parse_bond_curve_payload(data)


def fetch_bond_yield_table(
    region_code: str,
    session: requests.Session | None = None,
    timeout: int = 25,
) -> list[dict[str, str]]:
    response = _http_client(session, timeout=timeout).get(
        FT_BONDS_TABLE_URL,
        operation="bonds_table",
        params={"regionCode": region_code},
        headers=FT_HEADERS,
        timeout=timeout,
        retry_policy=_FT_BONDS_RETRY,
    )
    response.raise_for_status()
    payload = response.json()
    html = str(payload.get("html", "") or "")
    return parse_bond_yield_table_html(html)
