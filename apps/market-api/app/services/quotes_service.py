from __future__ import annotations

import time
from functools import lru_cache

from app.schemas.contracts import (
    BondCurveSeries,
    BondCurvesResponse,
    BondYieldTableResponse,
    BondYieldTableRow,
    CommoditiesResponse,
    CommodityRow,
    CommoditySection,
    MarketMoverRow,
    MarketMoverSetOption,
    MarketMoverTable,
    MarketMoversResponse,
    QuoteRow,
    QuotesResponse,
)
from app.services.connectors.ft_bonds_connector import BOND_REGION_LABELS, fetch_bond_curve, fetch_bond_yield_table
from app.services.connectors.ft_commodities_connector import fetch_ft_commodities_snapshot
from app.services.connectors.ft_indices_connector import FT_GLOBAL_INDICES_TABS, fetch_ft_indices_region
from app.services.connectors.ft_market_movers_connector import fetch_market_mover_sets, fetch_market_movers_table

REGION_TO_TAB = {
    "global": "global",
    "americas": "americas",
    "europeandafrica": "europeandafrica",
    "asiapacific": "asiapacific",
}

MARKET_MOVER_TYPES: tuple[tuple[str, str], ...] = (
    ("percentgainers", "Gainers"),
    ("percentlosers", "Losers"),
    ("highestvolume", "Movers"),
)

BOND_ALLOWED_REGIONS: tuple[str, ...] = ("US", "UK", "JP", "EUR")
QUOTES_CACHE_TTL_SECONDS = 3

MARKET_MOVER_FALLBACK_SETS: tuple[MarketMoverSetOption, ...] = (
    MarketMoverSetOption(value="SP500", label="United States"),
    MarketMoverSetOption(value="LondonStockExchange", label="United Kingdom"),
    MarketMoverSetOption(value="FrankfurtStockExchange", label="Germany"),
    MarketMoverSetOption(value="TokyoStockExchange", label="Japan"),
)


def _normalize_market_mover_set(value: str) -> str:
    return str(value or "").strip()


def _normalize_bond_region(value: str) -> str:
    return str(value or "").strip().upper()


def _normalize_direction(value: str) -> str:
    direction = str(value or "").strip().lower()
    if direction in {"pos", "neg", "neutral"}:
        return direction
    return "neutral"


def _normalize_bond_regions(values: list[str] | tuple[str, ...] | None) -> list[str]:
    if not values:
        values = ["US"]
    out: list[str] = []
    seen: set[str] = set()
    for value in values:
        code = _normalize_bond_region(value)
        if not code or code in seen:
            continue
        if code not in BOND_ALLOWED_REGIONS:
            valid = ", ".join(BOND_ALLOWED_REGIONS)
            raise ValueError(f"region invalida: {value!r}. Use: {valid}")
        seen.add(code)
        out.append(code)
    if not out:
        return ["US"]
    return out


def _cache_bucket(ttl_seconds: int = QUOTES_CACHE_TTL_SECONDS) -> int:
    return int(time.time() // ttl_seconds)


@lru_cache(maxsize=64)
def _cached_region_payload(tab: str, bucket: int) -> QuotesResponse:
    df, as_of = fetch_ft_indices_region(tab=tab, timeout=30)
    region_name = FT_GLOBAL_INDICES_TABS[tab]
    rows: list[QuoteRow] = []
    if not df.empty:
        for _, row in df.iterrows():
            rows.append(
                QuoteRow(
                    region=str(row.get("Region", region_name)),
                    tab=str(row.get("Tab", tab)),
                    index=str(row.get("Index", "")),
                    symbol=str(row.get("Symbol", "")),
                    last=str(row.get("Last", "")),
                    change=str(row.get("Change", "")),
                    change_pct=str(row.get("ChangePct", "")),
                    low_52w=str(row.get("Low52W", "")),
                    high_52w=str(row.get("High52W", "")),
                    session=str(row.get("Session", "")),
                    as_of=str(row.get("AsOf", as_of)),
                    summary_url=str(row.get("SummaryUrl", "")),
                )
            )
    return QuotesResponse(region=region_name, as_of=as_of, rows=rows)


@lru_cache(maxsize=16)
def _cached_commodities_payload(bucket: int) -> CommoditiesResponse:
    raw_sections = fetch_ft_commodities_snapshot(timeout=30)
    sections: list[CommoditySection] = []
    as_of: str | None = None
    for section in raw_sections:
        rows: list[CommodityRow] = []
        for raw_row in section.get("rows", []):
            row = CommodityRow(
                commodity=str(raw_row.get("commodity", "")),
                last=str(raw_row.get("last", "")),
                change=str(raw_row.get("change", "")),
                change_pct=str(raw_row.get("change_pct", "")),
                direction=_normalize_direction(str(raw_row.get("direction", "neutral"))),  # type: ignore[arg-type]
                low_52w=str(raw_row.get("low_52w", "")),
                high_52w=str(raw_row.get("high_52w", "")),
                low_52w_date=str(raw_row.get("low_52w_date", "")),
                high_52w_date=str(raw_row.get("high_52w_date", "")),
                position_52w_pct=raw_row.get("position_52w_pct"),  # type: ignore[arg-type]
                as_of=str(raw_row.get("as_of", "")),
                summary_url=str(raw_row.get("summary_url", "")),
            )
            if as_of is None and row.as_of:
                as_of = row.as_of
            rows.append(row)
        sections.append(
            CommoditySection(
                id=str(section.get("id", "")),
                title=str(section.get("title", "")),
                rows=rows,
            )
        )
    return CommoditiesResponse(as_of=as_of, sections=sections)


@lru_cache(maxsize=1)
def _cached_market_mover_sets() -> list[MarketMoverSetOption]:
    raw = fetch_market_mover_sets(timeout=30)
    out: list[MarketMoverSetOption] = []
    seen: set[str] = set()
    for item in raw:
        value = _normalize_market_mover_set(item.get("value", ""))
        label = str(item.get("label", value)).strip() or value
        if not value or value in seen:
            continue
        seen.add(value)
        out.append(MarketMoverSetOption(value=value, label=label))
    return out


def _market_mover_label(ranking_set: str, sets: list[MarketMoverSetOption]) -> str | None:
    for item in sets:
        if item.value == ranking_set:
            return item.label
    return None


@lru_cache(maxsize=128)
def _cached_market_movers_bundle(ranking_set: str, bucket: int) -> MarketMoversResponse:
    ranking_set_norm = _normalize_market_mover_set(ranking_set)
    tables: list[MarketMoverTable] = []
    failed = 0
    for ranking_type, title in MARKET_MOVER_TYPES:
        try:
            payload = fetch_market_movers_table(ranking_set_norm, ranking_type, timeout=30)
            rows_raw = payload.get("rows", [])
            rows: list[MarketMoverRow] = []
            if isinstance(rows_raw, list):
                for row in rows_raw:
                    if not isinstance(row, dict):
                        continue
                    rows.append(
                        MarketMoverRow(
                            name=str(row.get("name", "")),
                            symbol=str(row.get("symbol", "")),
                            last=str(row.get("last", "")),
                            change=str(row.get("change", "")),
                            change_pct=str(row.get("change_pct", "")),
                            volume=str(row.get("volume", "")),
                            summary_url=str(row.get("summary_url", "")),
                            chart_url=str(row.get("chart_url", "")),
                            direction=_normalize_direction(str(row.get("direction", "neutral"))),  # type: ignore[arg-type]
                        )
                    )
            tables.append(
                MarketMoverTable(
                    ranking_type=ranking_type,  # type: ignore[arg-type]
                    title=title,
                    caption=str(payload.get("caption", "")),
                    rows=rows,
                )
            )
        except Exception:
            failed += 1
            tables.append(
                MarketMoverTable(
                    ranking_type=ranking_type,  # type: ignore[arg-type]
                    title=title,
                    caption="Falha ao carregar.",
                    rows=[],
                )
            )

    if failed == len(MARKET_MOVER_TYPES):
        raise RuntimeError(f"Falha ao carregar market movers para ranking_set={ranking_set_norm!r}.")

    options = get_market_mover_sets()
    return MarketMoversResponse(
        ranking_set=ranking_set_norm,
        ranking_set_label=_market_mover_label(ranking_set_norm, options),
        tables=tables,
    )


@lru_cache(maxsize=64)
def _cached_bond_curve(region_code: str, bucket: int) -> BondCurveSeries:
    code = _normalize_bond_region(region_code)
    raw = fetch_bond_curve(code, timeout=30)
    return BondCurveSeries(
        region_code=code,
        region_label=BOND_REGION_LABELS.get(code, code),
        categories=[str(item) for item in raw.get("categories", [])],
        latest=list(raw.get("latest", [])),
        one_week=list(raw.get("one_week", [])),
        one_month=list(raw.get("one_month", [])),
    )


@lru_cache(maxsize=64)
def _cached_bond_yield_table(region_code: str, bucket: int) -> BondYieldTableResponse:
    code = _normalize_bond_region(region_code)
    raw_rows = fetch_bond_yield_table(code, timeout=30)
    rows: list[BondYieldTableRow] = []
    for row in raw_rows:
        rows.append(
            BondYieldTableRow(
                maturity=str(row.get("maturity", "")),
                current=str(row.get("current", "")),
                today_change=str(row.get("today_change", "")),
                one_week_ago=str(row.get("one_week_ago", "")),
                one_month_ago=str(row.get("one_month_ago", "")),
            )
        )
    return BondYieldTableResponse(
        region_code=code,
        region_label=BOND_REGION_LABELS.get(code, code),
        rows=rows,
    )


def get_indices_by_region(region: str) -> QuotesResponse:
    key = str(region or "").strip().lower()
    if key not in REGION_TO_TAB:
        valid = ", ".join(REGION_TO_TAB.keys())
        raise ValueError(f"region invalida: {region!r}. Use: {valid}")
    tab = REGION_TO_TAB[key]
    return _cached_region_payload(tab, _cache_bucket())


def get_commodities_snapshot() -> CommoditiesResponse:
    return _cached_commodities_payload(_cache_bucket())


def get_market_mover_sets() -> list[MarketMoverSetOption]:
    try:
        rows = _cached_market_mover_sets()
    except Exception:
        rows = []
    if rows:
        return rows
    return list(MARKET_MOVER_FALLBACK_SETS)


def get_market_movers_bundle(ranking_set: str) -> MarketMoversResponse:
    ranking_set_norm = _normalize_market_mover_set(ranking_set)
    if not ranking_set_norm:
        raise ValueError("ranking_set nao pode ser vazio.")
    return _cached_market_movers_bundle(ranking_set_norm, _cache_bucket())


def get_bond_curves(regions: list[str] | tuple[str, ...] | None) -> BondCurvesResponse:
    normalized = _normalize_bond_regions(regions)
    bucket = _cache_bucket()
    out = [_cached_bond_curve(region_code, bucket) for region_code in normalized]
    return BondCurvesResponse(regions=out)


def get_bond_yield_table(region: str) -> BondYieldTableResponse:
    normalized = _normalize_bond_regions([region])
    return _cached_bond_yield_table(normalized[0], _cache_bucket())


def clear_quotes_cache() -> None:
    _cached_region_payload.cache_clear()
    _cached_commodities_payload.cache_clear()
    _cached_market_mover_sets.cache_clear()
    _cached_market_movers_bundle.cache_clear()
    _cached_bond_curve.cache_clear()
    _cached_bond_yield_table.cache_clear()
