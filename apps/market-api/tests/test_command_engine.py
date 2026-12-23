from __future__ import annotations

from app.services.command_engine import execute_command, parse_command, suggest_commands


def test_parse_alias_module():
    parsed = parse_command("sim")
    assert parsed.type == "module"
    assert parsed.module_id == "simulador"
    assert parsed.confidence == 1.0


def test_parse_text_command():
    parsed = parse_command("abrir cotacoes global")
    assert parsed.type == "module"
    assert parsed.module_id == "market"
    assert parsed.confidence >= 0.7


def test_parse_news_alias():
    parsed = parse_command("abrir noticias")
    assert parsed.type == "module"
    assert parsed.module_id == "news"
    assert parsed.confidence >= 0.7


def test_parse_fixed_income_alias():
    parsed = parse_command("abrir bonds")
    assert parsed.type == "module"
    assert parsed.module_id == "fixed-income"
    assert parsed.confidence >= 0.7


def test_parse_chart_alias():
    parsed = parse_command("abrir grafico")
    assert parsed.type == "module"
    assert parsed.module_id == "grafico"
    assert parsed.confidence >= 0.7


def test_parse_fred_alias():
    parsed = parse_command("abrir macro")
    assert parsed.type == "module"
    assert parsed.module_id == "fred"
    assert parsed.confidence >= 0.7


def test_execute_unknown():
    out = execute_command("foo bar baz")
    assert out.ok is False
    assert out.action == "noop"


def test_suggest_commands_prefix_returns_canonical_first():
    out = suggest_commands("sim", limit=5)
    assert out.items
    assert out.items[0].module_id == "simulador"
    assert any(item.value == "simulador" for item in out.items)


def test_suggest_commands_can_return_alias():
    out = suggest_commands("not", limit=10)
    values = {item.value for item in out.items}
    assert "news" in values


def test_suggest_commands_deduplicates_same_module():
    out = suggest_commands("sim", limit=10)
    module_ids = [item.module_id for item in out.items]
    assert len(module_ids) == len(set(module_ids))
    assert [item.value for item in out.items].count("simulador") == 1

