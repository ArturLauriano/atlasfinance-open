from __future__ import annotations

from app.core.feature_flags import CHART_MODULE_ENABLED
from app.schemas.commands import ModuleDescriptor


MODULES: list[ModuleDescriptor] = [
    ModuleDescriptor(
        id="simulador",
        title="Simulador de Carteiras",
        description="Simula carteiras e compara resultados com benchmarks.",
        aliases=["sim", "simulador", "carteira", "portfolio"],
        status="active",
    ),
    ModuleDescriptor(
        id="comparador",
        title="Comparador de Ativos",
        description="Compara ativos e carteiras com metricas sinteticas.",
        aliases=["cmp", "comparador", "comparacao"],
        status="active",
    ),
    ModuleDescriptor(
        id="market",
        title="Market (Cotacoes)",
        description="Mostra cotacoes globais, commodities, movers e curvas de juros.",
        aliases=[
            "market",
            "markets",
            "mkt",
            "quo",
            "quotes",
            "cotacoes",
            "indices",
        ],
        status="active",
    ),
    ModuleDescriptor(
        id="fixed-income",
        title="Fixed Income",
        description="Busca bonds e acompanha detalhes, historico e emissao.",
        aliases=[
            "fixed",
            "fixedincome",
            "fixed-income",
            "fi",
            "bond",
            "bonds",
            "rendafixa",
            "renda-fixa",
        ],
        status="beta",
    ),
    ModuleDescriptor(
        id="news",
        title="News",
        description="Lista headlines do WSJ com filtros e leitura rapida.",
        aliases=["news", "noticias", "wsj", "headline", "headlines"],
        status="active",
    ),
    ModuleDescriptor(
        id="fred",
        title="FRED Macro Data",
        description="Consulta series macroeconomicas do FRED e comparativos.",
        aliases=["fred", "macro", "economia"],
        status="beta",
    ),
    ModuleDescriptor(
        id="painel",
        title="Painel",
        description="Organiza widgets e launchpads com autosave.",
        aliases=["painel", "panel", "dashboard", "quadro"],
        status="active",
    ),
    ModuleDescriptor(
        id="help",
        title="Help / FAQ",
        description="Mostra as funcoes disponiveis e o que cada uma faz.",
        aliases=["help", "faq", "ajuda"],
        status="active",
    ),
]

if CHART_MODULE_ENABLED:
    MODULES.insert(
        4,
        ModuleDescriptor(
            id="grafico",
            title="Grafico",
            description="Abre graficos historicos, comparativos e polling live quando suportado.",
            aliases=["grafico", "chart", "charts", "graf"],
            status="beta",
        ),
    )
