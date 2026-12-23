from __future__ import annotations

from datetime import date

from pydantic import BaseModel, Field

from app.schemas.common import (
    AllocationBucket,
    AssetLinkRow,
    ComparatorSeriesPoint,
    CorrelationMatrix,
    MonthlyReturnCell,
    PortfolioSeriesPoint,
    YearReturn,
)
from app.schemas.portfolio import PortfolioAssetInput


class SimulatorRunRequest(BaseModel):
    initial_value: float = Field(gt=0)
    rebalance_monthly: bool = True
    # asset -> [{date, value}]
    price_series: dict[str, list[PortfolioSeriesPoint]]
    weights: dict[str, float]


class SimulatorRunResponse(BaseModel):
    cagr: float
    vol_annual: float
    last_value: float
    monthly_return_mean: float
    drawdown_min: float


class SimulatorFtRunRequest(BaseModel):
    assets: list[PortfolioAssetInput] = Field(default_factory=list, min_length=1)
    start_date: date
    initial_value: float = Field(default=10000.0, gt=0)
    rebalance_monthly: bool = True
    closed_month_only: bool = False
    max_cache_age_days: int = Field(default=1, ge=0, le=30)


class SimulatorFtRunResponse(BaseModel):
    metrics: SimulatorRunResponse
    portfolio_roa: float | None = None
    series: list[PortfolioSeriesPoint] = Field(default_factory=list)
    drawdown_series: list[PortfolioSeriesPoint] = Field(default_factory=list)
    prices_monthly: list[ComparatorSeriesPoint] = Field(default_factory=list)
    performance_base100: list[ComparatorSeriesPoint] = Field(default_factory=list)
    annual_returns: list[YearReturn] = Field(default_factory=list)
    monthly_returns: list[MonthlyReturnCell] = Field(default_factory=list)
    trailing_returns: dict[str, float | None] = Field(default_factory=dict)
    allocations_by_asset: list[AllocationBucket] = Field(default_factory=list)
    allocations_by_class: list[AllocationBucket] = Field(default_factory=list)
    links: list[AssetLinkRow] = Field(default_factory=list)
    correlation_monthly: CorrelationMatrix | None = None
    correlation_annual: CorrelationMatrix | None = None
    dropped_assets: list[str] = Field(default_factory=list)


class SimulatorPdfExportRequest(SimulatorFtRunRequest):
    portfolio_name: str = "Carteira"
    template: str | None = "classic"
