from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field


class PortfolioSeriesPoint(BaseModel):
    date: datetime
    value: float


class ComparatorSeriesPoint(BaseModel):
    date: datetime
    values: dict[str, float] = Field(default_factory=dict)


class AssetLinkRow(BaseModel):
    identifier: str
    asset: str
    category: str | None = None
    roa: float | None = None
    summary_url: str | None = None
    risk_url: str | None = None


class AllocationBucket(BaseModel):
    label: str
    weight: float


class YearReturn(BaseModel):
    year: int
    value: float | None = None


class MonthlyReturnCell(BaseModel):
    year: int
    month: str
    value: float | None = None


class CorrelationMatrix(BaseModel):
    labels: list[str] = Field(default_factory=list)
    values: list[list[float | None]] = Field(default_factory=list)
