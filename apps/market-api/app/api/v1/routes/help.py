from __future__ import annotations

from fastapi import APIRouter

from app.schemas.contracts import HelpFaqResponse
from app.services.help_service import get_help_faq

router = APIRouter(tags=["help"])


@router.get("/help/faq", response_model=HelpFaqResponse)
def help_faq() -> HelpFaqResponse:
    return get_help_faq()

