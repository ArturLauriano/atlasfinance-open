from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, model_validator

from app.core.config import ALPACA_DEFAULT_FEED
from app.schemas.common import MonthlyReturnCell, YearReturn
from app.schemas.fixed_income import FixedIncomeBondType

ChartAssetType = Literal["equities", "etfs", "funds", "fixed_income", "other"]
ChartSource = Literal["alpaca", "ft", "csv", "finra", "baha"]
ChartMetric = Literal["price", "yield"]
ChartRange = Literal["1D", "5D", "1M", "3M", "6M", "1Y", "3Y", "5Y"]
ChartInterval = Literal["1Min", "5Min", "15Min", "1H", "1D"]
ChartFeed = Literal["delayed_sip", "sip", "iex"]
_DEFAULT_CHART_FEED = ALPACA_DEFAULT_FEED if ALPACA_DEFAULT_FEED in {"delayed_sip", "sip", "iex"} else "delayed_sip"


class ChartSearchItem(BaseModel):
    asset_type: ChartAssetType
    identifier: str
    symbol: str
    label: str
    source: ChartSource
    bond_type: FixedIncomeBondType | None = None
    maturity_date: str | None = None
    provider_type: str | None = None
    exchange: str | None = None
    tradable: bool | None = None
    delay_minutes: int | None = None


class ChartSearchResponse(BaseModel):
    items: list[ChartSearchItem] = Field(default_factory=list)


class ChartInstrumentRequest(BaseModel):
    asset_type: ChartAssetType
    identifier: str = Field(min_length=1)
    bond_type: FixedIncomeBondType | None = None
    source_hint: ChartSource | None = None


class ChartSeriesRequest(BaseModel):
    instruments: list[ChartInstrumentRequest] = Field(min_length=1, max_length=5)
    metric: ChartMetric = "price"
    range: ChartRange = "1Y"
    interval: ChartInterval = "1D"
    feed: ChartFeed = _DEFAULT_CHART_FEED  # type: ignore[assignment]
    from_ts: datetime | None = None
    to_ts: datetime | None = None

    @model_validator(mode="after")
    def _validate_window(self) -> "ChartSeriesRequest":
        has_from = self.from_ts is not None
        has_to = self.to_ts is not None
        if has_from != has_to:
            raise ValueError("from_ts e to_ts devem ser enviados juntos.")
        if self.from_ts is not None and self.to_ts is not None and self.from_ts >= self.to_ts:
            raise ValueError("from_ts deve ser menor que to_ts.")
        return self


class ChartSeriesPoint(BaseModel):
    ts: datetime
    value: float | None = None
    open: float | None = None
    high: float | None = None
    low: float | None = None
    close: float | None = None


class ChartSeriesItem(BaseModel):
    instrument: ChartInstrumentRequest
    source: ChartSource
    feed_used: ChartFeed | None = None
    delayed_minutes: int | None = None
    status: Literal["ok", "fallback", "error"] = "ok"
    message: str | None = None
    points: list[ChartSeriesPoint] = Field(default_factory=list)
    monthly_returns: list[MonthlyReturnCell] = Field(default_factory=list)
    annual_returns: list[YearReturn] = Field(default_factory=list)


class ChartSeriesResponse(BaseModel):
    series: list[ChartSeriesItem] = Field(default_factory=list)
