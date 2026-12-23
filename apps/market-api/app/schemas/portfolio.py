from __future__ import annotations

from datetime import date

from pydantic import BaseModel, Field


class PortfolioAssetInput(BaseModel):
    identifier: str = Field(min_length=1)
    weight: float = 0.0
    asset_class: str | None = None


class PortfolioSaveRequest(BaseModel):
    name: str = Field(min_length=1)
    assets: list[PortfolioAssetInput] = Field(default_factory=list, min_length=1)
    start_date: date
    initial_value: float = Field(default=10000.0, gt=0)
    rebalance_monthly: bool = True


class PortfolioRenameRequest(BaseModel):
    new_name: str = Field(min_length=1)


class PortfolioSummary(BaseModel):
    name: str
    asset_count: int
