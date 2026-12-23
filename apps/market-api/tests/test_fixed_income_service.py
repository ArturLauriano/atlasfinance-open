from __future__ import annotations

from datetime import date
from unittest.mock import Mock

from requests.exceptions import HTTPError

from app.services import fixed_income_service as fi_service
from app.services.connectors import finra_public_reporting_connector as public_reporting
from app.services.connectors.finra_public_reporting_connector import FinraDatasetResponse


def _empty_result() -> fi_service._QueryResult:
    return fi_service._QueryResult(
        source="public",
        payload=FinraDatasetResponse(
            status_code=200,
            rows=[],
            total=0,
            offset=0,
            limit=0,
            headers={},
        ),
    )


def test_suggest_issuers_dedup_and_rank(monkeypatch):
    fi_service._cached_suggest_issuers.cache_clear()

    rows = [
        {"issuerName": "AMAZON COM INC", "bondType": "CA"},
        {"issuerName": "AMAZON COM INC", "bondType": "CA"},
        {"issuerName": "ALPHABET INC", "bondType": "CA"},
        {"issuerName": "BRAZIL AMAZONIA SA", "bondType": "CA"},
    ]

    monkeypatch.setattr(
        fi_service,
        "_query_dataset_with_fallback",
        lambda **kwargs: fi_service._QueryResult(
            source="public",
            payload=FinraDatasetResponse(
                status_code=200,
                rows=rows,
                total=len(rows),
                offset=0,
                limit=len(rows),
                headers={},
            ),
        ),
    )

    out = fi_service.suggest_issuers("amaz", bond_type="CA", limit=10)
    assert out.items[0].issuer_name == "AMAZON COM INC"
    assert out.items[0].match_type == "prefix"
    assert out.items[0].sample_count == 2
    assert any(item.issuer_name == "BRAZIL AMAZONIA SA" and item.match_type == "contains" for item in out.items)


def test_suggest_issuers_respects_limit(monkeypatch):
    fi_service._cached_suggest_issuers.cache_clear()
    rows = [{"issuerName": f"ISSUER {idx:02d}", "bondType": "CA"} for idx in range(25)]
    monkeypatch.setattr(
        fi_service,
        "_query_dataset_with_fallback",
        lambda **kwargs: fi_service._QueryResult(
            source="public",
            payload=FinraDatasetResponse(
                status_code=200,
                rows=rows,
                total=len(rows),
                offset=0,
                limit=len(rows),
                headers={},
            ),
        ),
    )
    out = fi_service.suggest_issuers("issuer", limit=7)
    assert len(out.items) == 7


def test_suggest_issuers_matches_ignoring_accents(monkeypatch):
    fi_service._cached_suggest_issuers.cache_clear()
    rows = [
        {"issuerName": "SAO JOAO ENERGIA SA", "bondType": "CA"},
        {"issuerName": "SÃO JOÃO ENERGIA SA", "bondType": "CA"},
    ]

    monkeypatch.setattr(
        fi_service,
        "_query_dataset_with_fallback",
        lambda **kwargs: fi_service._QueryResult(
            source="public",
            payload=FinraDatasetResponse(
                status_code=200,
                rows=rows,
                total=len(rows),
                offset=0,
                limit=len(rows),
                headers={},
            ),
        ),
    )

    out = fi_service.suggest_issuers("sao joao", limit=10)
    names = [item.issuer_name for item in out.items]
    assert "SÃO JOÃO ENERGIA SA" in names


def test_get_fixed_income_bonds_issuer_exact_builds_equal_filter(monkeypatch):
    captured: dict[str, object] = {}

    def _fake_query(**kwargs):
        captured["payload"] = kwargs["payload"]
        return _empty_result()

    monkeypatch.setattr(fi_service, "_query_dataset_with_fallback", _fake_query)

    fi_service.get_fixed_income_bonds(
        bond_type="CA",
        issuer_name="AMAZON COM INC",
        issuer_exact=True,
    )
    payload = captured["payload"]
    assert isinstance(payload, dict)
    compare_filters = payload.get("compareFilters", [])
    assert any(
        row.get("fieldName") == "issuerName"
        and row.get("compareType") == "EQUAL"
        and row.get("fieldValue") == "AMAZON COM INC"
        for row in compare_filters
        if isinstance(row, dict)
    )


def test_get_fixed_income_bonds_issuer_contains_uses_multifield(monkeypatch):
    captured: dict[str, object] = {}

    def _fake_query(**kwargs):
        captured["payload"] = kwargs["payload"]
        return _empty_result()

    monkeypatch.setattr(fi_service, "_query_dataset_with_fallback", _fake_query)
    fi_service.get_fixed_income_bonds(
        bond_type="CA",
        issuer_name="amazon",
        issuer_exact=False,
    )

    payload = captured["payload"]
    assert isinstance(payload, dict)
    multi_filters = payload.get("multiFieldMatchFilters", [])
    assert isinstance(multi_filters, list)
    assert any(filter_item.get("searchValue") == "amazon" for filter_item in multi_filters if isinstance(filter_item, dict))


def test_get_fixed_income_bonds_multi_issuer_or_filters(monkeypatch):
    captured: dict[str, object] = {}

    def _fake_query(**kwargs):
        captured["payload"] = kwargs["payload"]
        return _empty_result()

    monkeypatch.setattr(fi_service, "_query_dataset_with_fallback", _fake_query)
    fi_service.get_fixed_income_bonds(
        bond_type="CA",
        issuer_names=["AMAZON COM INC", "APPLE INC"],
    )

    payload = captured["payload"]
    assert isinstance(payload, dict)
    or_filters = payload.get("orFilters", [])
    assert isinstance(or_filters, list)
    assert len(or_filters) == 1
    flat_values = []
    for item in or_filters:
        if not isinstance(item, dict):
            continue
        compare_filters = item.get("compareFilters", [])
        if not isinstance(compare_filters, list):
            continue
        for compare in compare_filters:
            if isinstance(compare, dict) and compare.get("fieldName") == "issuerName":
                flat_values.append(compare.get("fieldValue"))
    assert "AMAZON COM INC" in flat_values
    assert "APPLE INC" in flat_values


def test_get_fixed_income_bonds_not_matured_and_exclude_empty(monkeypatch):
    captured: dict[str, object] = {}

    def _fake_query(**kwargs):
        captured["payload"] = kwargs["payload"]
        return _empty_result()

    monkeypatch.setattr(fi_service, "_query_dataset_with_fallback", _fake_query)
    fi_service.get_fixed_income_bonds(
        bond_type="CA",
        not_matured_only=True,
        exclude_empty_price=True,
        exclude_empty_yield=True,
    )

    payload = captured["payload"]
    assert isinstance(payload, dict)
    compare_filters = payload.get("compareFilters", [])
    assert isinstance(compare_filters, list)
    names = [row.get("fieldName") for row in compare_filters if isinstance(row, dict)]
    assert "maturityDate" in names
    assert "lastSalePrice" in names
    assert "lastSaleYield" in names


def test_get_fixed_income_bonds_sort_field_fallback_by_bond_type(monkeypatch):
    captured: dict[str, object] = {}

    def _fake_query(**kwargs):
        captured["payload"] = kwargs["payload"]
        return _empty_result()

    monkeypatch.setattr(fi_service, "_query_dataset_with_fallback", _fake_query)
    fi_service.get_fixed_income_bonds(
        bond_type="TBA",
        sort="issuerName",
        sort_order="asc",
    )

    payload = captured["payload"]
    assert isinstance(payload, dict)
    assert payload.get("sortFields") == ["lastTradeDate"]


def test_search_fixed_income_bonds_returns_maturity_date(monkeypatch):
    monkeypatch.setattr(fi_service, "SEARCH_MATURITY_ENRICH_MAX_ITEMS", 0)

    def _fake_query(**kwargs):
        return fi_service._QueryResult(
            source="public",
            payload=FinraDatasetResponse(
                status_code=200,
                rows=[
                    {
                        "cusip": "023135CQ7",
                        "issueSymbolIdentifier": "AMZN5508429",
                        "issuerName": "AMAZON COM INC",
                        "bondType": "CA",
                        "maturityDate": "2029-12-01",
                    }
                ],
                total=1,
                offset=0,
                limit=1,
                headers={},
            ),
        )

    monkeypatch.setattr(fi_service, "_query_dataset_with_fallback", _fake_query)
    rows = fi_service.search_fixed_income_bonds("amaz", limit=5)
    assert rows
    assert rows[0].maturity_date == "2029-12-01"


def test_search_fixed_income_bonds_fallback_when_maturity_field_rejected(monkeypatch):
    monkeypatch.setattr(fi_service, "SEARCH_MATURITY_ENRICH_MAX_ITEMS", 0)
    calls: list[list[str]] = []

    def _fake_query(**kwargs):
        payload = kwargs["payload"]
        fields = list(payload.get("fields", []))
        calls.append(fields)
        if "maturityDate" in fields:
            raise RuntimeError("invalid field maturityDate")
        return fi_service._QueryResult(
            source="public",
            payload=FinraDatasetResponse(
                status_code=200,
                rows=[
                    {
                        "cusip": "023135CQ7",
                        "issueSymbolIdentifier": "AMZN5508429",
                        "issuerName": "AMAZON COM INC",
                        "bondType": "CA",
                    }
                ],
                total=1,
                offset=0,
                limit=1,
                headers={},
            ),
        )

    monkeypatch.setattr(fi_service, "_query_dataset_with_fallback", _fake_query)
    rows = fi_service.search_fixed_income_bonds("amaz", limit=5)
    assert rows
    assert len(calls) == 2
    assert "maturityDate" in calls[0]
    assert "maturityDate" not in calls[1]
    assert rows[0].maturity_date is None


def test_get_fixed_income_bond_history_retries_without_product_type_filter(monkeypatch):
    calls: list[dict[str, object]] = []

    def _fake_query(**kwargs):
        payload = kwargs["payload"]
        calls.append(payload)
        compare_filters = payload.get("compareFilters")
        if compare_filters:
            return fi_service._QueryResult(
                source="public",
                payload=FinraDatasetResponse(
                    status_code=200,
                    rows=[],
                    total=0,
                    offset=0,
                    limit=0,
                    headers={},
                ),
            )
        return fi_service._QueryResult(
            source="public",
            payload=FinraDatasetResponse(
                status_code=200,
                rows=[
                    {
                        "tradeDate": "2025-12-20",
                        "lastSalePrice": 98.2,
                        "lastSaleYield": 4.1,
                    }
                ],
                total=1,
                offset=0,
                limit=1,
                headers={},
            ),
        )

    monkeypatch.setattr(fi_service, "_query_dataset_with_fallback", _fake_query)
    out = fi_service.get_fixed_income_bond_history(
        bond_type="CA",
        identifier="023135CQ7",
        from_date=date(2025, 12, 1),
        to_date=date(2025, 12, 31),
        provider_mode="official",
    )
    assert len(calls) == 2
    assert calls[0].get("compareFilters")
    assert "compareFilters" not in calls[1]
    assert out.rows


def test_search_fixed_income_bonds_enriches_maturity_when_missing(monkeypatch):
    monkeypatch.setattr(fi_service, "SEARCH_MATURITY_ENRICH_MAX_ITEMS", 2)
    monkeypatch.setattr(fi_service, "_cached_search_maturity", lambda **kwargs: "2031-07-15")

    monkeypatch.setattr(
        fi_service,
        "_query_dataset_with_fallback",
        lambda **kwargs: fi_service._QueryResult(
            source="public",
            payload=FinraDatasetResponse(
                status_code=200,
                rows=[
                    {
                        "cusip": "023135CQ7",
                        "issueSymbolIdentifier": "AMZN5508429",
                        "issuerName": "AMAZON COM INC",
                        "bondType": "CA",
                    }
                ],
                total=1,
                offset=0,
                limit=1,
                headers={},
            ),
        ),
    )

    rows = fi_service.search_fixed_income_bonds("amzn", limit=5)
    assert rows
    assert rows[0].maturity_date == "2031-07-15"


def test_public_corporate_bond_list_and_detail_use_supported_finra_fields(monkeypatch):
    row = {"cusip": "123456AB1", "issuerName": "EXAMPLE INC", "lastSalePrice": "100.50"}
    response = Mock(status_code=200)
    response.json.return_value = {"status": "success", "returnBody": {"data": [row]}}
    post = Mock(return_value=response)
    monkeypatch.setattr(public_reporting, "_refresh_xsrf_token", lambda **kwargs: "test-token")
    monkeypatch.setattr(public_reporting._PUBLIC_HTTP, "post", post)

    bonds = fi_service.get_fixed_income_bonds(bond_type="CA", provider_mode="public")
    detail = fi_service.get_fixed_income_bond_detail(
        bond_type="CA", identifier=row["cusip"], provider_mode="public"
    )

    assert bonds.rows[0].cusip == detail.bond.cusip == row["cusip"]
    assert post.call_count == 2
    expected_fields = [field for field in fi_service.BOND_LIST_FIELDS_BY_TYPE["CA"] if field != "securityDescription"]
    assert "securityDescription" in fi_service.BOND_LIST_FIELDS_BY_TYPE["CA"]
    for call in post.call_args_list:
        assert call.args[0].endswith("/CorporateAndAgencySecurities")
        assert call.kwargs["json"]["fields"] == expected_fields


def test_corporate_history_uses_trade_activity_for_the_full_requested_range(monkeypatch):
    end_of_day = Mock()
    monkeypatch.setattr(fi_service, "_query_dataset_with_fallback", end_of_day)
    rows = [
        {
            "cusip": "931142EX7", "issueSymbolIdentifier": "WMT5472034",
            "tradeExecutionDate": "2026-11-11", "lastSalePrice": "99.524614", "lastSaleYield": "4.537303",
        },
        {
            "cusip": "OTHER", "issueSymbolIdentifier": "OTHER",
            "tradeExecutionDate": "2026-11-10", "lastSalePrice": "100", "lastSaleYield": "4.2",
        },
        {
            "cusip": "931142EX7", "issueSymbolIdentifier": "WMT5472034",
            "tradeExecutionDate": "2022-09-06", "lastSalePrice": "99.834", "lastSaleYield": None,
        },
    ]
    trade_activity = Mock(
        return_value=FinraDatasetResponse(status_code=200, rows=rows, total=3, offset=0, limit=1826, headers={})
    )
    monkeypatch.setattr(fi_service, "query_public_reporting_dataset", trade_activity)

    result = fi_service.get_fixed_income_bond_history(
        bond_type="CA", identifier="wmt5472034", from_date=date(2021, 11, 12),
        to_date=date(2026, 11, 11), provider_mode="public",
    )

    dataset, payload = trade_activity.call_args.args
    assert dataset == "CorporateAndAgencyTradeActivity"
    assert payload["dateRangeFilters"] == [{
        "fieldName": "tradeExecutionDate",
        "startDate": "2021-11-12 00:00:00",
        "endDate": "2026-11-11 23:59:59",
    }]
    assert payload["multiFieldMatchFilters"][0]["searchValue"] == "WMT5472034"
    end_of_day.assert_not_called()
    assert result.source == "public"
    assert [row.trade_date for row in result.rows] == ["2022-09-06", "2026-11-11"]
    assert result.rows[0].last_sale_yield is None
    assert result.rows[-1].last_sale_price == 99.524614
    assert result.rows[-1].last_sale_yield == 4.537303


def test_corporate_history_retries_with_end_of_day_when_trade_activity_fails(monkeypatch):
    monkeypatch.setattr(
        fi_service, "query_public_reporting_dataset", Mock(side_effect=HTTPError("FINRA returned 500"))
    )
    end_of_day = Mock(
        return_value=fi_service._QueryResult(
            source="public",
            payload=FinraDatasetResponse(
                status_code=200,
                rows=[{"tradeDate": "2026-11-10", "lastSalePrice": 99.488, "lastSaleYield": 4.58}],
                total=1, offset=0, limit=1, headers={},
            ),
        )
    )
    monkeypatch.setattr(fi_service, "_query_dataset_with_fallback", end_of_day)

    result = fi_service.get_fixed_income_bond_history(
        bond_type="CA", identifier="931142EX7", from_date=date(2026, 11, 1),
        to_date=date(2026, 11, 11), provider_mode="public",
    )

    assert end_of_day.call_args.kwargs["dataset_name"] == "EndOfDayPriceYield"
    assert result.rows[0].trade_date == "2026-11-10"
    assert result.rows[0].last_sale_price == 99.488
    assert result.rows[0].last_sale_yield == 4.58
