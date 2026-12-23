from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field


class HelpFunctionItem(BaseModel):
    name: str
    aliases: list[str] = Field(default_factory=list)
    description: str


class HelpFaqResponse(BaseModel):
    title: str
    subtitle: str | None = None
    updated_at: datetime
    functions: list[HelpFunctionItem] = Field(default_factory=list)
