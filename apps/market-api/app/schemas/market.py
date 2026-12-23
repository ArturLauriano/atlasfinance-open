from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


class QuoteRow(BaseModel):
    region: str
    tab: str
    index: str
    symbol: str | None = None
    last: str | None = None
    change: str | None = None
    change_pct: str | None = None
    low_52w: str | None = None
    high_52w: str | None = None
    session: str | None = None
    as_of: str | None = None
    summary_url: str | None = None


class AssetSuggestion(BaseModel):
    label: str
    name: str
    identifier: str
    symbol: str
    asset_type: Literal["funds", "equities", "etfs"]
    source: Literal["ft", "csv", "manual"]
    xid: str | None = None
    roa: float | None = None


class AssetClassResponse(BaseModel):
    identifier: str
    category: str


class NewsItem(BaseModel):
    source: str
    headline: str
    url: str
    published_at: datetime
    category: str | None = None
    summary: str | None = None
    guid: str | None = None
    image_url: str | None = None
    tags: list[str] = Field(default_factory=list)


class NewsLeadPreview(BaseModel):
    url: str
    lead_paragraph: str | None = None


class QuotesResponse(BaseModel):
    region: str
    as_of: str | None = None
    rows: list[QuoteRow] = Field(default_factory=list)


class CommodityRow(BaseModel):
    commodity: str
    last: str | None = None
    change: str | None = None
    change_pct: str | None = None
    direction: Literal["pos", "neg", "neutral"] = "neutral"
    low_52w: str | None = None
    high_52w: str | None = None
    low_52w_date: str | None = None
    high_52w_date: str | None = None
    position_52w_pct: float | None = None
    as_of: str | None = None
    summary_url: str | None = None


class CommoditySection(BaseModel):
    id: str
    title: str
    rows: list[CommodityRow] = Field(default_factory=list)


class CommoditiesResponse(BaseModel):
    as_of: str | None = None
    sections: list[CommoditySection] = Field(default_factory=list)


class MarketMoverSetOption(BaseModel):
    value: str
    label: str


class MarketMoverRow(BaseModel):
    name: str
    symbol: str | None = None
    last: str | None = None
    change: str | None = None
    change_pct: str | None = None
    volume: str | None = None
    summary_url: str | None = None
    chart_url: str | None = None
    direction: Literal["pos", "neg", "neutral"] = "neutral"


class MarketMoverTable(BaseModel):
    ranking_type: Literal["percentgainers", "percentlosers", "highestvolume"]
    title: str
    caption: str | None = None
    rows: list[MarketMoverRow] = Field(default_factory=list)


class MarketMoversResponse(BaseModel):
    ranking_set: str
    ranking_set_label: str | None = None
    tables: list[MarketMoverTable] = Field(default_factory=list)


class BondCurveSeries(BaseModel):
    region_code: str
    region_label: str
    categories: list[str] = Field(default_factory=list)
    latest: list[float | None] = Field(default_factory=list)
    one_week: list[float | None] = Field(default_factory=list)
    one_month: list[float | None] = Field(default_factory=list)


class BondCurvesResponse(BaseModel):
    regions: list[BondCurveSeries] = Field(default_factory=list)


class BondYieldTableRow(BaseModel):
    maturity: str
    current: str | None = None
    today_change: str | None = None
    one_week_ago: str | None = None
    one_month_ago: str | None = None


class BondYieldTableResponse(BaseModel):
    region_code: str
    region_label: str
    rows: list[BondYieldTableRow] = Field(default_factory=list)


