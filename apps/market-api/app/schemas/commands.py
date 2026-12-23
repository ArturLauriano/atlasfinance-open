from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

ModuleStatus = Literal["active", "beta", "planned"]
ModuleId = Literal[
    "simulador",
    "comparador",
    "market",
    "fixed-income",
    "grafico",
    "fred",
    "news",
    "painel",
    "help",
]

CommandSuggestionKind = Literal["module", "alias"]


class ModuleDescriptor(BaseModel):
    id: ModuleId
    title: str
    description: str
    aliases: list[str] = Field(default_factory=list)
    status: ModuleStatus = "active"


class CommandParseRequest(BaseModel):
    text: str = Field(min_length=1)


class CommandParseResult(BaseModel):
    type: Literal["module", "unknown"]
    # Backend parser always resolves aliases to the canonical module_id.
    module_id: ModuleId | None = None
    args: list[str] = Field(default_factory=list)
    confidence: float = 0.0
    errors: list[str] = Field(default_factory=list)


class CommandExecuteResponse(BaseModel):
    ok: bool
    action: Literal["navigate", "noop"]
    parse: CommandParseResult
    message: str


class CommandSuggestionItem(BaseModel):
    kind: CommandSuggestionKind
    value: str
    label: str
    module_id: ModuleId
    confidence: float = 0.0
    description: str | None = None


class CommandSuggestResponse(BaseModel):
    items: list[CommandSuggestionItem] = Field(default_factory=list)
