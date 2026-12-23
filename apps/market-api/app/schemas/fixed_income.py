from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


FixedIncomeBondType = Literal["CA", "TS", "TBA", "MBS", "ABS", "CMO"]


class FixedIncomeBondRow(BaseModel):
    bond_type: FixedIncomeBondType
    cusip: str | None = None
    issue_symbol_identifier: str | None = None
    issuer_name: str | None = None
    product_sub_type_code: str | None = None
    coupon_rate: float | None = None
    coupon_type: str | None = None
    maturity_date: str | None = None
    last_sale_price: float | None = None
    last_sale_yield: float | None = None
    last_trade_date: str | None = None
    industry_group: str | None = None
    trace_grade_code: str | None = None
    moodys_rating: str | None = None
    standard_and_poors_rating: str | None = None
    is_callable: bool | None = None
    is_144a: bool | None = None
    is_perpetual: bool | None = None
    next_call_date: str | None = None
    security_description: str | None = None
    benchmark_term_code: str | None = None
    issuing_agency: str | None = None
    sub_product_type: str | None = None
    reference_data_identifier: str | None = None
    settlement_date_month: str | None = None
    price_type: str | None = None


class FixedIncomeBondsResponse(BaseModel):
    bond_type: FixedIncomeBondType
    page: int
    page_size: int
    total: int
    has_next: bool
    source: Literal["official", "public"]
    rows: list[FixedIncomeBondRow] = Field(default_factory=list)


class FixedIncomeIssuerSuggestion(BaseModel):
    issuer_name: str
    bond_type: str | None = None
    match_type: Literal["prefix", "contains"]
    sample_count: int = 1


class FixedIncomeIssuerSuggestResponse(BaseModel):
    source: Literal["official", "public"]
    items: list[FixedIncomeIssuerSuggestion] = Field(default_factory=list)


class FixedIncomeBondSearchItem(BaseModel):
    cusip: str | None = None
    issue_symbol_identifier: str | None = None
    issuer_name: str | None = None
    bond_type: str | None = None
    maturity_date: str | None = None


class FixedIncomeBondDetailResponse(BaseModel):
    bond_type: FixedIncomeBondType
    identifier: str
    source: Literal["official", "public"]
    bond: FixedIncomeBondRow


class FixedIncomeBondHistoryPoint(BaseModel):
    trade_date: str
    last_sale_price: float | None = None
    last_sale_yield: float | None = None


class FixedIncomeBondHistoryResponse(BaseModel):
    bond_type: FixedIncomeBondType
    identifier: str
    source: Literal["official", "public"]
    rows: list[FixedIncomeBondHistoryPoint] = Field(default_factory=list)
