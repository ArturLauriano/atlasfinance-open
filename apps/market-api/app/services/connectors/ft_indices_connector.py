from __future__ import annotations

import logging
import math
import re
from urllib.parse import parse_qs, urljoin, urlparse

import pandas as pd
import requests
from bs4 import BeautifulSoup
from app.services.connectors.http_client import ConnectorHttpClient, RetryPolicy

logger = logging.getLogger(__name__)

FT_BASE_URL = "https://markets.ft.com"
FT_GLOBAL_INDICES_ENDPOINT = f"{FT_BASE_URL}/data/equities/ajax/update-global-indices"
FT_GLOBAL_INDICES_TABS: dict[str, str] = {
    "global": "Global",
    "americas": "Americas",
    "europeandafrica": "Europe & Africa",
    "asiapacific": "Asia-Pacific",
}
FT_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/122.0.0.0 Safari/537.36"
    ),
    "Accept": "application/json, text/plain, */*",
    "X-Requested-With": "XMLHttpRequest",
}
_FT_INDICES_SESSION = requests.Session()
_FT_INDICES_HTTP = ConnectorHttpClient(
    provider="ft",
    session=_FT_INDICES_SESSION,
    logger=logger,
    default_timeout=25,
    default_headers=FT_HEADERS,
)
_FT_INDICES_RETRY = RetryPolicy(max_attempts=2, backoff_seconds=0.5)

FT_QUOTES_COLUMNS = [
    "Region",
    "Tab",
    "Index",
    "Symbol",
    "Last",
    "LastFloat",
    "Change",
    "ChangeFloat",
    "ChangePct",
    "ChangePctFloat",
    "ChangeDirection",
    "Low52W",
    "Low52WFloat",
    "Low52WDate",
    "High52W",
    "High52WFloat",
    "High52WDate",
    "Session",
    "SummaryUrl",
    "ChartUrl",
    "AsOf",
]


def _text(node) -> str:
    if node is None:
        return ""
    return node.get_text(" ", strip=True)


def _to_float(value: str | None) -> float:
    if value is None:
        return math.nan
    text = str(value).strip()
    if not text or text in {"-", "--", "N/A", "n/a"}:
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
        return _FT_INDICES_HTTP
    return ConnectorHttpClient(
        provider="ft",
        session=session,
        logger=logger,
        default_timeout=timeout,
        default_headers=FT_HEADERS,
    )


def _symbol_from_href(url: str) -> str:
    if not url:
        return ""
    parsed = urlparse(url)
    values = parse_qs(parsed.query).get("s", [])
    if not values:
        return ""
    return str(values[0]).strip().upper()


def _extract_change_parts(cell) -> tuple[str, str, str]:
    values = [item.strip() for item in cell.stripped_strings if str(item).strip()]
    change_abs = values[0] if len(values) >= 1 else ""
    change_pct = values[1] if len(values) >= 2 else ""

    direction = "neutral"
    main_span = cell.select_one("span.mod-format--pos, span.mod-format--neg")
    if main_span:
        classes = set(main_span.get("class", []))
        if "mod-format--pos" in classes:
            direction = "pos"
        elif "mod-format--neg" in classes:
            direction = "neg"

    if direction == "neutral":
        signed = change_pct or change_abs
        if signed.startswith("+"):
            direction = "pos"
        elif signed.startswith("-"):
            direction = "neg"

    return change_abs, change_pct, direction


def _extract_low_high(cell) -> tuple[str, str, str, str]:
    low_value = ""
    low_date = ""
    high_value = ""
    high_date = ""

    lo_node = cell.select_one(".mod-ui-range-bar__container__label--lo")
    if lo_node:
        lo_parts = [item.strip() for item in lo_node.stripped_strings if str(item).strip()]
        if lo_parts:
            low_value = lo_parts[0]
            low_date = lo_parts[1] if len(lo_parts) >= 2 else ""

    hi_node = cell.select_one(".mod-ui-range-bar__container__label--hi")
    if hi_node:
        hi_parts = [item.strip() for item in hi_node.stripped_strings if str(item).strip()]
        if hi_parts:
            high_value = hi_parts[0]
            high_date = hi_parts[1] if len(hi_parts) >= 2 else ""

    return low_value, low_date, high_value, high_date


def fetch_ft_indices_region(
    tab: str,
    session: requests.Session | None = None,
    timeout: int = 25,
) -> tuple[pd.DataFrame, str]:
    tab_key = str(tab).strip().lower()
    if tab_key not in FT_GLOBAL_INDICES_TABS:
        valid = ", ".join(FT_GLOBAL_INDICES_TABS.keys())
        raise ValueError(f"tab invalida: {tab!r}. Use uma de: {valid}")

    response = _http_client(session, timeout=timeout).get(
        FT_GLOBAL_INDICES_ENDPOINT,
        operation="indices_region",
        params={"tab": tab_key},
        headers=FT_HEADERS,
        timeout=timeout,
        retry_policy=_FT_INDICES_RETRY,
    )
    response.raise_for_status()

    payload = response.json()
    raw_html = payload.get("html", "")
    if not isinstance(raw_html, str) or not raw_html.strip():
        return pd.DataFrame(columns=FT_QUOTES_COLUMNS), ""

    soup = BeautifulSoup(raw_html, "html.parser")
    disclaimer = _text(soup.select_one(".mod-disclaimer"))
    region_name = FT_GLOBAL_INDICES_TABS[tab_key]

    rows: list[dict[str, object]] = []
    for tr in soup.select("table tbody tr"):
        tds = tr.find_all("td")
        if len(tds) < 5:
            continue

        name_link = tds[0].find("a", href=True)
        index_name = _text(name_link) if name_link else _text(tds[0])
        summary_url = _abs_url(name_link.get("href") if name_link else "")
        symbol = _symbol_from_href(summary_url)

        last = _text(tds[1]) if len(tds) > 1 else ""
        change_abs, change_pct, direction = _extract_change_parts(tds[2]) if len(tds) > 2 else ("", "", "neutral")

        if len(tds) > 3:
            low_52w, low_52w_date, high_52w, high_52w_date = _extract_low_high(tds[3])
        else:
            low_52w, low_52w_date, high_52w, high_52w_date = "", "", "", ""

        session_text = _text(tds[4]) if len(tds) > 4 else ""
        chart_link = tds[5].find("a", href=True) if len(tds) > 5 else None
        chart_url = _abs_url(chart_link.get("href") if chart_link else "")

        rows.append(
            {
                "Region": region_name,
                "Tab": tab_key,
                "Index": index_name,
                "Symbol": symbol,
                "Last": last,
                "LastFloat": _to_float(last),
                "Change": change_abs,
                "ChangeFloat": _to_float(change_abs),
                "ChangePct": change_pct,
                "ChangePctFloat": _to_float(change_pct),
                "ChangeDirection": direction,
                "Low52W": low_52w,
                "Low52WFloat": _to_float(low_52w),
                "Low52WDate": low_52w_date,
                "High52W": high_52w,
                "High52WFloat": _to_float(high_52w),
                "High52WDate": high_52w_date,
                "Session": session_text,
                "SummaryUrl": summary_url,
                "ChartUrl": chart_url,
                "AsOf": disclaimer,
            }
        )

    df = pd.DataFrame(rows, columns=FT_QUOTES_COLUMNS)
    return df, disclaimer


def fetch_ft_indices_all_regions(timeout: int = 25) -> dict[str, dict[str, object]]:
    output: dict[str, dict[str, object]] = {}
    with requests.Session() as session:
        for tab, region_name in FT_GLOBAL_INDICES_TABS.items():
            df, as_of = fetch_ft_indices_region(tab=tab, session=session, timeout=timeout)
            output[region_name] = {
                "tab": tab,
                "as_of": as_of,
                "data": df,
            }
    return output

