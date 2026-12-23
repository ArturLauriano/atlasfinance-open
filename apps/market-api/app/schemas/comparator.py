from __future__ import annotations

from datetime import date

from pydantic import BaseModel, Field

from app.schemas.common import ComparatorSeriesPoint, PortfolioSeriesPoint


class ComparatorRequest(BaseModel):
    # asset -> [{date, value}]
    price_series: dict[str, list[PortfolioSeriesPoint]]


class ComparatorAssetMetrics(BaseModel):
    asset: str
    identifier: str | None = None
    total_return: float
    cagr: float
    vol_annual: float
    drawdown_min: float
    sharpe: float | None = None
    summary_url: str | None = None
    risk_url: str | None = None


class ComparatorFtRequest(BaseModel):
    identifiers: list[str] = Field(default_factory=list, min_length=2)
    start_date: date
    max_cache_age_days: int = Field(default=1, ge=0, le=30)
    include_ft_risk: bool = True


class ComparatorRiskRow(BaseModel):
    identifier: str
    asset: str
    benchmark: str | None = None
    sharpe_1y: float | None = None
    sharpe_3y: float | None = None
    sharpe_5y: float | None = None
    vol_1y: float | None = None
    vol_3y: float | None = None
    vol_5y: float | None = None
    summary_url: str | None = None
    risk_url: str | None = None


class ComparatorFtResponse(BaseModel):
    metrics: list[ComparatorAssetMetrics] = Field(default_factory=list)
    risk: list[ComparatorRiskRow] = Field(default_factory=list)
    base100: list[ComparatorSeriesPoint] = Field(default_factory=list)
    dropped_assets: list[str] = Field(default_factory=list)
