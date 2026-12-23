from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator


LaunchpadWidgetType = Literal["chart", "news_list", "news_tv", "markets", "fixed_income"]
LaunchpadLinkGroup = Literal["off", "A", "B", "C"]


class LaunchpadWidgetLayout(BaseModel):
    x: int = 0
    y: int = 0
    w: int = 6
    h: int = 6
    min_w: int = 2
    min_h: int = 2
    max_w: int | None = None
    max_h: int | None = None

    @field_validator("x", "y", "w", "h", "min_w", "min_h", mode="before")
    @classmethod
    def _coerce_int(cls, value: object) -> int:
        return int(value)

    @field_validator("w")
    @classmethod
    def _validate_w(cls, value: int) -> int:
        return max(1, int(value))

    @field_validator("h")
    @classmethod
    def _validate_h(cls, value: int) -> int:
        return max(1, int(value))


class LaunchpadWidgetInstance(BaseModel):
    id: str
    type: LaunchpadWidgetType
    title: str | None = None
    link_group: LaunchpadLinkGroup = "off"
    layout: LaunchpadWidgetLayout
    state_version: int = 1
    state: dict[str, Any] = Field(default_factory=dict)


class LaunchpadSnapshot(BaseModel):
    id: str
    name: str
    description: str | None = None
    is_default: bool = False
    schema_version: int = 1
    revision: int = 1
    widgets: list[LaunchpadWidgetInstance] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime


class LaunchpadSummary(BaseModel):
    id: str
    name: str
    description: str | None = None
    is_default: bool = False
    revision: int = 1
    widget_count: int = 0
    updated_at: datetime


class LaunchpadListResponse(BaseModel):
    items: list[LaunchpadSummary] = Field(default_factory=list)
    default_launchpad_id: str | None = None


class LaunchpadCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    description: str | None = Field(default=None, max_length=500)
    widgets: list[LaunchpadWidgetInstance] = Field(default_factory=list)
    set_default: bool = False


class LaunchpadUpdateRequest(BaseModel):
    expected_revision: int = Field(ge=1)
    name: str = Field(min_length=1, max_length=120)
    description: str | None = Field(default=None, max_length=500)
    is_default: bool = False
    widgets: list[LaunchpadWidgetInstance] = Field(default_factory=list)


class LaunchpadDuplicateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)


class LaunchpadOperationResponse(BaseModel):
    ok: bool = True

