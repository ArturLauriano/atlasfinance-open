from __future__ import annotations

import json
import logging
import math
import re
import time
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from urllib.parse import parse_qs, quote_plus, urlparse

import pandas as pd
import requests
from bs4 import BeautifulSoup
from app.services.connectors.http_client import ConnectorHttpClient, RetryPolicy

logger = logging.getLogger(__name__)

BASE_URL = "https://markets.ft.com"
REQUEST_TIMEOUT = 20
HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/122.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/json",
    "Accept-Language": "en-US,en;q=0.9",
    "X-Requested-With": "XMLHttpRequest",
}
_FT_HISTORICAL_SHARED_SESSION = requests.Session()
_FT_HISTORICAL_HTTP = ConnectorHttpClient(
    provider="ft",
    session=_FT_HISTORICAL_SHARED_SESSION,
    logger=logger,
    default_timeout=REQUEST_TIMEOUT,
    default_headers=HEADERS,
)
_FT_HISTORICAL_RETRY = RetryPolicy(max_attempts=1, backoff_seconds=0.0)
_FT_HISTORICAL_SIMPLE_RETRY = RetryPolicy(max_attempts=2, backoff_seconds=0.5)

DEFAULT_CURRENCY_FALLBACKS: list[str | None] = [
    "USD",
    "EUR",
    "GBP",
    "CHF",
    "JPY",
    "CAD",
    "AUD",
    None,
]
TEARSHEET_TYPES = ("funds", "equities", "etfs")
XID_LOOKUP_RETRIES = 2

# .../apps/market-api/app/services/connectors -> market-api (parents[3])
APP_ROOT = Path(__file__).resolve().parents[3]
CACHE_ROOT = APP_ROOT / ".cache"
CACHE_DIR = CACHE_ROOT / "ft_history"
NAMES_FILE = CACHE_ROOT / "ft_names.json"


def _ft_client(session: requests.Session | None = None, *, timeout: int = REQUEST_TIMEOUT) -> ConnectorHttpClient:
    if session is None:
        return _FT_HISTORICAL_HTTP
    return ConnectorHttpClient(
        provider="ft",
        session=session,
        logger=logger,
        default_timeout=timeout,
        default_headers=HEADERS,
    )


@dataclass(slots=True)
class FtTearsheetContext:
    identifier: str
    symbol: str
    asset_type: str
    name: str | None = None
    referer: str | None = None

    @property
    def summary_url(self) -> str:
        return f"{BASE_URL}/data/{self.asset_type}/tearsheet/summary?s={quote_plus(self.symbol)}"

    @property
    def risk_url(self) -> str:
        return f"{BASE_URL}/data/{self.asset_type}/tearsheet/risk?s={quote_plus(self.symbol)}"


def _extract_price_currency(soup: BeautifulSoup) -> str | None:
    for tr in soup.find_all("tr"):
        th = tr.find("th")
        td = tr.find("td")
        if not th or not td:
            continue
        if th.get_text(" ", strip=True).lower() == "price currency":
            value = td.get_text(" ", strip=True).upper()
            return value or None
    return None


def _extract_first_tearsheet_link_for_asset(soup: BeautifulSoup, asset_type: str) -> str | None:
    expected = f"/data/{asset_type}/tearsheet/"
    fallback = None
    for a in soup.find_all("a", href=True):
        href = a.get("href") or ""
        if any(f"/data/{asset}/tearsheet/" in href for asset in TEARSHEET_TYPES):
            full = href if href.startswith("http") else f"{BASE_URL}{href}"
            if expected in href:
                return full
            if fallback is None:
                fallback = full
    return fallback


def _extract_xid_and_name(soup: BeautifulSoup, html_text: str) -> tuple[str | None, str | None]:
    section = soup.find("section", class_="mod-tearsheet-add-to-watchlist")
    if section and section.get("data-mod-config"):
        try:
            config = json.loads(section["data-mod-config"])
            xid = config.get("xid")
            if xid:
                name_tag = soup.select_one(
                    "h1.mod-tearsheet-overview__header__name, "
                    "h1.mod-tearsheet-overview__header__name--large, "
                    "h1.mod-tearsheet-overview__header__name--small, "
                    "h1"
                )
                fund_name = name_tag.get_text(strip=True) if name_tag else None
                return xid, fund_name
        except Exception:
            pass

    match = re.search(r"\"xid\"\\s*:\\s*\"(\\d+)\"", html_text)
    if match:
        xid = match.group(1)
        name_tag = soup.select_one(
            "h1.mod-tearsheet-overview__header__name, "
            "h1.mod-tearsheet-overview__header__name--large, "
            "h1.mod-tearsheet-overview__header__name--small, "
            "h1"
        )
        fund_name = name_tag.get_text(strip=True) if name_tag else None
        return xid, fund_name
    return None, None


def _extract_asset_class(soup: BeautifulSoup, html_text: str) -> str | None:
    section = soup.find("section", class_="mod-tearsheet-add-to-watchlist")
    if section and section.get("data-mod-config"):
        try:
            config = json.loads(section["data-mod-config"])
            value = str(config.get("assetClass", "")).strip().lower()
            if value:
                return value
        except Exception:
            pass

    match = re.search(r"\"assetClass\"\\s*:\\s*\"([^\"]+)\"", html_text)
    if match:
        return match.group(1).strip().lower()
    return None


def _extract_symbol(soup: BeautifulSoup, html_text: str) -> str | None:
    section = soup.find("section", class_="mod-tearsheet-add-to-watchlist")
    if section and section.get("data-mod-config"):
        try:
            config = json.loads(section["data-mod-config"])
            value = str(config.get("symbol", "")).strip().upper()
            if value:
                return value
        except Exception:
            pass

    match = re.search(r"\"symbol\"\\s*:\\s*\"([^\"]+)\"", html_text)
    if match:
        return match.group(1).strip().upper()
    return None


def _parse_ft_number(value: str | None) -> float:
    if value is None:
        return math.nan

    text = str(value).strip().lower().replace(",", "")
    if text in {"", "-", "n/a", "na", "null"}:
        return math.nan

    match = re.fullmatch(r"([+-]?\d*\.?\d+)\s*([kmbt])?", text)
    if match:
        base = float(match.group(1))
        suffix = match.group(2)
        factor = {
            None: 1.0,
            "k": 1e3,
            "m": 1e6,
            "b": 1e9,
            "t": 1e12,
        }[suffix]
        return base * factor

    compact = re.sub(r"[^0-9.\-+]", "", text)
    if compact in {"", "-", "+", ".", "-.", "+."}:
        return math.nan
    try:
        return float(compact)
    except Exception:
        return math.nan


def _infer_asset_type_from_url(url: str) -> str:
    lower_url = str(url).lower()
    if "/data/equities/" in lower_url:
        return "equities"
    if "/data/etfs/" in lower_url:
        return "etfs"
    return "funds"


def _looks_like_isin(value: str) -> bool:
    return bool(re.fullmatch(r"[A-Z]{2}[A-Z0-9]{10}", value.strip().upper()))


def _normalize_identifier(identifier: str) -> str:
    return str(identifier or "").strip().upper()


def _normalize_asset_type(asset_type: str | None) -> str:
    value = str(asset_type or "").strip().lower()
    if value in {"equity", "equities"}:
        return "equities"
    if value in {"etf", "etfs"}:
        return "etfs"
    return "funds"


def _fallback_category_from_asset_type(asset_type: str | None) -> str:
    normalized = _normalize_asset_type(asset_type)
    if normalized == "equities":
        return "Stock"
    if normalized == "etfs":
        return "ETF"
    return "Fundo"


def _to_float(value: str | None) -> float:
    if value is None:
        return math.nan
    text = str(value).strip().replace("%", "").replace("+", "").replace(",", ".")
    if not text:
        return math.nan
    try:
        return float(text)
    except Exception:
        return math.nan


def _today_str() -> str:
    return datetime.today().strftime("%Y/%m/%d")


def _cache_path(identifier: str) -> Path:
    safe_identifier = "".join(ch for ch in _normalize_identifier(identifier) if ch.isalnum() or ch in ("-", "_"))
    return CACHE_DIR / f"{safe_identifier}_FT_Historical.csv"


def _read_names() -> dict[str, str]:
    if not NAMES_FILE.exists():
        return {}
    try:
        with NAMES_FILE.open("r", encoding="utf-8") as file:
            payload = json.load(file)
        if isinstance(payload, dict):
            return {str(k): str(v) for k, v in payload.items() if str(k).strip() and str(v).strip()}
    except Exception:
        return {}
    return {}


def _write_names(names: dict[str, str]) -> None:
    CACHE_ROOT.mkdir(parents=True, exist_ok=True)
    with NAMES_FILE.open("w", encoding="utf-8") as file:
        json.dump(names, file, ensure_ascii=False, indent=2)


def get_xid_from_identifier(
    session: requests.Session,
    identifier: str,
    currency: str | None = "USD",
    asset_type_hint: str | None = None,
) -> tuple[str, str, str | None]:
    instrument = _normalize_identifier(identifier)
    if not instrument:
        raise RuntimeError("Identificador vazio para resolucao de XID.")

    base_instrument, _, explicit_currency = instrument.partition(":")
    is_isin = _looks_like_isin(base_instrument)
    has_explicit_currency = bool(explicit_currency)
    if is_isin and currency and not has_explicit_currency:
        symbol = f"{base_instrument}:{currency}"
    else:
        symbol = instrument

    asset_order: tuple[str, ...] = TEARSHEET_TYPES if is_isin else ("equities", "etfs", "funds")
    hint = _normalize_asset_type(asset_type_hint) if asset_type_hint else None
    if hint in TEARSHEET_TYPES:
        asset_order = (hint, *tuple(asset for asset in asset_order if asset != hint))
    attempts: list[tuple[str, str, dict[str, str]]] = []
    for asset_type in asset_order:
        url = f"{BASE_URL}/data/{asset_type}/tearsheet/historical"
        attempts.append((asset_type, url, {"s": symbol}))

    for asset_type, url, params in attempts:
        response = _ft_client(session).get(
            url,
            operation="tearsheet_lookup",
            headers=HEADERS,
            params=params,
            timeout=REQUEST_TIMEOUT,
            retry_policy=_FT_HISTORICAL_RETRY,
        )
        response.raise_for_status()
        soup = BeautifulSoup(response.text, "html.parser")

        xid, fund_name = _extract_xid_and_name(soup, response.text)
        if xid:
            detected_asset_class = _extract_asset_class(soup, response.text)
            effective_asset_type = (
                _infer_asset_type_from_url(response.url)
                if _infer_asset_type_from_url(response.url)
                else (detected_asset_class or "funds")
            )
            if detected_asset_class == "equity":
                effective_asset_type = "equities"
            elif detected_asset_class == "etf":
                effective_asset_type = "etfs"
            elif detected_asset_class == "fund":
                effective_asset_type = "funds"

            # Funds can be listed in another FT currency.
            detected_currency = _extract_price_currency(soup)
            if effective_asset_type == "funds" and detected_currency and currency and detected_currency != currency:
                alt_url = f"{BASE_URL}/data/funds/tearsheet/historical"
                alt_params = {"s": f"{instrument}:{detected_currency}"}
                alt_response = _ft_client(session).get(
                    alt_url,
                    operation="tearsheet_lookup_currency",
                    headers=HEADERS,
                    params=alt_params,
                    timeout=REQUEST_TIMEOUT,
                    retry_policy=_FT_HISTORICAL_RETRY,
                )
                alt_response.raise_for_status()
                alt_soup = BeautifulSoup(alt_response.text, "html.parser")
                alt_xid, alt_name = _extract_xid_and_name(alt_soup, alt_response.text)
                if alt_xid:
                    return alt_xid, alt_response.url, alt_name or fund_name
            return xid, response.url, fund_name

        title_tag = soup.find("h1")
        title_text = title_tag.get_text(" ", strip=True).lower() if title_tag else ""
        if title_text == "search":
            first_link = _extract_first_tearsheet_link_for_asset(soup, asset_type)
            if first_link:
                search_response = _ft_client(session).get(
                    first_link,
                    operation="tearsheet_search_follow",
                    headers=HEADERS,
                    timeout=REQUEST_TIMEOUT,
                    retry_policy=_FT_HISTORICAL_RETRY,
                )
                search_response.raise_for_status()
                search_soup = BeautifulSoup(search_response.text, "html.parser")
                xid2, name2 = _extract_xid_and_name(search_soup, search_response.text)
                if xid2:
                    symbol2 = _extract_symbol(search_soup, search_response.text)
                    if symbol2 and "?s=" not in search_response.url:
                        search_url = f"{search_response.url}?s={symbol2}"
                    else:
                        search_url = search_response.url
                    return xid2, search_url, name2

    raise RuntimeError("Nao foi possivel extrair o XID no FT (funds/equities/etfs).")


def get_historical_data(
    session: requests.Session,
    xid: str,
    start_date: str | None,
    end_date: str | None,
    referer: str,
) -> pd.DataFrame:
    empty_df = pd.DataFrame(columns=["Date", "Open", "High", "Low", "Close", "Volume"])
    url = f"{BASE_URL}/data/equities/ajax/get-historical-prices"

    params = {"symbol": xid}
    if start_date:
        params["startDate"] = start_date
    if end_date:
        params["endDate"] = end_date

    headers = {
        **HEADERS,
        "Accept": "application/json, text/plain, */*",
        "Origin": BASE_URL,
        "Referer": referer,
        "Sec-Fetch-Dest": "empty",
        "Sec-Fetch-Mode": "cors",
        "Sec-Fetch-Site": "same-origin",
    }

    response = _ft_client(session).get(
        url,
        operation="historical_prices_ajax",
        headers=headers,
        params=params,
        timeout=REQUEST_TIMEOUT,
        retry_policy=_FT_HISTORICAL_RETRY,
    )
    response.raise_for_status()

    content_type = response.headers.get("Content-Type", "")
    if "application/json" not in content_type.lower():
        snippet = response.text[:500].replace("\n", " ").strip()
        raise RuntimeError(
            "Resposta nao-JSON do FT "
            f"(status={response.status_code}, url={response.url}, ct={content_type}): {snippet}"
        )

    payload = response.json()
    html = payload.get("html")
    if not html:
        return empty_df

    soup = BeautifulSoup(f"<table>{html}</table>", "html.parser")

    rows = []
    for tr in soup.find_all("tr"):
        tds = tr.find_all("td")
        if len(tds) < 6:
            continue

        raw_date = tds[0].get_text(strip=True)
        rows.append(
            {
                "Date": raw_date,
                "Open": tds[1].get_text(strip=True),
                "High": tds[2].get_text(strip=True),
                "Low": tds[3].get_text(strip=True),
                "Close": tds[4].get_text(strip=True),
                "Volume": tds[5].get_text(strip=True),
            }
        )

    df = pd.DataFrame(rows)
    if df.empty:
        return empty_df

    df["Date"] = df["Date"].astype(str).str.extract(r"([A-Za-z]+,\s+[A-Za-z]+\s+\d{2},\s+\d{4})", expand=False)
    df["Date"] = pd.to_datetime(df["Date"], errors="coerce", format="%A, %B %d, %Y")
    for col in ["Open", "High", "Low", "Close", "Volume"]:
        df[col] = df[col].map(_parse_ft_number)
    return df.sort_values("Date")


def fetch_history_with_retries(
    session: requests.Session,
    xid: str,
    start_date: str,
    end_date: str,
    referer: str,
    retries: int = 2,
    backoff_seconds: float = 1.0,
) -> pd.DataFrame:
    last_exc: Exception | None = None
    for attempt in range(1, retries + 1):
        try:
            return get_historical_data(session, xid, start_date, end_date, referer)
        except Exception as exc:
            last_exc = exc
            if attempt < retries:
                time.sleep(backoff_seconds * attempt)
    raise RuntimeError(f"Falha ao buscar historico apos {retries} tentativas: {last_exc}") from None


def fetch_history_chunked(
    session: requests.Session,
    xid: str,
    start_date: str,
    end_date: str | None,
    referer: str,
    chunk_days: int = 1825,
) -> pd.DataFrame:
    if end_date is None:
        end_date = _today_str()

    start_dt = datetime.strptime(start_date, "%Y/%m/%d").date()
    end_dt = datetime.strptime(end_date, "%Y/%m/%d").date()

    parts: list[pd.DataFrame] = []
    current_end = end_dt
    while current_end >= start_dt:
        current_start = max(start_dt, current_end - pd.Timedelta(days=chunk_days))
        start_str = current_start.strftime("%Y/%m/%d")
        end_str = current_end.strftime("%Y/%m/%d")

        part = fetch_history_with_retries(session, xid, start_str, end_str, referer)
        if not part.empty:
            parts.append(part)

        current_end = current_start - pd.Timedelta(days=1)

    if not parts:
        raise RuntimeError("Nao foi possivel obter historico por blocos.")

    df = pd.concat(parts, ignore_index=True)
    df = df.drop_duplicates(subset=["Date"]).sort_values("Date")
    return df


def context_from_referer(
    identifier: str,
    referer: str,
    name: str | None = None,
) -> FtTearsheetContext:
    instrument = _normalize_identifier(identifier)
    parsed = urlparse(referer)
    path = parsed.path.lower()
    if "/data/equities/" in path:
        asset_type = "equities"
    elif "/data/etfs/" in path:
        asset_type = "etfs"
    else:
        asset_type = "funds"

    symbol_values = parse_qs(parsed.query).get("s", [])
    symbol = symbol_values[0] if symbol_values and symbol_values[0] else instrument
    return FtTearsheetContext(
        identifier=instrument,
        symbol=str(symbol).strip().upper(),
        asset_type=_normalize_asset_type(asset_type),
        name=name.strip() if isinstance(name, str) and name.strip() else None,
        referer=referer,
    )


def resolve_ft_tearsheet_context(identifier: str) -> FtTearsheetContext:
    instrument = _normalize_identifier(identifier)
    if not instrument:
        raise RuntimeError("Identificador vazio.")

    with requests.Session() as session:
        for currency in DEFAULT_CURRENCY_FALLBACKS:
            try:
                _, referer, name = get_xid_from_identifier(session, instrument, currency=currency)
                return context_from_referer(instrument, referer, name=name)
            except Exception:
                continue

    return FtTearsheetContext(
        identifier=instrument,
        symbol=instrument,
        asset_type="funds",
        name=None,
        referer=None,
    )


def load_or_fetch_history(
    identifier: str,
    start_date: str,
    end_date: str | None = None,
    max_age_days: int = 1,
    asset_type_hint: str | None = None,
) -> tuple[pd.DataFrame, FtTearsheetContext]:
    instrument = _normalize_identifier(identifier)
    if not instrument:
        raise RuntimeError("Identificador vazio.")

    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    cache_file = _cache_path(instrument)
    names = _read_names()

    if end_date is None:
        end_date = _today_str()

    start_ts = pd.Timestamp(start_date.replace("/", "-"))
    end_ts = pd.Timestamp(end_date.replace("/", "-"))

    cache_min: pd.Timestamp | None = None
    cache_max: pd.Timestamp | None = None
    df_cached: pd.DataFrame | None = None
    cache_needs_extend = False
    if cache_file.exists():
        age_days = (datetime.now() - datetime.fromtimestamp(cache_file.stat().st_mtime)).days
        if age_days <= max_age_days:
            df_cached = pd.read_csv(cache_file, parse_dates=["Date"])
            if not df_cached.empty and "Date" in df_cached.columns:
                df_cached = df_cached.dropna(subset=["Date"]).sort_values("Date")
                cache_min = pd.Timestamp(df_cached["Date"].min())
                cache_max = pd.Timestamp(df_cached["Date"].max())
                if cache_min <= start_ts and cache_max >= end_ts:
                    return (
                        df_cached,
                        FtTearsheetContext(
                            identifier=instrument,
                            symbol=instrument,
                            asset_type="funds",
                            name=names.get(instrument),
                        ),
                    )
                cache_needs_extend = True

    session: requests.Session | None = None
    try:
        session = requests.Session()
        last_exc: Exception | None = None
        for attempt in range(1, XID_LOOKUP_RETRIES + 1):
            for currency in DEFAULT_CURRENCY_FALLBACKS:
                try:
                    xid, referer, name = get_xid_from_identifier(
                        session,
                        instrument,
                        currency=currency,
                        asset_type_hint=asset_type_hint,
                    )
                    if cache_needs_extend and df_cached is not None and cache_min is not None and cache_max is not None:
                        frames = [df_cached]
                        if cache_min > start_ts:
                            missing_end = (cache_min - pd.Timedelta(days=1)).strftime("%Y/%m/%d")
                            frames.append(fetch_history_chunked(session, xid, start_date, missing_end, referer))
                        if cache_max < end_ts:
                            missing_start = (cache_max + pd.Timedelta(days=1)).strftime("%Y/%m/%d")
                            frames.append(fetch_history_chunked(session, xid, missing_start, end_date, referer))
                        df = pd.concat(frames, ignore_index=True).drop_duplicates(subset=["Date"]).sort_values("Date")
                    else:
                        df = fetch_history_chunked(session, xid, start_date, end_date, referer)
                    df.to_csv(cache_file, index=False)
                    if name:
                        names[instrument] = name
                        _write_names(names)
                    return df, context_from_referer(instrument, referer, name=name)
                except Exception as exc:
                    last_exc = exc
                    continue

            if attempt < XID_LOOKUP_RETRIES:
                try:
                    session.close()
                except Exception:
                    pass
                session = requests.Session()
                time.sleep(0.8 * attempt)

        raise RuntimeError(
            f"Falha ao buscar dados para {instrument} com moedas alternativas. Ultimo erro: {last_exc}"
        ) from None
    except Exception:
        if cache_file.exists():
            df_cached = pd.read_csv(cache_file, parse_dates=["Date"])
            return (
                df_cached,
                FtTearsheetContext(
                    identifier=instrument,
                    symbol=instrument,
                    asset_type="funds",
                    name=names.get(instrument),
                ),
            )
        raise
    finally:
        if session is not None:
            session.close()


def build_price_matrix(
    identifiers: list[str],
    start_date: date,
    max_age_days: int = 1,
    join: str = "inner",
    dropna: bool = True,
    asset_type_hint: str | None = None,
) -> tuple[pd.DataFrame, dict[str, str], list[str], dict[str, FtTearsheetContext]]:
    matrix_parts: list[pd.DataFrame] = []
    names: dict[str, str] = {}
    failed: list[str] = []
    contexts: dict[str, FtTearsheetContext] = {}

    start_str = start_date.strftime("%Y/%m/%d")
    start_ts = pd.Timestamp(start_date)

    for raw_identifier in identifiers:
        identifier = _normalize_identifier(raw_identifier)
        if not identifier:
            continue
        try:
            df, context = load_or_fetch_history(
                identifier=identifier,
                start_date=start_str,
                max_age_days=max_age_days,
                asset_type_hint=asset_type_hint,
            )
            contexts[identifier] = context
            display_name = context.name or identifier
            names[identifier] = display_name

            if df.empty:
                failed.append(identifier)
                continue

            frame = df[["Date", "Close"]].dropna().copy()
            frame = frame[frame["Date"] >= start_ts]
            frame = frame.set_index("Date").sort_index()
            frame = frame.rename(columns={"Close": identifier})
            if frame.empty:
                failed.append(identifier)
                continue
            matrix_parts.append(frame)
        except Exception:
            failed.append(identifier)
            continue

    if not matrix_parts:
        return pd.DataFrame(), names, failed, contexts

    prices = pd.concat(matrix_parts, axis=1, join=join)
    if dropna:
        prices = prices.dropna(how="any")
    return prices, names, failed, contexts


def fetch_ft_risk_snapshot(
    identifier: str,
    context: FtTearsheetContext | None = None,
) -> dict[str, str | float | None]:
    ctx = context or resolve_ft_tearsheet_context(identifier)
    risk_url = ctx.risk_url

    response = _FT_HISTORICAL_HTTP.get(
        risk_url,
        operation="risk_snapshot",
        headers={"User-Agent": HEADERS["User-Agent"]},
        timeout=REQUEST_TIMEOUT,
        retry_policy=_FT_HISTORICAL_SIMPLE_RETRY,
    )
    response.raise_for_status()
    soup = BeautifulSoup(response.text, "html.parser")

    out: dict[str, str | float | None] = {
        "risk_url": risk_url,
        "benchmark": None,
    }
    benchmark = soup.select_one(".mod-risk-measures__benchmark--dark")
    if benchmark:
        out["benchmark"] = benchmark.get_text(" ", strip=True)

    panel_map = {
        "1Y": "modriskmeasures1y-panel",
        "3Y": "modriskmeasures3y-panel",
        "5Y": "modriskmeasures5y-panel",
    }
    metrics_to_keep = {
        "alpha": "Alpha",
        "beta": "Beta",
        "informationratio": "Information ratio",
        "rsquared": "R squared",
        "sharperatio": "Sharpe ratio",
        "standarddeviation": "Standard deviation",
    }

    for horizon, panel_id in panel_map.items():
        panel = soup.find(id=panel_id)
        if not panel:
            continue
        for tr in panel.select("tr"):
            cells = tr.find_all(["th", "td"])
            if len(cells) < 2:
                continue
            raw_name = cells[0].get_text(" ", strip=True)
            norm_name = re.sub(r"[^a-z]", "", raw_name.lower())
            if norm_name not in metrics_to_keep:
                continue

            fund_val = cells[1].get_text(" ", strip=True)
            cat_val = cells[2].get_text(" ", strip=True) if len(cells) >= 3 else None
            metric_name = metrics_to_keep[norm_name]

            out[f"{horizon}_{metric_name}"] = fund_val
            out[f"{horizon}_{metric_name}_float"] = _to_float(fund_val)
            if cat_val is not None:
                out[f"{horizon}_{metric_name}_cat"] = cat_val
                out[f"{horizon}_{metric_name}_cat_float"] = _to_float(cat_val)
    return out


def fetch_ft_morningstar_category(
    identifier: str,
    context: FtTearsheetContext | None = None,
) -> str:
    ctx = context or resolve_ft_tearsheet_context(identifier)
    fallback = _fallback_category_from_asset_type(ctx.asset_type)

    try:
        response = _FT_HISTORICAL_HTTP.get(
            ctx.summary_url,
            operation="morningstar_category",
            headers={"User-Agent": HEADERS["User-Agent"]},
            timeout=REQUEST_TIMEOUT,
            retry_policy=_FT_HISTORICAL_SIMPLE_RETRY,
        )
        response.raise_for_status()
    except Exception:
        return fallback

    soup = BeautifulSoup(response.text, "html.parser")
    tables = soup.select(
        "table.mod-ui-table.mod-ui-table--two-column.mod-profile-and-investment-app__table--profile, "
        "table.mod-profile-and-investment-app__table--profile, "
        "table.mod-ui-table.mod-ui-table--two-column"
    )
    for table in tables:
        for tr in table.select("tr"):
            cells = tr.find_all(["th", "td"])
            if len(cells) < 2:
                continue
            label = re.sub(r"\s+", " ", cells[0].get_text(" ", strip=True)).strip().lower()
            if label == "morningstar category":
                value = cells[1].get_text(" ", strip=True)
                return value or fallback
    return fallback
