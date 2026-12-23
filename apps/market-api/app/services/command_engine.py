from __future__ import annotations

import unicodedata

from app.schemas.commands import CommandExecuteResponse, CommandParseResult, CommandSuggestResponse, CommandSuggestionItem, ModuleId
from app.services.module_registry import MODULES


def _normalize(text: str) -> str:
    clean = "".join(
        ch
        for ch in unicodedata.normalize("NFD", str(text or "").strip().lower())
        if unicodedata.category(ch) != "Mn"
    )
    return clean


ALIASES_TO_MODULE: dict[str, ModuleId] = {}
for module in MODULES:
    for alias in module.aliases:
        ALIASES_TO_MODULE[_normalize(alias)] = module.id


def parse_command(text: str) -> CommandParseResult:
    raw = str(text or "").strip()
    if not raw:
        return CommandParseResult(
            type="unknown",
            confidence=0.0,
            errors=["Comando vazio."],
        )

    normalized = _normalize(raw)
    tokens = [tok for tok in normalized.split() if tok]
    if not tokens:
        return CommandParseResult(
            type="unknown",
            confidence=0.0,
            errors=["Comando vazio."],
        )

    first = tokens[0]
    if first in ALIASES_TO_MODULE:
        return CommandParseResult(
            type="module",
            module_id=ALIASES_TO_MODULE[first],
            args=tokens[1:],
            confidence=1.0,
        )

    for token in tokens:
        module_id = ALIASES_TO_MODULE.get(token)
        if module_id:
            return CommandParseResult(
                type="module",
                module_id=module_id,
                args=[t for t in tokens if t != token],
                confidence=0.75,
            )

    return CommandParseResult(
        type="unknown",
        module_id=None,
        args=tokens,
        confidence=0.0,
        errors=["Comando nao reconhecido."],
    )


def execute_command(text: str) -> CommandExecuteResponse:
    parsed = parse_command(text)
    if parsed.type == "module" and parsed.module_id:
        return CommandExecuteResponse(
            ok=True,
            action="navigate",
            parse=parsed,
            message=f"Abrindo modulo: {parsed.module_id}",
        )
    return CommandExecuteResponse(
        ok=False,
        action="noop",
        parse=parsed,
        message="Comando invalido. Use painel, grafico, fred, market, fixed-income, news, simulador, comparador ou help.",
    )


def _suggestion_score(query: str, candidate: str, *, prefer_prefix: int = 0) -> int | None:
    if not query:
        return prefer_prefix
    if candidate == query:
        return prefer_prefix
    if candidate.startswith(query):
        return prefer_prefix + 1
    if query in candidate:
        return prefer_prefix + 5
    return None


def suggest_commands(text: str, limit: int = 8) -> CommandSuggestResponse:
    raw = str(text or "").strip()
    q = _normalize(raw)
    limit_safe = max(1, min(20, int(limit)))

    ranked: list[tuple[int, str, CommandSuggestionItem]] = []

    for order, module in enumerate(MODULES):
        module_id_norm = _normalize(module.id)
        title_norm = _normalize(module.title)
        best_score: int | None = order if q == "" else None
        best_source = "default"
        best_alias_text: str | None = None

        if (score := _suggestion_score(q, module_id_norm, prefer_prefix=order * 10)) is not None:
            best_score = score if best_score is None else min(best_score, score)
            if best_score == score:
                best_source = "id"
                best_alias_text = None

        if (score := _suggestion_score(q, title_norm, prefer_prefix=order * 10 + 2)) is not None:
            if best_score is None or score < best_score:
                best_score = score
                best_source = "title"
                best_alias_text = None

        for alias in module.aliases:
            alias_text = str(alias or "").strip()
            alias_norm = _normalize(alias_text)
            if not alias_text or alias_norm == module_id_norm:
                continue
            alias_score = _suggestion_score(q, alias_norm, prefer_prefix=order * 10 + 1)
            if alias_score is None:
                continue
            if best_score is None or alias_score < best_score:
                best_score = alias_score
                best_source = "alias"
                best_alias_text = alias_text

        if best_score is None:
            continue

        confidence = 0.9
        if q and module_id_norm.startswith(q):
            confidence = 1.0
        elif q and best_source == "alias":
            confidence = 0.86
        elif q and best_source == "title":
            confidence = 0.8

        description = module.description
        if best_source == "alias" and best_alias_text:
            description = f"{module.description} (alias: {best_alias_text})"

        ranked.append(
            (
                best_score,
                module.id,
                CommandSuggestionItem(
                    kind="module",
                    value=module.id,
                    label=module.id,
                    module_id=module.id,
                    confidence=confidence,
                    description=description,
                ),
            )
        )

    ranked.sort(key=lambda item: (item[0], item[1]))
    return CommandSuggestResponse(items=[row for _, _, row in ranked[:limit_safe]])
