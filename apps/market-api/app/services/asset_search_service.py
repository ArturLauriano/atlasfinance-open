from __future__ import annotations

import re

from functools import lru_cache

import requests

from app.schemas.contracts import AssetSuggestion
from app.services.connectors.ft_historical_connector import (
    fetch_ft_morningstar_category,
    resolve_ft_tearsheet_context,
)
from app.services.fund_catalog_service import search_local_funds

BASE_URL = "https://markets.ft.com"
FT_SEARCH_API_URL = f"{BASE_URL}/data/searchapi/searchsecurities"
SYMBOL_REGEX = re.compile(r"[A-Z0-9][A-Z0-9.\-]{0,19}(?::[A-Z0-9]{2,8}){0,2}")
SHORT_SYMBOL_REGEX = re.compile(r"[A-Z0-9][A-Z0-9.\-]{0,4}$")


def _normalize_asset_type(asset_class: str | None) -> str | None:
    value = str(asset_class or "").strip().lower()
    if value in {"equity", "equities"}:
        return "equities"
    if value in {"fund", "funds"}:
        return "funds"
    if value in {"etf", "etfs"}:
        return "etfs"
    return None


def _guess_manual_asset_type(identifier: str) -> str:
    text = str(identifier or "").strip().upper()
    if ":" in text:
        suffix = text.split(":")[-1]
        if suffix == "USD":
            return "funds"
        if suffix in {"NSQ", "NYS"}:
            return "equities"
    return "equities"


def _is_manual_search_candidate(text: str) -> bool:
    raw = str(text or "").strip()
    value = raw.upper()
    if not value:
        return False
    if re.fullmatch(r"[A-Z]{2}[A-Z0-9]{10}", value):
        return True
    if not SYMBOL_REGEX.fullmatch(value):
        return False
    if ":" in value:
        return True
    if any(char.isdigit() for char in value):
        return True
    if SHORT_SYMBOL_REGEX.fullmatch(value):
        return True
    return False


def search_ft_securities(query: str, limit_per_asset: int = 8) -> list[dict[str, str]]:
    q = str(query).strip()
    if not q:
        return []

    response = requests.get(
        FT_SEARCH_API_URL,
        params={"query": q},
        headers={"User-Agent": "Mozilla/5.0"},
        timeout=15,
    )
    response.raise_for_status()
    payload = response.json()
    raw_items = payload.get("data", {}).get("security", [])
    if not isinstance(raw_items, list):
        return []

    buckets: dict[str, list[dict[str, str]]] = {"equities": [], "funds": [], "etfs": []}
    seen: set[tuple[str, str]] = set()

    for item in raw_items:
        if not isinstance(item, dict):
            continue
        asset_type = _normalize_asset_type(item.get("assetClass"))
        symbol = str(item.get("symbol", "")).strip().upper()
        name = str(item.get("name", "")).strip()
        xid = str(item.get("xid", "")).strip()
        if not asset_type or not symbol or not xid:
            continue

        # Legacy visibility rules.
        if asset_type == "funds" and symbol.split(":")[-1] not in {"USD", "US"}:
            continue
        if asset_type == "etfs" and symbol.split(":")[-1] not in {"USD", "US"}:
            continue
        if asset_type == "equities" and symbol.split(":")[-1] not in {"NSQ", "NYS", "NYQ"}:
            continue

        key = (asset_type, symbol)
        if key in seen:
            continue
        seen.add(key)
        buckets[asset_type].append(
            {
                "asset_type": asset_type,
                "name": name or symbol,
                "symbol": symbol,
                "identifier": symbol,
                "xid": xid,
            }
        )

    out: list[dict[str, str]] = []
    for asset_type in ("equities", "funds", "etfs"):
        out.extend(buckets[asset_type][:limit_per_asset])
    return out


def _allow_by_kind(asset_type: str, kind: str) -> bool:
    kind_norm = str(kind or "all").strip().lower()
    if kind_norm in {"all", "todos"}:
        return True
    if kind_norm in {"stocks", "equities"}:
        return asset_type == "equities"
    if kind_norm in {"etfs", "etf"}:
        return asset_type == "etfs"
    if kind_norm in {"fundos", "funds"}:
        return asset_type == "funds"
    return True


def search_asset_suggestions(query: str, kind: str = "all", limit: int = 12) -> list[AssetSuggestion]:
    q = str(query or "").strip()
    if not q:
        return []

    suggestions: list[AssetSuggestion] = []
    seen_identifiers: set[str] = set()

    if _allow_by_kind("funds", kind):
        for item in search_local_funds(q, limit=max(8, limit)):
            identifier = str(item.get("identifier", "")).strip().upper()
            if not identifier or identifier in seen_identifiers:
                continue
            seen_identifiers.add(identifier)
            suggestions.append(
                AssetSuggestion(
                    label=str(item.get("label", identifier)),
                    name=str(item.get("name", identifier)),
                    identifier=identifier,
                    symbol=str(item.get("symbol", identifier)),
                    asset_type="funds",
                    source="csv",
                    xid=None,
                    roa=None,
                )
            )
            if len(suggestions) >= limit:
                return suggestions[:limit]

    try:
        ft_items = search_ft_securities(q, limit_per_asset=max(6, limit))
    except Exception:
        ft_items = []
    for item in ft_items:
        asset_type = str(item.get("asset_type", "")).strip().lower()
        if not _allow_by_kind(asset_type, kind):
            continue

        identifier = str(item.get("identifier", "")).strip().upper()
        if not identifier or identifier in seen_identifiers:
            continue
        seen_identifiers.add(identifier)

        flag = {"equities": "[EQ]", "etfs": "[ETF]", "funds": "[FUND]"}.get(asset_type, "[ATIVO]")
        name = str(item.get("name", identifier))
        symbol = str(item.get("symbol", identifier)).upper()
        suggestions.append(
            AssetSuggestion(
                label=f"{flag} {name} | {symbol}",
                name=name,
                identifier=identifier,
                symbol=symbol,
                asset_type=asset_type,  # type: ignore[arg-type]
                source="ft",
                xid=str(item.get("xid", "")) or None,
                roa=None,
            )
        )
        if len(suggestions) >= limit:
            return suggestions[:limit]

    manual = q.strip().upper()
    if len(suggestions) < limit and _is_manual_search_candidate(manual):
        asset_type = _guess_manual_asset_type(manual)
        if _allow_by_kind(asset_type, kind):
            suggestions.append(
                AssetSuggestion(
                    label=f"[DIGITE] {manual}",
                    name=manual,
                    identifier=manual,
                    symbol=manual,
                    asset_type=asset_type,  # type: ignore[arg-type]
                    source="manual",
                    xid=None,
                    roa=None,
                )
            )

    return suggestions[:limit]


@lru_cache(maxsize=256)
def fetch_asset_class(identifier: str) -> str:
    ident = str(identifier or "").strip().upper()
    if not ident:
        return "Outros"
    try:
        context = resolve_ft_tearsheet_context(ident)
        return fetch_ft_morningstar_category(ident, context=context)
    except Exception:
        return "Outros"
