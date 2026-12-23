from __future__ import annotations

from datetime import date

from fastapi import APIRouter, HTTPException, Query
from requests.exceptions import RequestException

from app.schemas.contracts import (
    FixedIncomeBondDetailResponse,
    FixedIncomeBondHistoryResponse,
    FixedIncomeBondSearchItem,
    FixedIncomeBondsResponse,
    FixedIncomeIssuerSuggestResponse,
)
from app.services.fixed_income_service import (
    get_fixed_income_bond_detail,
    get_fixed_income_bond_history,
    get_fixed_income_bonds,
    search_fixed_income_bonds,
    suggest_issuers,
)

router = APIRouter(tags=["fixed-income"])


@router.get("/fixed-income/bonds", response_model=FixedIncomeBondsResponse)
def fixed_income_bonds(
    bond_type: str = Query(default="CA", min_length=2, max_length=3),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=200),
    q: str | None = Query(default=None),
    issuer_name: str | None = Query(default=None),
    issuer_names: list[str] = Query(default=[]),
    issuer_exact: bool = Query(default=False),
    sort: str | None = Query(default="lastTradeDate"),
    sort_order: str = Query(default="desc", pattern="^(asc|desc)$"),
    coupon_min: float | None = Query(default=None),
    coupon_max: float | None = Query(default=None),
    yield_min: float | None = Query(default=None),
    yield_max: float | None = Query(default=None),
    price_min: float | None = Query(default=None),
    price_max: float | None = Query(default=None),
    maturity_from: date | None = Query(default=None),
    maturity_to: date | None = Query(default=None),
    last_trade_from: date | None = Query(default=None),
    last_trade_to: date | None = Query(default=None),
    is_callable: bool | None = Query(default=None),
    is_144a: bool | None = Query(default=None),
    industry_group: str | None = Query(default=None),
    trace_grade: str | None = Query(default=None),
    sp_rating: str | None = Query(default=None),
    moody_rating: str | None = Query(default=None),
    not_matured_only: bool = Query(default=False),
    exclude_empty_price: bool = Query(default=False),
    exclude_empty_yield: bool = Query(default=False),
) -> FixedIncomeBondsResponse:
    try:
        return get_fixed_income_bonds(
            bond_type=bond_type,
            page=page,
            page_size=page_size,
            q=q,
            issuer_name=issuer_name,
            issuer_names=issuer_names,
            issuer_exact=issuer_exact,
            sort=sort,
            sort_order=sort_order,
            coupon_min=coupon_min,
            coupon_max=coupon_max,
            yield_min=yield_min,
            yield_max=yield_max,
            price_min=price_min,
            price_max=price_max,
            maturity_from=maturity_from,
            maturity_to=maturity_to,
            last_trade_from=last_trade_from,
            last_trade_to=last_trade_to,
            is_callable=is_callable,
            is_144a=is_144a,
            industry_group=industry_group,
            trace_grade=trace_grade,
            sp_rating=sp_rating,
            moody_rating=moody_rating,
            not_matured_only=not_matured_only,
            exclude_empty_price=exclude_empty_price,
            exclude_empty_yield=exclude_empty_yield,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/fixed-income/issuers/suggest", response_model=FixedIncomeIssuerSuggestResponse)
def fixed_income_issuer_suggest(
    q: str = Query(min_length=2),
    bond_type: str | None = Query(default=None, min_length=2, max_length=3),
    limit: int = Query(default=10, ge=1, le=20),
) -> FixedIncomeIssuerSuggestResponse:
    try:
        return suggest_issuers(query=q, bond_type=bond_type, limit=limit)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/fixed-income/bonds/search", response_model=list[FixedIncomeBondSearchItem])
def fixed_income_bond_search(
    q: str = Query(min_length=1),
    bond_type: str | None = Query(default=None, min_length=2, max_length=3),
    limit: int = Query(default=12, ge=1, le=30),
) -> list[FixedIncomeBondSearchItem]:
    try:
        return search_fixed_income_bonds(query=q, bond_type=bond_type, limit=limit)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/fixed-income/bonds/{bond_type}/{identifier}/history", response_model=FixedIncomeBondHistoryResponse)
def fixed_income_bond_history(
    bond_type: str,
    identifier: str,
    from_date: date | None = Query(default=None, alias="from"),
    to_date: date | None = Query(default=None, alias="to"),
) -> FixedIncomeBondHistoryResponse:
    try:
        return get_fixed_income_bond_history(
            bond_type=bond_type,
            identifier=identifier,
            from_date=from_date,
            to_date=to_date,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except (RequestException, RuntimeError) as exc:
        raise HTTPException(
            status_code=502,
            detail="O FINRA nao conseguiu carregar o historico deste bond. Tente novamente em instantes.",
        ) from exc


@router.get("/fixed-income/bonds/{bond_type}/{identifier}", response_model=FixedIncomeBondDetailResponse)
def fixed_income_bond_detail(bond_type: str, identifier: str) -> FixedIncomeBondDetailResponse:
    try:
        return get_fixed_income_bond_detail(bond_type=bond_type, identifier=identifier)
    except KeyError:
        raise HTTPException(status_code=404, detail="Bond nao encontrado.")
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
