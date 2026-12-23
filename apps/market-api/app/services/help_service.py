from __future__ import annotations

from datetime import datetime, timezone

from app.schemas.contracts import HelpFaqResponse, HelpFunctionItem
from app.services.module_registry import MODULES


def get_help_faq() -> HelpFaqResponse:
    return HelpFaqResponse(
        title="AtlasFinance Help",
        subtitle="Funcoes disponiveis na command bar e o que cada uma faz.",
        updated_at=datetime.now(timezone.utc),
        functions=[
            HelpFunctionItem(
                name=module.id,
                aliases=[alias for alias in module.aliases if alias != module.id],
                description=module.description,
            )
            for module in MODULES
        ],
    )
