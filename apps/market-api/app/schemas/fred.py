from __future__ import annotations

from datetime import date, datetime, timezone
from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator

FredUnits = Literal["lin", "chg", "ch1", "pch", "pc1", "pca", "cch", "cca", "log"]
FredFrequency = Literal["native", "d", "w", "m", "q", "sa", "a"]
FredAggregationMethod = Literal["avg", "sum", "eop"]


class FredSearchItem(BaseModel):
    series_id: str
    title: str
    label: str
    frequency: str | None = None
    units: str | None = None
    seasonal_adjustment: str | None = None
    observation_start: date | None = None
    observation_end: date | None = None

    @field_validator("series_id", mode="before")
    @classmethod
    def _normalize_series_id(cls, value: object) -> str:
        return str(value or "").strip().upper()


class FredSearchResponse(BaseModel):
    items: list[FredSearchItem] = Field(default_factory=list)


class FredSeriesRequest(BaseModel):
    series_ids: list[str] = Field(min_length=1, max_length=4)
    observation_start: date | None = None
    observation_end: date | None = None
    units: FredUnits = "lin"
    frequency: FredFrequency = "native"
    aggregation_method: FredAggregationMethod = "avg"

    @field_validator("series_ids", mode="before")
    @classmethod
    def _normalize_series_ids(cls, value: object) -> list[str]:
        raw_items = value if isinstance(value, list) else [value]
        normalized: list[str] = []
        seen: set[str] = set()
        for item in raw_items:
            series_id = str(item or "").strip().upper()
            if not series_id or series_id in seen:
                continue
            seen.add(series_id)
            normalized.append(series_id)
        return normalized

    @model_validator(mode="after")
    def _validate_window(self) -> "FredSeriesRequest":
        if self.observation_start and self.observation_end and self.observation_start > self.observation_end:
            raise ValueError("observation_start deve ser menor ou igual a observation_end.")
        return self


class FredSeriesPoint(BaseModel):
    ts: datetime
    value: float | None = None

    @field_validator("ts", mode="before")
    @classmethod
    def _normalize_ts(cls, value: object) -> datetime:
        if isinstance(value, datetime):
            return value if value.tzinfo else value.replace(tzinfo=timezone.utc)
        text = str(value or "").strip()
        if "T" in text:
            parsed_dt = datetime.fromisoformat(text.replace("Z", "+00:00"))
            return parsed_dt if parsed_dt.tzinfo else parsed_dt.replace(tzinfo=timezone.utc)
        parsed_date = date.fromisoformat(text)
        return datetime(parsed_date.year, parsed_date.month, parsed_date.day, tzinfo=timezone.utc)


class FredSeriesItem(BaseModel):
    series_id: str
    title: str
    units: str | None = None
    frequency: str | None = None
    seasonal_adjustment: str | None = None
    observation_start: date | None = None
    observation_end: date | None = None
    last_updated: datetime | None = None
    notes: str | None = None
    status: Literal["ok", "error"] = "ok"
    message: str | None = None
    points: list[FredSeriesPoint] = Field(default_factory=list)

    @field_validator("series_id", mode="before")
    @classmethod
    def _normalize_item_series_id(cls, value: object) -> str:
        return str(value or "").strip().upper()


class FredSeriesResponse(BaseModel):
    series: list[FredSeriesItem] = Field(default_factory=list)
