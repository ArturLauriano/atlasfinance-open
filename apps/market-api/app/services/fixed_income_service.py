from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timedelta
from functools import lru_cache
import logging
import time
from typing import Any, Literal
import unicodedata

from requests.exceptions import RequestException

from app.core.config import FINRA_PROVIDER_MODE
from app.schemas.contracts import (
    FixedIncomeBondDetailResponse,
    FixedIncomeBondHistoryPoint,
    FixedIncomeBondHistoryResponse,
    FixedIncomeBondRow,
    FixedIncomeBondSearchItem,
    FixedIncomeBondsResponse,
    FixedIncomeIssuerSuggestResponse,
    FixedIncomeIssuerSuggestion,
)
from app.services.connectors.finra_api_platform_connector import query_api_platform_dataset
from app.services.connectors.finra_public_reporting_connector import FinraDatasetResponse, query_public_reporting_dataset

logger = logging.getLogger(__name__)

ProviderMode = Literal["hybrid", "public", "official"]

BOND_ALLOWED_TYPES: tuple[str, ...] = ("CA", "TS", "TBA", "MBS", "ABS", "CMO")
BOND_TYPE_TO_LIST_DATASET: dict[str, str] = {
    "CA": "CorporateAndAgencySecurities",
    "TS": "TreasurySecurities",
    "TBA": "TBASecurities",
    "MBS": "MortgageBackedSecurities",
    "ABS": "AssetBackedSecurities",
    "CMO": "CollateralizedMortgageObligationsSecurities",
}
BOND_TYPE_TO_HISTORY_DATASET: dict[str, str] = {
    "CA": "EndOfDayPriceYield",
    "TS": "TreasuryEndOfDayPriceYield",
    "TBA": "EndOfDayPriceYield",
    "MBS": "EndOfDayPriceYield",
    "ABS": "EndOfDayPriceYield",
    "CMO": "EndOfDayPriceYield",
}

BOND_LIST_FIELDS_BY_TYPE: dict[str, list[str]] = {
    "CA": [
        "cusip",
        "issueSymbolIdentifier",
        "issuerName",
        "productSubTypeCode",
        "couponRate",
        "couponType",
        "maturityDate",
        "lastSalePrice",
        "lastSaleYield",
        "lastTradeDate",
        "industryGroup",
        "traceGradeCode",
        "moodysRating",
        "standardAndPoorsRating",
        "isCallable",
        "is144A",
        "nextCallDate",
        "securityDescription",
    ],
    "TS": [
        "cusip",
        "issueSymbolIdentifier",
        "issuerName",
        "productSubTypeCode",
        "couponRate",
        "couponType",
        "maturityDate",
        "lastSalePrice",
        "lastSaleYield",
        "lastTradeDate",
        "traceGradeCode",
        "benchmarkTermCode",
        "securityDescription",
        "priceType",
        "lastTradeTime",
    ],
    "TBA": [
        "cusip",
        "issueSymbolIdentifier",
        "productSubTypeCode",
        "couponRate",
        "couponType",
        "maturityDate",
        "lastSalePrice",
        "lastSaleYield",
        "lastTradeDate",
        "issuingAgency",
        "settlementDateMonth",
        "subProductType",
    ],
    "MBS": [
        "cusip",
        "issueSymbolIdentifier",
        "productSubTypeCode",
        "couponRate",
        "maturityDate",
        "lastSalePrice",
        "lastSaleYield",
        "lastTradeDate",
        "issuingAgency",
        "subProductType",
        "referenceDataIdentifier",
        "mortgageProduct",
        "amortizationType",
        "weightedAverageCoupon",
        "weightedAverageMaturity",
        "weightedAverageLoanAge",
        "poolNumber",
    ],
    "ABS": [
        "cusip",
        "issueSymbolIdentifier",
        "issuerName",
        "productSubTypeCode",
        "couponRate",
        "couponType",
        "maturityDate",
        "lastSalePrice",
        "lastSaleYield",
        "lastTradeDate",
        "subProductType",
        "issueDescription",
        "dealId",
        "trancheId",
        "moodysRating",
        "is144A",
    ],
    "CMO": [
        "cusip",
        "issueSymbolIdentifier",
        "issuerName",
        "productSubTypeCode",
        "couponRate",
        "couponType",
        "maturityDate",
        "lastSalePrice",
        "lastSaleYield",
        "lastTradeDate",
        "subProductType",
        "productType",
        "securityDescription",
        "issuingAgency",
        "moodysRating",
        "is144A",
    ],
}

SUGGESTION_CACHE_TTL_SECONDS = 60
SEARCH_MATURITY_ENRICH_MAX_ITEMS = 6


@dataclass(slots=True)
class _QueryResult:
    source: str
    payload: FinraDatasetResponse


def _cache_bucket(ttl_seconds: int) -> int:
    return int(time.time() // ttl_seconds)


def _normalize_provider_mode(value: str | None) -> ProviderMode:
    mode = str(value or FINRA_PROVIDER_MODE or "hybrid").strip().lower()
    if mode in {"public", "official", "hybrid"}:
        return mode  # type: ignore[return-value]
    return "hybrid"


def _normalize_bond_type(value: str | None) -> str:
    bond_type = str(value or "").strip().upper()
    if not bond_type:
        bond_type = "CA"
    if bond_type not in BOND_ALLOWED_TYPES:
        valid = ", ".join(BOND_ALLOWED_TYPES)
        raise ValueError(f"bond_type invalido: {value!r}. Use: {valid}")
    return bond_type


def _query_dataset_with_fallback(
    dataset_name: str,
    payload: dict[str, Any],
    provider_mode: str | None = None,
) -> _QueryResult:
    mode = _normalize_provider_mode(provider_mode)
    if mode == "public":
        return _QueryResult(source="public", payload=query_public_reporting_dataset(dataset_name, payload))
    if mode == "official":
        return _QueryResult(source="official", payload=query_api_platform_dataset(dataset_name, payload))

    errors: list[str] = []
    try:
        result = query_api_platform_dataset(dataset_name, payload)
        return _QueryResult(source="official", payload=result)
    except Exception as exc:
        errors.append(f"official={exc}")

    try:
        result = query_public_reporting_dataset(dataset_name, payload)
        return _QueryResult(source="public", payload=result)
    except Exception as exc:
        errors.append(f"public={exc}")

    raise RuntimeError(f"Falha ao consultar FINRA ({dataset_name}): {' | '.join(errors)}")


def _to_float(value: object) -> float | None:
    if value is None:
        return None
    if isinstance(value, (int, float)):
        parsed = float(value)
        if parsed != parsed:
            return None
        return parsed
    text = str(value).strip()
    if not text:
        return None
    compact = text.replace(",", "")
    try:
        parsed = float(compact)
        if parsed != parsed:
            return None
        return parsed
    except Exception:
        return None


def _to_text(value: object) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _search_key(value: str | None) -> str:
    text = str(value or "").strip().lower()
    if not text:
        return ""
    decomposed = unicodedata.normalize("NFD", text)
    return "".join(ch for ch in decomposed if unicodedata.category(ch) != "Mn")


def _to_date_text(value: object) -> str | None:
    text = _to_text(value)
    if not text:
        return None
    if len(text) >= 10 and text[4] == "-" and text[7] == "-":
        return text[:10]
    return text


def _flag_to_bool(value: object) -> bool | None:
    text = str(value or "").strip().upper()
    if not text:
        return None
    if text in {"Y", "YES", "TRUE", "1"}:
        return True
    if text in {"N", "NO", "FALSE", "0"}:
        return False
    return None


def _build_sort_field(sort: str | None, sort_order: str | None) -> str:
    sort_field = str(sort or "lastTradeDate").strip()
    if not sort_field:
        sort_field = "lastTradeDate"
    order = str(sort_order or "desc").strip().lower()
    return sort_field if order == "asc" else f"-{sort_field}"


def _normalize_sort_field(sort: str | None, bond_type: str) -> str:
    candidate = str(sort or "lastTradeDate").strip()
    allowed = set(BOND_LIST_FIELDS_BY_TYPE[bond_type])
    if candidate not in allowed:
        fallback = "lastTradeDate" if "lastTradeDate" in allowed else BOND_LIST_FIELDS_BY_TYPE[bond_type][0]
        return fallback
    return candidate


def _build_date_range(start: date | None, end: date | None, field_name: str) -> dict[str, str] | None:
    if start is None and end is None:
        return None
    if start is None:
        start = date(1900, 1, 1)
    if end is None:
        end = date(2100, 12, 31)
    return {
        "startDate": f"{start.isoformat()} 00:00:00",
        "endDate": f"{end.isoformat()} 23:59:59",
        "fieldName": field_name,
    }


def _normalize_row(raw: dict[str, Any], bond_type: str) -> FixedIncomeBondRow:
    issuer_name = _to_text(raw.get("issuerName")) or _to_text(raw.get("issuingAgency"))
    return FixedIncomeBondRow(
        bond_type=bond_type,
        cusip=_to_text(raw.get("cusip")),
        issue_symbol_identifier=_to_text(raw.get("issueSymbolIdentifier")),
        issuer_name=issuer_name,
        product_sub_type_code=_to_text(raw.get("productSubTypeCode")),
        coupon_rate=_to_float(raw.get("couponRate")),
        coupon_type=_to_text(raw.get("couponType")),
        maturity_date=_to_date_text(raw.get("maturityDate")),
        last_sale_price=_to_float(raw.get("lastSalePrice")),
        last_sale_yield=_to_float(raw.get("lastSaleYield")),
        last_trade_date=_to_date_text(raw.get("lastTradeDate")),
        industry_group=_to_text(raw.get("industryGroup")),
        trace_grade_code=_to_text(raw.get("traceGradeCode")),
        moodys_rating=_to_text(raw.get("moodysRating")),
        standard_and_poors_rating=_to_text(raw.get("standardAndPoorsRating")),
        is_callable=_flag_to_bool(raw.get("isCallable")),
        is_144a=_flag_to_bool(raw.get("is144A")),
        is_perpetual=_flag_to_bool(raw.get("isPerpetual")),
        next_call_date=_to_date_text(raw.get("nextCallDate")),
        security_description=_to_text(raw.get("securityDescription")) or _to_text(raw.get("issueDescription")),
        benchmark_term_code=_to_text(raw.get("benchmarkTermCode")),
        issuing_agency=_to_text(raw.get("issuingAgency")),
        sub_product_type=_to_text(raw.get("subProductType")),
        reference_data_identifier=_to_text(raw.get("referenceDataIdentifier")),
        settlement_date_month=_to_text(raw.get("settlementDateMonth")),
        price_type=_to_text(raw.get("priceType")),
    )


def _add_text_search_filter(
    payload: dict[str, Any],
    search_value: str,
    fields: list[str],
) -> None:
    text = str(search_value or "").strip()
    if not text:
        return
    valid_fields = [field for field in fields if field]
    if not valid_fields:
        return
    payload.setdefault("multiFieldMatchFilters", []).append(
        {
            "searchValue": text,
            "fuzzy": False,
            "synonym": True,
            "fields": [{"name": field, "boost": 1} for field in valid_fields],
        }
    )


def get_fixed_income_bonds(
    *,
    bond_type: str,
    page: int = 1,
    page_size: int = 50,
    q: str | None = None,
    issuer_name: str | None = None,
    issuer_names: list[str] | None = None,
    issuer_exact: bool = False,
    sort: str | None = None,
    sort_order: str = "desc",
    coupon_min: float | None = None,
    coupon_max: float | None = None,
    yield_min: float | None = None,
    yield_max: float | None = None,
    price_min: float | None = None,
    price_max: float | None = None,
    maturity_from: date | None = None,
    maturity_to: date | None = None,
    last_trade_from: date | None = None,
    last_trade_to: date | None = None,
    is_callable: bool | None = None,
    is_144a: bool | None = None,
    industry_group: str | None = None,
    trace_grade: str | None = None,
    sp_rating: str | None = None,
    moody_rating: str | None = None,
    not_matured_only: bool = False,
    exclude_empty_price: bool = False,
    exclude_empty_yield: bool = False,
    provider_mode: str | None = None,
) -> FixedIncomeBondsResponse:
    bond_type_norm = _normalize_bond_type(bond_type)
    page_safe = max(1, int(page))
    page_size_safe = max(1, min(200, int(page_size)))
    offset = (page_safe - 1) * page_size_safe

    dataset_name = BOND_TYPE_TO_LIST_DATASET[bond_type_norm]
    sort_field = _normalize_sort_field(sort, bond_type_norm)
    payload: dict[str, Any] = {
        "fields": BOND_LIST_FIELDS_BY_TYPE[bond_type_norm],
        "offset": offset,
        "limit": page_size_safe,
        "sortFields": [_build_sort_field(sort_field, sort_order)],
        "delimiter": ",",
        "quoteValues": True,
    }

    compare_filters: list[dict[str, Any]] = []
    if industry_group:
        compare_filters.append({"fieldName": "industryGroup", "fieldValue": industry_group, "compareType": "EQUAL"})
    if trace_grade:
        compare_filters.append({"fieldName": "traceGradeCode", "fieldValue": trace_grade, "compareType": "EQUAL"})
    if sp_rating:
        compare_filters.append({"fieldName": "standardAndPoorsRating", "fieldValue": sp_rating, "compareType": "EQUAL"})
    if moody_rating:
        compare_filters.append({"fieldName": "moodysRating", "fieldValue": moody_rating, "compareType": "EQUAL"})
    if is_callable is not None:
        compare_filters.append({"fieldName": "isCallable", "fieldValue": "Y" if is_callable else "N", "compareType": "EQUAL"})
    if is_144a is not None:
        compare_filters.append({"fieldName": "is144A", "fieldValue": "Y" if is_144a else "N", "compareType": "EQUAL"})

    if coupon_min is not None:
        compare_filters.append({"fieldName": "couponRate", "fieldValue": float(coupon_min), "compareType": "GTE"})
    if coupon_max is not None:
        compare_filters.append({"fieldName": "couponRate", "fieldValue": float(coupon_max), "compareType": "LTE"})
    if yield_min is not None:
        compare_filters.append({"fieldName": "lastSaleYield", "fieldValue": float(yield_min), "compareType": "GTE"})
    if yield_max is not None:
        compare_filters.append({"fieldName": "lastSaleYield", "fieldValue": float(yield_max), "compareType": "LTE"})
    if price_min is not None:
        compare_filters.append({"fieldName": "lastSalePrice", "fieldValue": float(price_min), "compareType": "GTE"})
    if price_max is not None:
        compare_filters.append({"fieldName": "lastSalePrice", "fieldValue": float(price_max), "compareType": "LTE"})

    if exclude_empty_price:
        compare_filters.append({"fieldName": "lastSalePrice", "fieldValue": -1e9, "compareType": "GTE"})
    if exclude_empty_yield:
        compare_filters.append({"fieldName": "lastSaleYield", "fieldValue": -1e9, "compareType": "GTE"})
    if not_matured_only:
        compare_filters.append(
            {"fieldName": "maturityDate", "fieldValue": datetime.utcnow().date().isoformat(), "compareType": "GTE"}
        )

    issuer_name_norm = str(issuer_name or "").strip()
    issuer_names_norm: list[str] = []
    for value in issuer_names or []:
        text = str(value or "").strip()
        if text and text not in issuer_names_norm:
            issuer_names_norm.append(text)

    if issuer_names_norm:
        payload["orFilters"] = [
            {
                "compareFilters": [
                    {"fieldName": "issuerName", "fieldValue": item, "compareType": "EQUAL"} for item in issuer_names_norm
                ]
            }
        ]

    if issuer_name_norm:
        if issuer_exact:
            compare_filters.append({"fieldName": "issuerName", "fieldValue": issuer_name_norm, "compareType": "EQUAL"})
        else:
            _add_text_search_filter(payload, issuer_name_norm, ["issuerName"])

    q_norm = str(q or "").strip()
    if q_norm:
        _add_text_search_filter(payload, q_norm, ["issuerName", "issueSymbolIdentifier", "cusip"])

    if compare_filters:
        payload["compareFilters"] = compare_filters

    date_ranges: list[dict[str, str]] = []
    maturity_range = _build_date_range(maturity_from, maturity_to, "maturityDate")
    if maturity_range:
        date_ranges.append(maturity_range)
    last_trade_range = _build_date_range(last_trade_from, last_trade_to, "lastTradeDate")
    if last_trade_range:
        date_ranges.append(last_trade_range)
    if date_ranges:
        payload["dateRangeFilters"] = date_ranges

    query_result = _query_dataset_with_fallback(dataset_name=dataset_name, payload=payload, provider_mode=provider_mode)
    rows = [_normalize_row(raw, bond_type_norm) for raw in query_result.payload.rows]
    total = max(query_result.payload.total, len(rows))
    has_next = (offset + len(rows)) < total
    return FixedIncomeBondsResponse(
        bond_type=bond_type_norm,
        page=page_safe,
        page_size=page_size_safe,
        total=total,
        has_next=has_next,
        source=query_result.source,
        rows=rows,
    )


@lru_cache(maxsize=512)
def _cached_suggest_issuers(
    query_norm: str,
    bond_type_norm: str,
    limit: int,
    provider_mode_norm: str,
    cache_bucket: int,
) -> FixedIncomeIssuerSuggestResponse:
    del cache_bucket
    payload: dict[str, Any] = {
        "fields": ["issuerName", "bondType", "issueSymbolIdentifier", "cusip"],
        "offset": 0,
        "limit": max(20, min(200, limit * 8)),
        "delimiter": ",",
        "quoteValues": True,
    }
    if query_norm:
        _add_text_search_filter(payload, query_norm, ["issuerName", "issueSymbolIdentifier", "cusip"])
    if bond_type_norm:
        payload["compareFilters"] = [{"fieldName": "bondType", "fieldValue": bond_type_norm, "compareType": "EQUAL"}]

    query_result = _query_dataset_with_fallback(
        dataset_name="BondSearch",
        payload=payload,
        provider_mode=provider_mode_norm,
    )

    counters: dict[str, int] = {}
    rows_by_issuer: dict[str, dict[str, Any]] = {}
    for raw in query_result.payload.rows:
        issuer = str(raw.get("issuerName", "")).strip()
        if not issuer:
            continue
        issuer_key = issuer.lower()
        issuer_search_key = _search_key(issuer)
        if query_norm and query_norm not in issuer_key and query_norm not in issuer_search_key:
            continue
        counters[issuer_key] = counters.get(issuer_key, 0) + 1
        if issuer_key not in rows_by_issuer:
            rows_by_issuer[issuer_key] = raw

    ranked: list[FixedIncomeIssuerSuggestion] = []
    for issuer_key, raw in rows_by_issuer.items():
        issuer_name = str(raw.get("issuerName", "")).strip()
        if not issuer_name:
            continue
        match_type: Literal["prefix", "contains"] = "contains"
        if query_norm and _search_key(issuer_name).startswith(query_norm):
            match_type = "prefix"
        ranked.append(
            FixedIncomeIssuerSuggestion(
                issuer_name=issuer_name,
                bond_type=str(raw.get("bondType", "")).strip().upper() or None,
                match_type=match_type,
                sample_count=counters.get(issuer_key, 1),
            )
        )

    ranked.sort(key=lambda item: (0 if item.match_type == "prefix" else 1, item.issuer_name.lower()))
    return FixedIncomeIssuerSuggestResponse(
        source=query_result.source,
        items=ranked[:limit],
    )


def suggest_issuers(
    query: str,
    *,
    bond_type: str | None = None,
    limit: int = 10,
    provider_mode: str | None = None,
) -> FixedIncomeIssuerSuggestResponse:
    query_norm = _search_key(query)
    if len(query_norm) < 2:
        raise ValueError("query deve ter no minimo 2 caracteres.")
    limit_safe = max(1, min(20, int(limit)))
    bond_type_norm = ""
    if bond_type:
        bond_type_norm = _normalize_bond_type(bond_type)
    provider_mode_norm = _normalize_provider_mode(provider_mode)
    return _cached_suggest_issuers(
        query_norm=query_norm,
        bond_type_norm=bond_type_norm,
        limit=limit_safe,
        provider_mode_norm=provider_mode_norm,
        cache_bucket=_cache_bucket(SUGGESTION_CACHE_TTL_SECONDS),
    )


@lru_cache(maxsize=1024)
def _cached_search_maturity(
    identifier_norm: str,
    bond_type_norm: str,
    provider_mode_norm: str,
    cache_bucket: int,
) -> str | None:
    del cache_bucket
    if not identifier_norm:
        return None
    try:
        detail = get_fixed_income_bond_detail(
            bond_type=bond_type_norm,
            identifier=identifier_norm,
            provider_mode=provider_mode_norm,
        )
    except Exception:
        return None
    return _to_date_text(detail.bond.maturity_date)


def search_fixed_income_bonds(
    query: str,
    *,
    bond_type: str | None = None,
    limit: int = 12,
    provider_mode: str | None = None,
) -> list[FixedIncomeBondSearchItem]:
    query_norm = str(query or "").strip()
    if not query_norm:
        return []

    provider_mode_norm = _normalize_provider_mode(provider_mode)
    payload: dict[str, Any] = {
        "fields": ["cusip", "issueSymbolIdentifier", "issuerName", "bondType", "maturityDate"],
        "offset": 0,
        "limit": max(1, min(30, int(limit))),
        "delimiter": ",",
        "quoteValues": True,
    }
    _add_text_search_filter(payload, query_norm, ["issuerName", "issueSymbolIdentifier", "cusip"])
    if bond_type:
        payload["compareFilters"] = [{"fieldName": "bondType", "fieldValue": _normalize_bond_type(bond_type), "compareType": "EQUAL"}]

    try:
        query_result = _query_dataset_with_fallback(dataset_name="BondSearch", payload=payload, provider_mode=provider_mode_norm)
    except Exception as exc:
        # Some provider deployments may reject maturityDate on BondSearch.
        # Only fallback when the failure explicitly points to an invalid field.
        message = str(exc).lower()
        if "maturitydate" not in message and "invalid field" not in message:
            raise
        fallback_payload = dict(payload)
        fallback_payload["fields"] = [field for field in payload["fields"] if field != "maturityDate"]
        query_result = _query_dataset_with_fallback(
            dataset_name="BondSearch",
            payload=fallback_payload,
            provider_mode=provider_mode_norm,
        )
    rows: list[FixedIncomeBondSearchItem] = []
    enrich_remaining = SEARCH_MATURITY_ENRICH_MAX_ITEMS
    for raw in query_result.payload.rows:
        bond_type_norm = str(raw.get("bondType", "")).strip().upper() or "CA"
        identifier_norm = _to_text(raw.get("cusip")) or _to_text(raw.get("issueSymbolIdentifier")) or ""
        maturity_date = _to_date_text(raw.get("maturityDate"))
        if not maturity_date and enrich_remaining > 0 and identifier_norm:
            enrich_remaining -= 1
            maturity_date = _cached_search_maturity(
                identifier_norm=identifier_norm.upper(),
                bond_type_norm=bond_type_norm,
                provider_mode_norm=provider_mode_norm,
                cache_bucket=_cache_bucket(SUGGESTION_CACHE_TTL_SECONDS),
            )
        rows.append(
            FixedIncomeBondSearchItem(
                cusip=_to_text(raw.get("cusip")),
                issue_symbol_identifier=_to_text(raw.get("issueSymbolIdentifier")),
                issuer_name=_to_text(raw.get("issuerName")),
                bond_type=_to_text(raw.get("bondType")),
                maturity_date=maturity_date,
            )
        )
    return rows


def get_fixed_income_bond_detail(
    *,
    bond_type: str,
    identifier: str,
    provider_mode: str | None = None,
) -> FixedIncomeBondDetailResponse:
    bond_type_norm = _normalize_bond_type(bond_type)
    identifier_norm = str(identifier or "").strip().upper()
    if not identifier_norm:
        raise ValueError("identifier nao pode ser vazio.")

    dataset_name = BOND_TYPE_TO_LIST_DATASET[bond_type_norm]
    payload = {
        "fields": BOND_LIST_FIELDS_BY_TYPE[bond_type_norm],
        "orFilters": [
            {
                "compareFilters": [
                    {"fieldName": "cusip", "fieldValue": identifier_norm, "compareType": "EQUAL"},
                    {"fieldName": "issueSymbolIdentifier", "fieldValue": identifier_norm, "compareType": "EQUAL"},
                ]
            }
        ],
        "offset": 0,
        "limit": 1,
        "delimiter": ",",
        "quoteValues": True,
    }
    query_result = _query_dataset_with_fallback(dataset_name=dataset_name, payload=payload, provider_mode=provider_mode)
    if not query_result.payload.rows:
        raise KeyError("bond_not_found")
    row = _normalize_row(query_result.payload.rows[0], bond_type_norm)
    resolved_identifier = row.cusip or row.issue_symbol_identifier or identifier_norm
    return FixedIncomeBondDetailResponse(
        bond_type=bond_type_norm,
        identifier=resolved_identifier,
        source=query_result.source,
        bond=row,
    )


def _query_end_of_day_history(
    *,
    history_dataset: str,
    bond_type_norm: str,
    identifier_norm: str,
    start_date: date,
    end_date: date,
    provider_mode: str,
) -> _QueryResult:
    # Historico usa apenas data/preco/yield; reduzir campos ajuda a diminuir payload.
    fields = ["tradeDate", "lastSalePrice", "lastSaleYield"]
    if history_dataset == "EndOfDayPriceYield":
        fields.append("productType")

    compare_filters: list[dict[str, Any]] = []
    if history_dataset == "EndOfDayPriceYield":
        product_type = "CA" if bond_type_norm == "CA" else "SP"
        compare_filters.append({"fieldName": "productType", "fieldValue": product_type, "compareType": "EQUAL"})

    approx_days = max(1, (end_date - start_date).days + 1)
    # Folga para dias uteis/duplicidades sem buscar 5000 registros desnecessariamente.
    history_limit = min(5000, max(400, int(approx_days * 1.6)))

    payload: dict[str, Any] = {
        "fields": fields,
        "orFilters": [
            {
                "compareFilters": [
                    {"fieldName": "cusip", "fieldValue": identifier_norm, "compareType": "EQUAL"},
                    {"fieldName": "issueSymbolIdentifier", "fieldValue": identifier_norm, "compareType": "EQUAL"},
                ]
            }
        ],
        "dateRangeFilters": [_build_date_range(start_date, end_date, "tradeDate")],
        "sortFields": ["tradeDate"],
        "offset": 0,
        "limit": history_limit,
    }
    if compare_filters:
        payload["compareFilters"] = compare_filters

    query_result = _query_dataset_with_fallback(dataset_name=history_dataset, payload=payload, provider_mode=provider_mode)
    if not query_result.payload.rows and history_dataset == "EndOfDayPriceYield" and compare_filters:
        fallback_payload = dict(payload)
        fallback_payload.pop("compareFilters", None)
        query_result = _query_dataset_with_fallback(
            dataset_name=history_dataset,
            payload=fallback_payload,
            provider_mode=provider_mode,
        )
    return query_result


def _query_corporate_trade_activity(
    identifier: str,
    start_date: date,
    end_date: date,
) -> list[dict[str, Any]]:
    payload: dict[str, Any] = {
        "fields": ["cusip", "issueSymbolIdentifier", "tradeExecutionDate", "lastSalePrice", "lastSaleYield"],
        "multiFieldMatchFilters": [
            {
                "searchValue": identifier,
                "fuzzy": False,
                "synonym": False,
                "fields": [{"name": "cusip", "boost": 1}, {"name": "issueSymbolIdentifier", "boost": 1}],
            }
        ],
        "dateRangeFilters": [_build_date_range(start_date, end_date, "tradeExecutionDate")],
        "sortFields": ["-tradeExecutionDate"],
        "offset": 0,
        "limit": min(5000, max(100, (end_date - start_date).days + 1)),
        "delimiter": ",",
        "quoteValues": True,
    }
    result = query_public_reporting_dataset("CorporateAndAgencyTradeActivity", payload)
    return [
        row
        for row in result.rows
        if identifier in {
            str(row.get("cusip") or "").upper(),
            str(row.get("issueSymbolIdentifier") or "").upper(),
        }
    ]


def get_fixed_income_bond_history(
    *,
    bond_type: str,
    identifier: str,
    from_date: date | None = None,
    to_date: date | None = None,
    provider_mode: str | None = None,
) -> FixedIncomeBondHistoryResponse:
    bond_type_norm = _normalize_bond_type(bond_type)
    identifier_norm = str(identifier or "").strip().upper()
    if not identifier_norm:
        raise ValueError("identifier nao pode ser vazio.")

    end_date = to_date or datetime.utcnow().date()
    start_date = from_date or (end_date - timedelta(days=365 * 5))
    if start_date > end_date:
        raise ValueError("A data inicial deve ser anterior ou igual a data final.")
    history_dataset = BOND_TYPE_TO_HISTORY_DATASET[bond_type_norm]
    mode = _normalize_provider_mode(provider_mode)

    def query_end_of_day(mode_for_query: str) -> _QueryResult:
        return _query_end_of_day_history(
            history_dataset=history_dataset,
            bond_type_norm=bond_type_norm,
            identifier_norm=identifier_norm,
            start_date=start_date,
            end_date=end_date,
            provider_mode=mode_for_query,
        )

    raw_rows: list[dict[str, Any]] | None = None
    date_field = "tradeDate"
    source = "public"
    if bond_type_norm == "CA" and mode == "hybrid":
        try:
            result = query_end_of_day("official")
        except (RequestException, RuntimeError):
            mode = "public"
        else:
            raw_rows, source = result.payload.rows, result.source

    if bond_type_norm == "CA" and mode == "public":
        try:
            activity_rows = _query_corporate_trade_activity(identifier_norm, start_date, end_date)
        except (RequestException, RuntimeError):
            logger.warning("FINRA corporate trade activity unavailable; trying end-of-day history")
        else:
            if activity_rows:
                raw_rows, date_field = activity_rows, "tradeExecutionDate"

    if raw_rows is None:
        result = query_end_of_day(mode)
        raw_rows, source = result.payload.rows, result.source

    points: list[FixedIncomeBondHistoryPoint] = []
    for raw in raw_rows:
        trade_date = _to_date_text(raw.get(date_field))
        if not trade_date:
            continue
        points.append(
            FixedIncomeBondHistoryPoint(
                trade_date=trade_date,
                last_sale_price=_to_float(raw.get("lastSalePrice")),
                last_sale_yield=_to_float(raw.get("lastSaleYield")),
            )
        )
    points.sort(key=lambda item: item.trade_date)
    return FixedIncomeBondHistoryResponse(
        bond_type=bond_type_norm,
        identifier=identifier_norm,
        source=source,
        rows=points,
    )
