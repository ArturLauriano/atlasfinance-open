from __future__ import annotations

from fastapi import APIRouter, Query

from app.schemas.commands import (
    CommandExecuteResponse,
    CommandParseRequest,
    CommandParseResult,
    CommandSuggestResponse,
)
from app.services.command_engine import execute_command, parse_command, suggest_commands

router = APIRouter(tags=["commands"])


@router.post("/commands/parse", response_model=CommandParseResult)
def parse_command_endpoint(payload: CommandParseRequest) -> CommandParseResult:
    return parse_command(payload.text)


@router.post("/commands/execute", response_model=CommandExecuteResponse)
def execute_command_endpoint(payload: CommandParseRequest) -> CommandExecuteResponse:
    return execute_command(payload.text)


@router.get("/commands/suggest", response_model=CommandSuggestResponse)
def suggest_commands_endpoint(
    q: str = Query(default="", max_length=120),
    limit: int = Query(default=8, ge=1, le=20),
) -> CommandSuggestResponse:
    return suggest_commands(q, limit=limit)

